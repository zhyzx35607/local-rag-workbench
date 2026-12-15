#!/usr/bin/env python3
"""通过真实浏览器验证 Markdown 引用清单预览和下载。"""

from __future__ import annotations

import os
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.error import URLError
from urllib.request import urlopen

from playwright.sync_api import Page, Response, sync_playwright


ROOT = Path(__file__).resolve().parents[1]
SAMPLE = ROOT / "examples" / "answer_export" / "退款须知.md"
COLLECTION = "引用清单导出冒烟验证"
QUESTION = "未拆封商品购买后多少天内可以申请退款？"
EXPECTED_LOCATION = "Heading: 退款须知 › 申请期限 · line 5"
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


def stop_server(server: subprocess.Popen[bytes]) -> None:
    server.terminate()
    try:
        server.wait(timeout=5)
    except subprocess.TimeoutExpired:
        server.kill()
        server.wait(timeout=5)


def response_markdown(response: Response) -> str:
    content_type = response.headers.get("content-type", "")
    if "json" in content_type:
        payload = response.json()
        if isinstance(payload, dict):
            for key in ("markdown", "content", "text"):
                value = payload.get(key)
                if isinstance(value, str):
                    return value
        raise AssertionError(f"引用清单预览响应没有 Markdown 字段：{payload!r}")
    return response.text()


def assert_visible_preview(page: Page, markdown: str) -> None:
    page.wait_for_function(
        """expected => {
          const normalize = value => value.replace(/\\r\\n/g, '\\n').trim();
          return [...document.querySelectorAll('pre, textarea, [class*=preview], [class*=citation-list]')]
            .some(element => {
              const style = window.getComputedStyle(element);
              const visible = style.display !== 'none' && style.visibility !== 'hidden'
                && !element.closest('[hidden]');
              const text = element instanceof HTMLTextAreaElement ? element.value : element.innerText;
              return visible && normalize(text || '').includes(normalize(expected));
            });
        }""",
        arg=markdown,
        timeout=10_000,
    )


def monitor_page(page: Page, browser_errors: list[str], server_errors: list[str]) -> None:
    page.on(
        "console",
        lambda message: browser_errors.append(message.text) if message.type == "error" else None,
    )
    page.on("pageerror", lambda error: browser_errors.append(str(error)))
    page.on(
        "response",
        lambda response: server_errors.append(f"{response.status} {response.url}")
        if response.status >= 500
        else None,
    )


def main() -> int:
    if not SAMPLE.is_file():
        raise FileNotFoundError(f"找不到样例资料：{SAMPLE}")

    with tempfile.TemporaryDirectory(prefix="citations-export-smoke-") as temporary:
        work = Path(temporary)
        port = available_port()
        base_url = f"http://127.0.0.1:{port}"
        log_path = work / "uvicorn.log"
        downloaded = work / "引用清单.md"
        environment = os.environ.copy()
        environment["LOCAL_RAG_DB"] = str(work / "collection.sqlite3")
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
                        browser_errors: list[str] = []
                        server_errors: list[str] = []
                        context.on(
                            "page",
                            lambda new_page: monitor_page(new_page, browser_errors, server_errors),
                        )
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
                        feedback = page.locator("#import-feedback")
                        feedback.wait_for(state="visible", timeout=60_000)
                        assert "已添加 1 份文档" in feedback.inner_text(), feedback.inner_text()

                        page.locator("#question").fill(QUESTION)
                        page.locator("#ask-button").click()
                        page.locator(".answer-text").wait_for(state="visible", timeout=30_000)
                        answer = page.locator(".answer-text").inner_text()
                        assert "30 天内可申请退款" in answer, f"检索问答未命中预期原文：{answer}"

                        source_cards = page.locator("#answer-area .source-card")
                        source_cards.first.wait_for(state="visible")
                        sources = [
                            {
                                "title": card.locator(".result-document").inner_text(),
                                "location": card.locator(".result-location").inner_text(),
                                "excerpt": card.locator(".result-excerpt").inner_text(),
                            }
                            for card in source_cards.all()
                        ]
                        matching_source = next(
                            (
                                source
                                for source in sources
                                if source["title"] == SAMPLE.name
                                and source["location"] == EXPECTED_LOCATION
                                and EXPECTED_EXCERPT in source["excerpt"]
                            ),
                            None,
                        )
                        assert matching_source, f"页面没有显示预期文件名、位置和摘录：{sources}"

                        preview_button = page.get_by_role(
                            "button", name="预览 Markdown 引用清单", exact=True
                        )
                        preview_button.wait_for(state="visible")
                        with page.expect_response("**/api/citations-preview**") as preview_info:
                            preview_button.click()
                        preview_response = preview_info.value
                        assert preview_response.ok, preview_response.text()
                        preview_markdown = response_markdown(preview_response)
                        assert SAMPLE.name in preview_markdown
                        assert EXPECTED_LOCATION in preview_markdown
                        assert EXPECTED_EXCERPT in preview_markdown

                        preview_page = page
                        other_pages = [candidate for candidate in context.pages if candidate != page]
                        if other_pages:
                            preview_page = other_pages[-1]
                            preview_page.wait_for_load_state("domcontentloaded")
                        assert_visible_preview(preview_page, preview_markdown)

                        download_button = page.get_by_role(
                            "button", name="下载 Markdown 引用清单", exact=True
                        )
                        with page.expect_response("**/api/citations-export**") as export_info:
                            with page.expect_download(timeout=15_000) as download_info:
                                download_button.click()
                        download = download_info.value
                        assert download.suggested_filename.endswith(".md"), download.suggested_filename
                        download.save_as(downloaded)
                        export_response = export_info.value
                        assert export_response.ok, export_response.text()
                        assert "attachment" in export_response.headers.get("content-disposition", "")
                        downloaded_bytes = downloaded.read_bytes()
                        assert downloaded_bytes == export_response.body()
                        downloaded_markdown = downloaded_bytes.decode("utf-8")
                        assert downloaded_markdown == preview_markdown
                        assert SAMPLE.name in downloaded_markdown
                        assert EXPECTED_LOCATION in downloaded_markdown
                        assert EXPECTED_EXCERPT in downloaded_markdown
                        assert not browser_errors, f"浏览器控制台或页面异常：{browser_errors}"
                        assert not server_errors, f"页面请求返回 HTTP 5xx：{server_errors}"
                        browser.close()
                    finally:
                        if browser.is_connected():
                            browser.close()
            finally:
                stop_server(server)

    print("已通过真实工作台导入样例、提问，并验证引用清单预览与 Markdown 下载。")
    print("已核对可见出处的文件名、位置、摘录，以及下载文件的实际内容。")
    print("隔离数据库、下载文件与服务日志已随临时目录清理。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
