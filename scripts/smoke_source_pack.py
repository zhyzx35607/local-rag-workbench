#!/usr/bin/env python3
"""通过真实浏览器验证选择引用、导出资料包及返回原文。"""

from __future__ import annotations

import os
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path
from urllib.error import URLError
from urllib.parse import parse_qs, urljoin, urlparse
from urllib.request import urlopen

from playwright.sync_api import sync_playwright


ROOT = Path(__file__).resolve().parents[1]
SAMPLE = ROOT / "examples" / "answer_export" / "退款须知.md"
WORK = ROOT / ".tmp" / "source-pack-smoke"
COLLECTION = "引用资料包冒烟验证"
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

                page.locator("#new-collection-name").fill(COLLECTION)
                page.locator('#create-collection-form button[type="submit"]').click()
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
                page.locator("input.source-pack-checkbox").first.wait_for(state="visible")
                answer = page.locator(".answer-text").inner_text()
                assert "30 天内可申请退款" in answer, f"回答未使用预期原文：{answer}"

                checkboxes = page.locator("input.source-pack-checkbox")
                source_count = checkboxes.count()
                assert source_count > 0, "回答没有可选择的引用"
                checkboxes.first.check()
                source_title = page.locator(".source-card .result-document").first.inner_text()
                source_location = page.locator(".source-card .result-location").first.inner_text()
                source_href = page.locator(".source-card").first.get_attribute("href")
                source_url = urljoin(base_url, source_href or "")
                assert source_title == SAMPLE.name
                assert source_location == EXPECTED_LOCATION
                assert source_url

                with page.expect_response("**/api/source-pack") as response_info:
                    with page.expect_download(timeout=15_000) as download_info:
                        page.get_by_role("button", name="导出引用资料包", exact=True).click()
                downloaded = WORK / "引用资料包.md"
                download = download_info.value
                assert download.suggested_filename == "引用资料包.md"
                download.save_as(downloaded)
                response = response_info.value
                assert response.ok
                assert "attachment" in response.headers["content-disposition"]
                assert downloaded.read_bytes() == response.body()
                request_payload = response.request.post_data_json
                assert request_payload["source_numbers"] == [1], request_payload

                markdown = downloaded.read_text(encoding="utf-8")
                assert QUESTION in markdown and "30 天内可申请退款" in markdown
                assert COLLECTION in markdown
                assert source_title in markdown and EXPECTED_LOCATION in markdown
                assert EXPECTED_EXCERPT in markdown, "资料包未包含完整检索原文片段"
                assert source_url in markdown, "资料包未保留原文定位链接"
                if source_count > 1:
                    selected_section = markdown.split("## 已选引用", maxsplit=1)[1]
                    selected_source_lines = {
                        line for line in selected_section.splitlines() if line.startswith("[")
                    }
                    for number in range(2, source_count + 1):
                        assert not any(
                            line.startswith(f"[{number}] ") for line in selected_source_lines
                        ), f"资料包包含未选择的引用：[{number}]"

                parsed = urlparse(source_url)
                assert parsed.netloc == urlparse(base_url).netloc
                assert parse_qs(parsed.query).get("collection") == [COLLECTION]
                source_context = browser.new_context()
                source_page = source_context.new_page()
                source_page.goto(source_url, wait_until="domcontentloaded")
                assert source_title in source_page.title()
                assert source_page.locator(".source-location").inner_text() == EXPECTED_LOCATION
                assert source_page.locator(".source-transcript pre").inner_text() == EXPECTED_EXCERPT
                assert COLLECTION in source_page.locator("body").inner_text()
                source_context.close()

                page.screenshot(path=str(WORK / "引用资料包页面.png"), full_page=True)
                browser.close()
        finally:
            server.terminate()
            try:
                server.wait(timeout=5)
            except subprocess.TimeoutExpired:
                server.kill()
                server.wait(timeout=5)

    print(f"已通过真实页面导入、提问并导出引用资料包：{downloaded}")
    print(f"已核对来源标题、原文片段、定位和可访问链接：{source_url}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
