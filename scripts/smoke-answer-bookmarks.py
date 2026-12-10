#!/usr/bin/env python3
"""通过真实工作台验证问答收藏、引用回看和 Markdown 导出。"""

from __future__ import annotations

import os
import json
import socket
import subprocess
import sys
import tempfile
import time
from contextlib import ExitStack
from pathlib import Path
from urllib.error import URLError
from urllib.parse import parse_qs, quote, urlparse
from urllib.request import urlopen

from playwright.sync_api import sync_playwright


ROOT = Path(__file__).resolve().parents[1]
SAMPLE = ROOT / "examples" / "answer_export" / "退款须知.md"
WORK_ROOT = ROOT / ".tmp"
COLLECTION = "问答收藏冒烟验证"
QUESTION = "未拆封商品购买后多少天内可以申请退款？"
EXPECTED_ANSWER = "30 天内可申请退款"
EXPECTED_EXCERPT = "未拆封商品自购买之日起 30 天内可申请退款。退货前请保留订单号并联系客服。"
TOPIC = "售后政策"
NOTE = "复习未拆封商品的退款期限。"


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

    WORK_ROOT.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="answer-bookmarks-smoke-", dir=WORK_ROOT) as temporary:
        work = Path(temporary)
        port = available_port()
        base_url = f"http://127.0.0.1:{port}"
        log_path = work / "uvicorn.log"
        environment = os.environ.copy()
        environment["LOCAL_RAG_DB"] = str(work / "collection.sqlite3")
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
                with sync_playwright() as playwright, ExitStack() as browser_cleanup:
                    browser = playwright.chromium.launch(headless=True)
                    browser_cleanup.callback(browser.close)
                    page = browser.new_page(accept_downloads=True)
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
                    assert "已添加 1 份文档" in page.locator("#import-feedback").inner_text()

                    page.locator("#question").fill(QUESTION)
                    page.locator("#ask-button").click()
                    answer_card = page.locator(".answer-text")
                    answer_card.wait_for(state="visible", timeout=30_000)
                    answer = answer_card.inner_text()
                    assert EXPECTED_ANSWER in answer, f"问答没有检索到预期内容：{answer}"
                    answer_mode = page.locator(".answer-mode").get_attribute("data-mode")

                    page.locator(".answer-bookmark-button").click()
                    page.wait_for_function(
                        "selector => document.querySelector(selector)?.textContent.includes('已收藏为笔记')",
                        arg=".answer-bookmark-feedback",
                    )

                    page.locator("#show-answer-bookmarks-view").click()
                    view = page.locator("#answer-bookmarks-view")
                    view.wait_for(state="visible")
                    card = page.locator(".answer-bookmark-card[data-bookmark-id]").first
                    card.wait_for(state="visible")
                    assert QUESTION in card.inner_text()
                    assert EXPECTED_ANSWER in card.inner_text()
                    bookmark_id = int(card.get_attribute("data-bookmark-id"))
                    with urlopen(
                        f"{base_url}/api/answer-bookmarks?collection={quote(COLLECTION)}", timeout=5
                    ) as response:
                        saved_bookmarks = json.load(response)["bookmarks"]
                    saved_bookmark = next(
                        item for item in saved_bookmarks if item["id"] == bookmark_id
                    )
                    assert saved_bookmark["mode"] == answer_mode

                    # 编辑入口为收藏添加主题和个人笔记，并保留回答及出处。
                    card.locator(".answer-bookmark-edit-button").click()
                    card.locator(".answer-bookmark-topic-input").fill(TOPIC)
                    card.locator(".answer-bookmark-note-input").fill(NOTE)
                    card.locator(".answer-bookmark-update-button").click()
                    page.get_by_text("笔记已更新", exact=True).wait_for(state="visible")
                    card = page.locator(".answer-bookmark-card[data-bookmark-id]").first
                    card.wait_for(state="visible")
                    assert TOPIC in card.inner_text()
                    assert NOTE in card.inner_text()
                    assert EXPECTED_ANSWER in card.inner_text()

                    source_link = card.locator(".answer-bookmark-source-link").first
                    source_url = source_link.get_attribute("href")
                    assert source_url, "收藏笔记缺少来源链接"
                    source_url = source_url if source_url.startswith("http") else f"{base_url}{source_url}"
                    parsed_source = urlparse(source_url)
                    assert parse_qs(parsed_source.query).get("collection") == [COLLECTION]
                    source_page = browser.new_page()
                    source_page.goto(source_url, wait_until="domcontentloaded")
                    assert SAMPLE.name in source_page.title()
                    assert EXPECTED_EXCERPT in source_page.locator(".source-transcript pre").inner_text()
                    source_page.close()

                    # 刷新后重新打开笔记区，验证数据库持久化及 Markdown 下载内容。
                    page.reload(wait_until="domcontentloaded")
                    page.locator("#show-answer-bookmarks-view").click()
                    restored_card = page.locator(".answer-bookmark-card[data-bookmark-id]").first
                    restored_card.wait_for(state="visible")
                    assert TOPIC in restored_card.inner_text()
                    assert NOTE in restored_card.inner_text()
                    with page.expect_download(timeout=15_000) as download_info:
                        restored_card.locator(".answer-bookmark-export-button").click()
                    download = download_info.value
                    assert download.suggested_filename.endswith(".md")
                    markdown_path = work / "问答笔记.md"
                    download.save_as(markdown_path)
                    markdown = markdown_path.read_text(encoding="utf-8")
                    assert f"**主题：** {TOPIC}" in markdown
                    assert NOTE in markdown
                    assert QUESTION in markdown and EXPECTED_ANSWER in markdown
                    assert SAMPLE.name in markdown and EXPECTED_EXCERPT in markdown
                    assert source_url in markdown or parsed_source.path in markdown

                    # 删除入口移除已导出的笔记，来源数据不会再出现在列表中。
                    restored_card.locator(".answer-bookmark-delete-button").click()
                    page.wait_for_function(
                        "() => document.querySelectorAll('.answer-bookmark-card[data-bookmark-id]').length === 0"
                    )
            finally:
                server.terminate()
                try:
                    server.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    server.kill()
                    server.wait(timeout=5)

    print("已通过真实问答、收藏、主题和笔记编辑、来源回看、持久化、Markdown 导出及删除验证。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
