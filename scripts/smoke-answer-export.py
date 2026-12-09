#!/usr/bin/env python3
"""通过真实浏览器验证回答阅读稿下载及原文出处回跳。"""

from __future__ import annotations

import os
import re
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path
from urllib.error import URLError
from urllib.parse import parse_qs, urlencode, urlparse
from urllib.request import urlopen

from playwright.sync_api import sync_playwright


ROOT = Path(__file__).resolve().parents[1]
SAMPLE = ROOT / "examples" / "answer_export" / "退款须知.md"
WORK = ROOT / ".tmp" / "answer-export-smoke"
COLLECTION = "阅读稿冒烟验证"
QUESTION = "未拆封商品购买后多少天内可以申请退款？"
EXPECTED_LOCATION = "Heading: 退款须知 › 申请期限 · line 4"
EXPECTED_EXCERPT = "未拆封商品自购买之日起 30 天内可申请退款。退货前请保留订单号并联系客服。"


def available_port() -> int:
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return int(listener.getsockname()[1])


def wait_for_server(server: subprocess.Popen[bytes], base_url: str, log_path: Path) -> None:
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline:
        if server.poll() is not None:
            log = log_path.read_text(encoding="utf-8", errors="replace")
            raise RuntimeError(f"工作台启动失败；服务日志：{log[-4000:] or '无输出'}")
        try:
            with urlopen(f"{base_url}/api/status", timeout=2) as response:
                if response.status == 200:
                    return
        except (OSError, URLError, TimeoutError):
            time.sleep(0.1)
    log = log_path.read_text(encoding="utf-8", errors="replace")
    raise RuntimeError(f"等待工作台启动超时；服务日志：{log[-4000:] or '无输出'}")


def main() -> int:
    if not SAMPLE.is_file():
        raise FileNotFoundError(f"找不到样例资料：{SAMPLE}")

    shutil.rmtree(WORK, ignore_errors=True)
    WORK.mkdir(parents=True)
    port = available_port()
    base_url = f"http://127.0.0.1:{port}"
    log_path = WORK / "uvicorn.log"
    environment = os.environ.copy()
    environment["LOCAL_RAG_DB"] = str(WORK / "collection.sqlite3")
    for name in (
        "LOCAL_RAG_BASE_URL", "LOCAL_RAG_MODEL", "LOCAL_RAG_API_KEY",
        "OPENAI_BASE_URL", "OPENAI_API_BASE", "OPENAI_MODEL", "OPENAI_API_KEY",
    ):
        environment.pop(name, None)

    with log_path.open("w", encoding="utf-8") as log:
        server = subprocess.Popen(
            [
                sys.executable, "-m", "uvicorn", "local_rag.web:create_app",
                "--factory", "--host", "127.0.0.1", "--port", str(port),
            ],
            cwd=ROOT,
            env=environment,
            stdout=log,
            stderr=subprocess.STDOUT,
        )
        try:
            wait_for_server(server, base_url, log_path)
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch(headless=True)
                context = browser.new_context(accept_downloads=True)
                page = context.new_page()
                page.goto(base_url, wait_until="domcontentloaded")
                page.locator("#ask-form").wait_for(state="visible")

                # 使用真实空间选择器和上传界面导入仓库内示例资料。
                page.locator("#new-collection-name").fill(COLLECTION)
                page.locator('#create-collection-form button[type="submit"]').click()
                page.locator("#collection-select").wait_for(state="visible")
                page.wait_for_function(
                    "([selector, value]) => document.querySelector(selector).value === value",
                    arg=["#collection-select", COLLECTION],
                )
                page.locator("#upload-file").set_input_files(str(SAMPLE))
                page.locator("#import-button").click()
                page.locator("#import-feedback").wait_for(state="visible", timeout=60_000)
                feedback = page.locator("#import-feedback").inner_text()
                assert "已添加 1 份文档" in feedback, feedback

                page.locator("#question").fill(QUESTION)
                page.locator("#ask-button").click()
                page.locator(".answer-text").wait_for(state="visible", timeout=30_000)
                page.locator(".answer-export-button").first.wait_for(state="visible")
                answer = page.locator(".answer-text").inner_text()
                assert "30 天内可申请退款" in answer, f"检索问答未使用预期原文：{answer}"
                source_title = page.locator(".source-card .result-document").first.inner_text()

                # 点击问答卡片的导出入口，并核对实际下载文件。
                page.locator("#question").fill("尚未提交的新问题，不应改变已有回答的阅读稿。")
                with page.expect_response("**/api/answer-export") as response_info:
                    with page.expect_download(timeout=15_000) as download_info:
                        page.get_by_role("button", name="下载 Markdown 阅读稿", exact=True).click()
                downloaded = WORK / "阅读稿.md"
                download = download_info.value
                assert download.suggested_filename == "answer-note.md"
                download.save_as(downloaded)
                export_response = response_info.value
                assert export_response.ok
                assert "attachment" in export_response.headers["content-disposition"]
                assert downloaded.read_bytes() == export_response.body()
                markdown = downloaded.read_text(encoding="utf-8")
                plain_answer = re.sub(r"\[(\d+)\]\(<https?://[^>]+>\)", r"[\1]", markdown)
                assert QUESTION in markdown and answer in plain_answer
                assert "尚未提交的新问题" not in markdown
                assert f"知识库空间：** {COLLECTION}" in markdown
                assert source_title == SAMPLE.name
                assert source_title in markdown and "30 天内可申请退款" in markdown

                source_entries = re.findall(
                    r"^\[(\d+)\] \[([^\]]+)\]\(<(https?://[^>]+)>\) — (.+)$",
                    markdown,
                    flags=re.MULTILINE,
                )
                source_entry = next(
                    (
                        entry for entry in source_entries
                        if entry[1] == source_title and entry[3] == EXPECTED_LOCATION
                    ),
                    None,
                )
                assert source_entry, "阅读稿没有将资料位置链接到预期出处"
                citation_number, _, source_url, location = source_entry
                assert (
                    f"[{citation_number}] [{source_title}](<{source_url}>) — {location}\n\n"
                    f"> {EXPECTED_EXCERPT}"
                ) in markdown, "阅读稿摘录与对应出处不一致或未包含完整原文"
                parsed = urlparse(source_url)
                assert parsed.netloc == urlparse(base_url).netloc
                assert parse_qs(parsed.query).get("collection") == [COLLECTION]

                # 用全新浏览器会话打开出处，并从原文页返回同一知识库空间。
                source_context = browser.new_context()
                source_page = source_context.new_page()
                source_page.goto(source_url, wait_until="domcontentloaded")
                assert source_title in source_page.title()
                assert source_page.locator(".source-location").inner_text() == EXPECTED_LOCATION
                assert source_page.locator(".source-transcript pre").inner_text() == EXPECTED_EXCERPT
                assert COLLECTION in source_page.locator("body").inner_text()
                source_page.get_by_role("link", name="← 返回资料工作台").click()
                source_page.locator("#collection-select").wait_for(state="visible")
                source_page.wait_for_function(
                    "([selector, value]) => document.querySelector(selector).value === value",
                    arg=["#collection-select", COLLECTION],
                )
                source_context.close()

                # 默认空间不含该资料，错误空间参数也不能读取导入空间的引用。
                default_status = page.request.get(f"{base_url}/api/status?collection=default")
                assert default_status.ok and default_status.json()["passages"] == 0
                wrong_space_url = parsed._replace(query=urlencode({"collection": "default"})).geturl()
                assert page.request.get(wrong_space_url).status == 404

                page.screenshot(path=str(WORK / "回答页面.png"), full_page=True)
                page.locator("#collection-select").select_option("default")
                page.wait_for_function(
                    "document.querySelectorAll('.answer-text, .answer-export-button').length === 0"
                )

                browser.close()
        finally:
            server.terminate()
            try:
                server.wait(timeout=5)
            except subprocess.TimeoutExpired:
                server.kill()
                server.wait(timeout=5)

    print(f"已通过真实页面导入、提问并下载阅读稿：{downloaded}")
    print(f"已打开并核对同一资料空间的出处：{source_url}")
    print("已核对切换资料空间后清除旧回答及其导出入口。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
