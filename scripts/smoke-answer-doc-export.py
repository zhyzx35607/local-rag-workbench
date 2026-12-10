#!/usr/bin/env python3
"""通过真实浏览器导入本地资料、提问并核对 Word 回答文档。"""

from __future__ import annotations

import os
import shutil
import socket
import subprocess
import sys
import time
from io import BytesIO
from pathlib import Path
from urllib.error import URLError
from urllib.request import urlopen

from docx import Document
from playwright.sync_api import sync_playwright


ROOT = Path(__file__).resolve().parents[1]
SAMPLE = ROOT / "examples" / "answer_export" / "退款须知.md"
WORK = ROOT / ".tmp" / "answer-doc-export-smoke"
COLLECTION = "Word 导出冒烟验证"
QUESTION = "未拆封商品购买后多少天可以申请退款？质量问题退货运费由谁承担？"
EXPECTED_ANSWER_PARTS = (
    "未拆封商品自购买之日起 30 天内可申请退款",
    "因质量问题退货，由商家承担退货运费",
)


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
        "LOCAL_RAG_BASE_URL",
        "LOCAL_RAG_MODEL",
        "LOCAL_RAG_API_KEY",
        "OPENAI_BASE_URL",
        "OPENAI_API_BASE",
        "OPENAI_MODEL",
        "OPENAI_API_KEY",
    ):
        environment.pop(name, None)

    downloaded = WORK / "回答.docx"
    with log_path.open("w", encoding="utf-8") as log:
        server = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "uvicorn",
                "local_rag.web:create_app",
                "--factory",
                "--host",
                "127.0.0.1",
                "--port",
                str(port),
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
                try:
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
                    page.locator(".answer-docx-export-button").wait_for(state="visible")
                    answer = page.locator(".answer-text").inner_text()
                    for expected in EXPECTED_ANSWER_PARTS:
                        assert expected in answer, f"回答未覆盖预期原文：{answer}"

                    source_cards = page.locator("#answer-area .source-card")
                    sources = [
                        {
                            "title": card.locator(".result-document").inner_text(),
                            "location": card.locator(".result-location").inner_text(),
                            "url": card.get_attribute("href"),
                        }
                        for card in source_cards.all()
                    ]
                    assert len(sources) >= 2, f"本地问答没有返回多条引用：{sources}"
                    assert len({source["location"] for source in sources}) >= 2, sources

                    with page.expect_response("**/api/answer-export.docx") as response_info:
                        with page.expect_download(timeout=15_000) as download_info:
                            page.get_by_role("button", name="下载 Word 文档", exact=True).click()
                    download = download_info.value
                    assert download.suggested_filename == "answer.docx"
                    download.save_as(downloaded)
                    export_response = response_info.value
                    assert export_response.ok
                    assert "attachment" in export_response.headers["content-disposition"]
                    assert downloaded.read_bytes() == export_response.body()

                    # 直接打开下载文件，核对正文段落、来源位置和 DOCX 外链。
                    document = Document(downloaded)
                    paragraphs = document.paragraphs
                    text = "\n".join(paragraph.text for paragraph in paragraphs)
                    assert "知识库回答" in text
                    assert COLLECTION in text
                    assert QUESTION in text
                    for expected in EXPECTED_ANSWER_PARTS:
                        assert expected in text
                    assert "引用来源" in text
                    for source in sources:
                        assert source["title"] in text
                        assert source["location"] in text

                    links = {
                        relationship.target_ref
                        for relationship in document.part.rels.values()
                        if relationship.is_external
                    }
                    assert len(links) >= 2, f"Word 文件中缺少多条可点击出处：{links}"
                    assert all(url and url.startswith(base_url) for url in links), links
                    assert all(source["url"] for source in sources)
                    page.screenshot(path=str(WORK / "回答页面.png"), full_page=True)
                    browser.close()
                finally:
                    if browser.is_connected():
                        browser.close()
        finally:
            server.terminate()
            try:
                server.wait(timeout=5)
            except subprocess.TimeoutExpired:
                server.kill()
                server.wait(timeout=5)

    # 确认下载包仍可由标准 DOCX 解析器重新打开。
    Document(BytesIO(downloaded.read_bytes()))
    print(f"已通过真实工作台导入、问答并下载 Word 文档：{downloaded}")
    print(f"已核对问题、回答、{len(sources)} 条引用及 {len(links)} 个可点击出处链接。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
