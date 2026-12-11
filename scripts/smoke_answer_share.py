#!/usr/bin/env python3
"""通过真实工作台验证本地问答的分享预览、下载、引用定位和撤销。"""

from __future__ import annotations

import os
import socket
import subprocess
import sys
import tempfile
import time
from html import unescape
from pathlib import Path
from urllib.error import URLError
from urllib.parse import urljoin
from urllib.request import urlopen

from playwright.sync_api import expect, sync_playwright


ROOT = Path(__file__).resolve().parents[1]
SAMPLE = ROOT / "examples" / "answer_export" / "退款须知.md"
COLLECTION = "回答分享冒烟验证"
QUESTION = "未拆封商品购买后多少天内可以申请退款？"
ANSWER_FRAGMENT = "30 天内可申请退款"
EXCERPT = "未拆封商品自购买之日起 30 天内可申请退款。退货前请保留订单号并联系客服。"
LOCATION = "Heading: 退款须知 › 申请期限 · line 4"


def available_port() -> int:
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return int(listener.getsockname()[1])


def wait_for_server(server: subprocess.Popen[bytes], base_url: str, log_path: Path) -> None:
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline:
        if server.poll() is not None:
            log = log_path.read_text(encoding="utf-8", errors="replace")
            raise RuntimeError(f"工作台启动失败：{log[-4000:] or '无输出'}")
        try:
            with urlopen(f"{base_url}/api/status", timeout=2) as response:
                if response.status == 200:
                    return
        except (OSError, URLError, TimeoutError):
            time.sleep(0.1)
    log = log_path.read_text(encoding="utf-8", errors="replace")
    raise RuntimeError(f"等待工作台启动超时：{log[-4000:] or '无输出'}")


def has_source_link(page, source_url: str) -> bool:
    return any(
        urljoin(page.url, page.locator("a[href]").nth(index).get_attribute("href")) == source_url
        for index in range(page.locator("a[href]").count())
    )


def main() -> int:
    if not SAMPLE.is_file():
        raise FileNotFoundError(f"找不到样例资料：{SAMPLE}")

    temporary_root = ROOT / ".tmp"
    temporary_root.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="answer-share-", dir=temporary_root) as temporary:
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
                    feedback = page.locator("#import-feedback")
                    expect(feedback).to_contain_text("已添加 1 份文档", timeout=60_000)

                    page.locator("#question").fill(QUESTION)
                    page.locator("#ask-button").click()
                    answer_element = page.locator(".answer-text").first
                    expect(answer_element).to_be_visible(timeout=30_000)
                    expect(answer_element).to_contain_text(ANSWER_FRAGMENT)
                    answer = answer_element.inner_text()
                    source = page.locator(".source-card").first
                    source_title = source.locator(".result-document").inner_text()
                    expect(source.locator(".result-excerpt")).to_contain_text(EXCERPT)
                    source_url = urljoin(base_url, source.get_attribute("href"))
                    expect(page.locator("#answer-area .answer-share-preview-button")).to_be_visible()
                    page.locator("#chat-pin-toggle-button").click()
                    page.locator(".chat-pin-open-button").click()
                    detail = page.locator("#chat-pin-detail")
                    expect(detail.locator(".answer-text")).to_have_text(answer)
                    controls = detail.locator(".answer-share-row")

                    with page.expect_response("**/api/answer-shares/preview") as preview_response:
                        with page.expect_popup() as preview_popup:
                            controls.locator(".answer-share-preview-button").click()
                    preview = preview_popup.value
                    expect(preview.locator("body")).to_contain_text(QUESTION)
                    assert preview_response.value.ok
                    preview_html = unescape(preview_response.value.json()["html"])
                    assert QUESTION in preview_html and answer in preview_html
                    assert source_title in preview_html and EXCERPT in preview_html
                    assert LOCATION in preview_html and source_url in preview_html
                    expect(preview.locator("body")).to_contain_text(QUESTION)
                    expect(preview.locator("body")).to_contain_text(answer)
                    expect(preview.locator("body")).to_contain_text(source_title)
                    preview.close()

                    with page.expect_response("**/api/answer-shares") as create_response:
                        controls.locator(".answer-share-create-button").click()
                    assert create_response.value.ok
                    share = create_response.value.json()["share"]
                    assert share["collection"] == COLLECTION
                    assert share["question"] == QUESTION
                    assert share["answer"] == answer
                    share_url = urljoin(base_url, share["url"])
                    download_url = urljoin(base_url, share["download_url"])
                    status_response = page.request.post(
                        urljoin(base_url, "/api/answer-shares/status"),
                        data={
                            "collection": COLLECTION,
                            "question": QUESTION,
                            "answer": answer,
                            "mode": share["mode"],
                            "sources": share["sources"],
                        },
                    )
                    assert status_response.ok
                    assert status_response.json()["share"]["token"] == share["token"]

                    page.reload(wait_until="domcontentloaded")
                    page.locator(".chat-pin-open-button").click()
                    expect(controls.locator(".answer-share-open-button")).to_be_visible()
                    with page.expect_popup() as share_popup:
                        controls.locator(".answer-share-open-button").click()
                    shared_page = share_popup.value
                    shared_page.wait_for_load_state("domcontentloaded")
                    expect(shared_page.locator("body")).to_contain_text(QUESTION)
                    expect(shared_page.locator("body")).to_contain_text(answer)
                    expect(shared_page.locator("body")).to_contain_text(source_title)
                    expect(shared_page.locator("body")).to_contain_text(EXCERPT)
                    expect(shared_page.locator("body")).to_contain_text(LOCATION)
                    assert has_source_link(shared_page, source_url), "分享页没有回到原文位置的引用链接"
                    with shared_page.expect_download() as page_download_info:
                        shared_page.locator("#save-share").click()
                    page_saved_html = work / "页面保存的回答分享.html"
                    page_download_info.value.save_as(page_saved_html)
                    shared_page.evaluate(
                        "window.addEventListener('beforeprint', () => { window.sharePrinted = true; })"
                    )
                    shared_page.locator("#print-share").click()
                    shared_page.wait_for_function("window.sharePrinted === true")

                    with shared_page.expect_popup() as source_popup:
                        shared_page.locator("a.source-link").first.click()
                    source_page = source_popup.value
                    source_page.wait_for_load_state("domcontentloaded")
                    assert source_page.url == source_url
                    assert source_title in source_page.title()
                    assert source_page.locator(".source-location").inner_text() == LOCATION
                    assert source_page.locator(".source-transcript pre").inner_text() == EXCERPT
                    source_page.close()

                    with page.expect_download() as download_info:
                        controls.locator(".answer-share-download-button").click()
                    download = download_info.value
                    assert download.suggested_filename.endswith(".html")
                    saved_html = work / "回答分享.html"
                    download.save_as(saved_html)
                    download_response = page.request.get(download_url)
                    assert download_response.ok
                    assert saved_html.read_bytes() == download_response.body()
                    downloaded_html = unescape(saved_html.read_text(encoding="utf-8"))
                    assert QUESTION in downloaded_html and EXCERPT in downloaded_html
                    assert source_url in downloaded_html and LOCATION in downloaded_html

                    offline_page = context.new_page()
                    offline_page.goto(page_saved_html.as_uri(), wait_until="domcontentloaded")
                    expect(offline_page.locator("body")).to_contain_text(QUESTION)
                    expect(offline_page.locator("body")).to_contain_text(answer)
                    expect(offline_page.locator("body")).to_contain_text(EXCERPT)
                    assert has_source_link(offline_page, source_url)
                    offline_page.close()

                    with page.expect_response("**/api/answer-shares/*") as revoke_response:
                        controls.locator(".answer-share-revoke-button").click()
                    assert revoke_response.value.ok
                    assert page.request.get(share_url).status in {404, 410}
                    assert page.request.get(download_url).status in {404, 410}
                    expect(controls.locator(".answer-share-create-button")).to_be_visible()
                    expect(controls.locator(".answer-share-open-button")).to_be_hidden()
                    expect(controls.locator(".answer-share-download-button")).to_be_hidden()

                    browser.close()
            finally:
                server.terminate()
                try:
                    server.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    server.kill()
                    server.wait(timeout=5)

    print("已通过真实知识库导入、问答详情、分享预览、页面重开、打印、HTML 下载、原文定位与撤销检查。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
