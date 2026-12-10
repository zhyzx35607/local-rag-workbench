#!/usr/bin/env python3
"""通过真实浏览器验证引用选择、资料包下载及原文回跳。"""

from __future__ import annotations

import os
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path
from urllib.error import URLError
from urllib.parse import parse_qs, urlparse
from urllib.request import urlopen

from playwright.sync_api import sync_playwright


ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / ".tmp" / "source-pack-smoke"
COLLECTION = "引用资料包冒烟验证"
QUESTION = "商品签收后多少天内可申请全额退款？"
SAMPLES = (
    (ROOT / "examples" / "answer_export" / "退款须知.md", "退款须知.md"),
    (ROOT / "examples" / "collections" / "项目甲" / "退款规则.md", "项目甲退款规则.md"),
    (ROOT / "examples" / "collections" / "项目乙" / "退款规则.md", "项目乙退款规则.md"),
)
EXPECTED_TITLE = "项目甲退款规则.md"
EXPECTED_TEXT = "项目甲的商品在签收后 30 天内可申请全额退款。"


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
    for sample, _filename in SAMPLES:
        if not sample.is_file():
            raise FileNotFoundError(f"找不到样例资料：{sample}")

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

                # 通过真实上传控件导入仓库中的三份退款资料，文件名保持唯一。
                for sample, filename in SAMPLES:
                    page.locator("#upload-file").set_input_files({
                        "name": filename,
                        "mimeType": "text/markdown",
                        "buffer": sample.read_bytes(),
                    })
                    page.locator("#import-button").click()
                    page.locator("#import-feedback").wait_for(state="visible", timeout=60_000)
                    feedback = page.locator("#import-feedback").inner_text()
                    assert "已添加 1 份文档" in feedback, feedback

                page.locator("#question").fill(QUESTION)
                with page.expect_response("**/api/ask") as ask_response_info:
                    page.locator("#ask-button").click()
                ask_response = ask_response_info.value
                assert ask_response.ok, ask_response.text()
                actual_answer = ask_response.json()
                sources = actual_answer["sources"]
                assert actual_answer["answer"].strip(), "工作台没有生成回答"
                assert len(sources) >= 2, f"需要多条实际检索引用以验证选择行为，得到 {len(sources)} 条"
                target_index = next(
                    (index for index, source in enumerate(sources) if source["title"] == EXPECTED_TITLE),
                    None,
                )
                assert target_index is not None, "实际检索结果没有项目甲退款规则"
                target_source = sources[target_index]
                assert EXPECTED_TEXT in target_source["excerpt"], target_source
                assert target_source["location"], "实际检索结果缺少原文定位"

                page.locator(".source-pack-source-checkbox").first.wait_for(state="visible")
                checkboxes = page.locator(".source-pack-source-checkbox")
                assert checkboxes.count() == len(sources)
                assert page.locator(".source-pack-export-button").is_disabled()
                assert page.locator(".source-pack-selection-status").inner_text() == "已选择 0 条引用"
                for index in range(checkboxes.count()):
                    if index == target_index:
                        checkboxes.nth(index).check()
                    else:
                        assert not checkboxes.nth(index).is_checked()
                assert page.locator(".source-pack-export-button").is_enabled()
                assert page.locator(".source-pack-selection-status").inner_text() == "已选择 1 条引用"

                with page.expect_response("**/api/source-pack-export") as export_response_info:
                    with page.expect_download(timeout=15_000) as download_info:
                        page.locator(".source-pack-export-button").click()
                export_response = export_response_info.value
                assert export_response.ok, export_response.text()
                assert export_response.headers["content-disposition"].find("source-pack.md") >= 0
                export_request = export_response.request.post_data_json
                assert len(export_request["sources"]) == 1
                selected_request_source = export_request["sources"][0]
                assert selected_request_source["id"] == target_source["id"]
                assert selected_request_source["citation_number"] == target_index + 1

                downloaded = WORK / "source-pack.md"
                download = download_info.value
                assert download.suggested_filename == "source-pack.md"
                download.save_as(downloaded)
                assert downloaded.read_bytes() == export_response.body()
                markdown = downloaded.read_text(encoding="utf-8")
                assert QUESTION in markdown
                assert actual_answer["answer"] in markdown
                assert f"知识库空间：** {COLLECTION}" in markdown
                assert EXPECTED_TITLE in markdown and EXPECTED_TEXT in markdown
                assert target_source["location"] in markdown
                assert all(
                    source["title"] not in markdown
                    for index, source in enumerate(sources)
                    if index != target_index
                ), "资料包包含了未勾选的检索来源"

                source_url = f"{base_url}{target_source['url']}"
                assert f"<{source_url}>" in markdown, "Markdown 缺少返回原文的定位链接"
                parsed = urlparse(source_url)
                assert parse_qs(parsed.query).get("collection") == [COLLECTION]

                source_page = context.new_page()
                source_page.goto(source_url, wait_until="domcontentloaded")
                assert EXPECTED_TITLE in source_page.title()
                assert source_page.locator(".source-location").inner_text() == target_source["location"]
                assert source_page.locator(".source-transcript pre").inner_text() == target_source["excerpt"]
                assert COLLECTION in source_page.locator("body").inner_text()
                source_page.get_by_role("link", name="← 返回资料工作台").click()
                source_page.locator("#collection-select").wait_for(state="visible")
                source_page.wait_for_function(
                    "([selector, value]) => document.querySelector(selector).value === value",
                    arg=["#collection-select", COLLECTION],
                )
                context.close()
                browser.close()
        finally:
            server.terminate()
            try:
                server.wait(timeout=5)
            except subprocess.TimeoutExpired:
                server.kill()
                server.wait(timeout=5)

    print(f"已通过真实页面导入、提问并导出单条引用资料包：{WORK / 'source-pack.md'}")
    print(f"已核对实际检索原文、定位及返回链接：{base_url}{target_source['url']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
