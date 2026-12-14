#!/usr/bin/env python3
"""通过真实网页走通提问、选择引用、保存、搜索和导出问答笔记。"""

from __future__ import annotations

import os
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.error import URLError
from urllib.parse import parse_qs, urlparse
from urllib.request import urlopen

from playwright.sync_api import sync_playwright


ROOT = Path(__file__).resolve().parents[1]
SAMPLE = ROOT / "examples" / "answer_export" / "退款须知.md"
COLLECTION = "引用笔记冒烟验证"
QUESTION = "未拆封商品购买后多少天内可以申请退款？"
SELECTED_EXCERPT = "未拆封商品自购买之日起 30 天内可申请退款。"
TITLE = "退款期限与退货步骤"
RENAMED_TITLE = "未拆封商品的退款期限"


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


def start_server(port: int, environment: dict[str, str], log) -> subprocess.Popen[bytes]:
    return subprocess.Popen(
        [
            sys.executable, "-m", "uvicorn", "local_rag.web:create_app",
            "--factory", "--host", "127.0.0.1", "--port", str(port),
        ],
        cwd=ROOT,
        env=environment,
        stdout=log,
        stderr=subprocess.STDOUT,
    )


def stop_server(server: subprocess.Popen[bytes]) -> None:
    server.terminate()
    try:
        server.wait(timeout=5)
    except subprocess.TimeoutExpired:
        server.kill()
        server.wait(timeout=5)


def run_smoke(work: Path) -> None:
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

    downloaded = work / "问答笔记.md"
    source_url = ""
    console_errors: list[str] = []
    page_errors: list[str] = []
    http_5xx: list[str] = []

    def observe_page(page) -> None:
        page.on(
            "console",
            lambda message: console_errors.append(message.text)
            if message.type == "error"
            else None,
        )
        page.on("pageerror", lambda error: page_errors.append(str(error)))
        page.on(
            "response",
            lambda response: http_5xx.append(f"{response.status} {response.url}")
            if response.status >= 500
            else None,
        )

    with log_path.open("w", encoding="utf-8") as log:
        server = start_server(port, environment, log)
        try:
            wait_for_server(server, base_url, log_path)
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch(headless=True)
                context = browser.new_context(accept_downloads=True)
                page = context.new_page()
                observe_page(page)
                page.on("popup", observe_page)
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
                answer = page.locator(".answer-text").inner_text()
                assert "30 天内可申请退款" in answer, f"问答未使用预期原文：{answer}"

                # 从本次真实回答打开笔记表单，只选择一个引用并保留其原始定位信息。
                page.locator("#answer-note-save-button").click()
                title_input = page.locator("#answer-note-title")
                title_input.wait_for(state="visible")
                title_input.fill(TITLE)
                source_checkbox = page.locator(".answer-note-source-checkbox").first
                source_checkbox.check()
                page.locator("#answer-note-selected-excerpt").fill(SELECTED_EXCERPT)
                with page.expect_response(
                    lambda response: response.url.endswith("/api/answer-notes")
                    and response.request.method == "POST"
                ) as save_response:
                    page.locator("#answer-note-submit").click()
                assert save_response.value.ok, save_response.value.text()
                note = save_response.value.json()["note"]
                note_id = note["id"]
                assert note["title"] == TITLE
                assert note["question"] == QUESTION
                assert note["answer"] == answer
                assert note["collection"] == COLLECTION
                assert len(note["sources"]) == 1
                assert note["sources"][0]["selected_excerpt"] == SELECTED_EXCERPT
                assert note["sources"][0].get("location")
                assert note["created_at"]

                # 搜索后再次打开保存的笔记，并在列表入口编辑标题。
                page.locator("#show-answer-notes-view").click()
                search = page.locator("#answer-notes-search")
                search.fill(SELECTED_EXCERPT)
                card = page.locator(".answer-note-card").filter(has_text=QUESTION)
                card.wait_for(state="visible")
                card.locator(".answer-note-open-button").click()
                card.locator(".answer-note-detail").wait_for(state="visible")
                assert answer in card.locator(".answer-note-answer").inner_text()
                assert SELECTED_EXCERPT in card.inner_text()

                card.locator(".answer-note-edit-button").click()
                title_editor = card.locator(".answer-note-title-input")
                title_editor.wait_for(state="visible")
                title_editor.fill(RENAMED_TITLE)
                card.locator(".answer-note-title-save-button").click()
                card.get_by_text(RENAMED_TITLE, exact=True).wait_for(state="visible")
                edited = page.request.get(
                    f"{base_url}/api/answer-notes/{note_id}",
                    params={"collection": COLLECTION},
                )
                assert edited.ok and edited.json()["note"]["title"] == RENAMED_TITLE
                assert edited.json()["note"]["sources"][0]["selected_excerpt"] == SELECTED_EXCERPT

                source_link = card.locator(".answer-note-source-link").first
                source_url = source_link.get_attribute("href") or ""
                assert source_url
                assert parse_qs(urlparse(source_url).query).get("collection") == [COLLECTION]
                with page.expect_download(timeout=15_000) as download_info:
                    card.locator(".answer-note-export-button").click()
                download_info.value.save_as(downloaded)
                markdown = downloaded.read_text(encoding="utf-8")
                assert f"# {RENAMED_TITLE}" in markdown
                assert QUESTION in markdown and answer in markdown
                assert SELECTED_EXCERPT in markdown
                assert SAMPLE.name in markdown and source_url in markdown
                assert "退款须知.md" in markdown and COLLECTION in markdown

                # 来源链接指向当前知识库中的原始文档和片段。
                with page.expect_popup() as source_popup:
                    source_link.click()
                source_page = source_popup.value
                observe_page(source_page)
                source_page.wait_for_url("**/source/**")
                assert SAMPLE.name in source_page.title()
                assert SELECTED_EXCERPT in source_page.locator(".source-transcript pre").inner_text()
                assert source_page.locator(".source-location").is_visible()
                assert parse_qs(urlparse(source_page.url).query).get("collection") == [COLLECTION]
                source_page.close()
                assert not console_errors, f"浏览器 console.error：{console_errors}"
                assert not page_errors, f"浏览器页面异常：{page_errors}"
                assert not http_5xx, f"HTTP 5xx 响应：{http_5xx}"
                browser.close()
        finally:
            stop_server(server)

    print("已通过真实页面完成导入、提问、选择引用、保存、搜索、标题编辑、来源定位和 Markdown 导出")
    print(f"已核对导出文件：{downloaded.name}；浏览器错误、页面异常和 HTTP 5xx 均为 0")
    print(f"笔记来源可定位到：{source_url}")


def main() -> int:
    if not SAMPLE.is_file():
        raise FileNotFoundError(f"找不到样例资料：{SAMPLE}")

    with tempfile.TemporaryDirectory(prefix="answer-notes-smoke-") as temporary_dir:
        run_smoke(Path(temporary_dir))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
