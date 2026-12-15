#!/usr/bin/env python3
"""启动真实工作台，验证按来源文件筛选回答引用和打开引用片段。"""

from __future__ import annotations

import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urlparse
from urllib.request import Request, urlopen

from playwright.sync_api import ConsoleMessage, Page, Response, expect, sync_playwright


ROOT = Path(__file__).resolve().parents[1]
SAMPLES = ROOT / "examples" / "question_source_filters"
COLLECTION = "本地资料文件筛选冒烟验证"
DOCUMENT_TITLE = "差旅报销制度_2025版.md"
OLDER_DOCUMENT_TITLE = "差旅报销制度_2024版.md"
QUESTION = "国内公务出差住宿报销上限是多少？"
EXPECTED = "500 元"


def request(url: str, payload: dict | None = None, timeout: float = 30) -> dict:
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    headers = {"Content-Type": "application/json"}
    with urlopen(Request(url, data=data, headers=headers), timeout=timeout) as response:
        return json.load(response)


def verify_citations(page: Page, base: str) -> None:
    page.goto(base, wait_until="domcontentloaded")
    page.locator("#collection-select").select_option(label=COLLECTION)
    page.locator("#question").fill(QUESTION)
    with page.expect_response("**/api/ask", timeout=120_000) as pending:
        page.locator("#ask-button").click()
    response = pending.value
    assert response.ok, response.text()
    answer = response.json()
    scope = answer["source_scope"]
    assert scope["mode"] == "all" and scope["document_count"] == 3, scope
    assert answer["mode"] == "extractive" and EXPECTED in answer["answer"], answer
    sources = answer["sources"]
    titles = [source["title"] for source in sources]
    assert {DOCUMENT_TITLE, OLDER_DOCUMENT_TITLE}.issubset(titles), sources
    matching = [source for source in sources if source["title"] == DOCUMENT_TITLE]
    passage = next(source for source in matching if EXPECTED in source["excerpt"])

    answer_text = page.locator("#answer-area .answer-text")
    search = page.locator("#answer-source-file-search")
    status = page.locator("#answer-source-filter-status")
    empty = page.locator("#answer-source-filter-empty")
    rows = page.locator("#answer-source-filter-results .source-pack-source-row:visible")
    expect(answer_text).to_have_text(answer["answer"])
    expect(rows.locator(".result-document")).to_have_text(titles)
    expect(status).to_have_text(f"显示 {len(sources)} / {len(sources)} 条引用")
    expect(empty).to_be_hidden()

    search.fill("不存在的来源.md")
    expect(rows).to_have_count(0)
    expect(empty).to_be_visible()
    expect(empty).to_contain_text("没有匹配的来源文件。")
    expect(status).to_have_text(f"显示 0 / {len(sources)} 条引用")

    search.fill(DOCUMENT_TITLE)
    expect(rows.locator(".result-document")).to_have_text([DOCUMENT_TITLE] * len(matching))
    expect(status).to_have_text(f"显示 {len(matching)} / {len(sources)} 条引用")
    expect(empty).to_be_hidden()
    citation = rows.locator(".source-card").filter(has_text=passage["excerpt"])
    with page.expect_popup() as popup:
        citation.click()
    reader = popup.value
    reader.wait_for_load_state("load")
    url = urlparse(reader.url)
    assert url.path == f'/source/{passage["id"]}', reader.url
    assert parse_qs(url.query).get("collection") == [COLLECTION], reader.url
    original = reader.locator("#annotation-source-text")
    expect(original).to_be_visible()
    expect(original).to_have_attribute("data-passage-id", str(passage["id"]))
    expect(original).to_have_attribute("data-collection", COLLECTION)
    expect(original).to_have_text(passage["excerpt"])
    reader.close()

    search.clear()
    expect(rows.locator(".result-document")).to_have_text(titles)
    expect(status).to_have_text(f"显示 {len(sources)} / {len(sources)} 条引用")
    expect(empty).to_be_hidden()
    expect(answer_text).to_have_text(answer["answer"])
    print(f"通过文件名筛选和清空恢复验证，已打开 {DOCUMENT_TITLE} 中显示 {EXPECTED} 的引用原文。")


def verify_browser(base: str) -> None:
    errors: list[str] = []

    def record_console(message: ConsoleMessage) -> None:
        if message.type == "error":
            errors.append(f"console.error {message.text}")

    def record_page_error(error: Exception) -> None:
        errors.append(f"pageerror {error}")

    def record_response(response: Response) -> None:
        if response.status >= 500:
            errors.append(f"HTTP {response.status} {response.url}")

    def observe_page(page: Page) -> None:
        page.on("console", record_console)
        page.on("pageerror", record_page_error)
        page.on("response", record_response)

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        try:
            context = browser.new_context()
            context.on("page", observe_page)
            verify_citations(context.new_page(), base)
        finally:
            browser.close()
    assert not errors, "\n".join(errors)


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="source-file-filter-") as temporary:
        runtime = Path(temporary)
        samples = runtime / "documents"
        shutil.copytree(SAMPLES, samples)
        with socket.socket() as listener:
            listener.bind(("127.0.0.1", 0))
            port = listener.getsockname()[1]
        base = f"http://127.0.0.1:{port}"
        environment = os.environ.copy()
        environment["LOCAL_RAG_DB"] = str(runtime / "workbench.sqlite3")
        for name in (
            "LOCAL_RAG_BASE_URL", "LOCAL_RAG_MODEL", "LOCAL_RAG_API_KEY",
            "OPENAI_BASE_URL", "OPENAI_API_BASE", "OPENAI_MODEL", "OPENAI_API_KEY",
        ):
            environment.pop(name, None)

        with (runtime / "uvicorn.log").open("w", encoding="utf-8") as log:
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
                for _ in range(300):
                    if server.poll() is not None:
                        raise RuntimeError((runtime / "uvicorn.log").read_text(encoding="utf-8"))
                    try:
                        request(f"{base}/api/status", timeout=1)
                        break
                    except HTTPError:
                        raise
                    except (URLError, TimeoutError):
                        time.sleep(0.1)
                else:
                    raise RuntimeError("等待本地工作台启动超时。")

                request(f"{base}/api/collections", {"name": COLLECTION})
                imported = request(f"{base}/api/import", {"path": str(samples), "collection": COLLECTION})
                assert not imported.get("errors"), imported
                verify_browser(base)
            finally:
                server.terminate()
                try:
                    server.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    server.kill()
                    server.wait(timeout=5)

    print("本地资料文件筛选与片段定位冒烟验证完成。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
