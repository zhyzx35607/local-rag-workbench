#!/usr/bin/env python3
"""通过真实上传、限定范围问答和引用原文验证恢复链路。"""

from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.error import URLError
from urllib.parse import parse_qs, quote, urlencode, urlparse
from urllib.request import Request, urlopen

from playwright.sync_api import BrowserContext, Page, expect, sync_playwright


ROOT = Path(__file__).resolve().parents[1]
COLLECTION = "上传引用恢复冒烟验证"
QUESTION = "差旅住宿报销上限是多少？"
DOCUMENTS = {
    "差旅报销制度_2025版.md": ("500", "300"),
    "差旅报销制度_2024版.md": ("300", "500"),
}


def request_json(url: str, payload: dict[str, object] | None = None) -> dict[str, object]:
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    headers = {} if payload is None else {"Content-Type": "application/json"}
    with urlopen(Request(url, data=data, headers=headers), timeout=60) as response:
        return json.load(response)


def upload_document(base_url: str, filename: str, content: str) -> dict[str, object]:
    query = urlencode({"filename": filename, "collection": COLLECTION, "ocr": "false"})
    request = Request(
        f"{base_url}/api/upload?{query}",
        data=content.encode("utf-8"),
        headers={"Content-Type": "text/markdown; charset=utf-8"},
    )
    with urlopen(request, timeout=60) as response:
        return json.load(response)


def wait_for_server(base_url: str, server: subprocess.Popen[bytes], log_path: Path) -> None:
    for _ in range(300):
        if server.poll() is not None:
            raise RuntimeError(f"工作台启动失败：{log_path.read_text(encoding='utf-8')}")
        try:
            request_json(f"{base_url}/api/status")
            return
        except (OSError, URLError, TimeoutError):
            time.sleep(0.1)
    raise RuntimeError("等待工作台启动超时。")


def select_document(page: Page, document: dict[str, object]) -> None:
    page.locator("#question-source-search").fill("")
    for checkbox in page.locator("#question-source-options input").all():
        if checkbox.is_checked():
            checkbox.uncheck()
    page.locator(f'#question-source-options input[value="{document["id"]}"]').check()
    expect(page.locator("#question-source-summary")).to_contain_text("仅所选 1 份资料")
    expect(page.locator(".question-source-selected-list")).to_contain_text(str(document["title"]))


def ask_and_open_citation(
    page: Page, document: dict[str, object], amount: str, excluded_amount: str,
) -> None:
    select_document(page, document)
    page.locator("#question").fill(QUESTION)
    with page.expect_response("**/api/ask", timeout=30_000) as pending:
        page.locator("#ask-button").click()
    response = pending.value
    assert response.ok, response.text()
    answer = response.json()
    scope = answer["source_scope"]
    document_id = document["id"]
    title = str(document["title"])
    assert answer["mode"] == "extractive", answer
    assert scope["mode"] == "selected" and scope["document_ids"] == [document_id], scope
    assert scope["matched_document_ids"] == [document_id] and scope["result_count"] > 0, scope
    assert [item["title"] for item in scope["documents"]] == [title], scope
    assert amount in answer["answer"] and excluded_amount not in answer["answer"], answer
    sources = answer["sources"]
    assert sources and all(source["title"] == title for source in sources), answer
    source = next((item for item in sources if amount in item["excerpt"]), None)
    assert source is not None, answer

    expect(page.locator("#answer-area .answer-text")).to_contain_text(amount)
    expect(page.locator("#answer-area .answer-text")).not_to_contain_text(excluded_amount)
    expect(page.locator("#answer-area .answer-source-scope")).to_contain_text(title)
    with page.expect_popup() as popup:
        page.locator("#answer-area .source-card").filter(has_text=amount).first.click()
    reader = popup.value
    try:
        reader.wait_for_load_state("domcontentloaded")
        parsed_url = urlparse(reader.url)
        assert parsed_url.path == f'/source/{source["id"]}', reader.url
        assert parse_qs(parsed_url.query).get("collection") == [COLLECTION], reader.url
        original = reader.locator("#annotation-source-text")
        expect(original).to_be_visible()
        expect(original).to_have_attribute("data-passage-id", str(source["id"]))
        expect(original).to_have_attribute("data-collection", COLLECTION)
        expect(original).to_contain_text(amount)
        expect(original).not_to_contain_text(excluded_amount)
    finally:
        reader.close()
    print(f"通过：选择 {title} 后只回答并引用 {amount} 元原文。")


def monitor_page(
    page: Page, console_errors: list[str], page_errors: list[str], server_errors: list[str],
) -> None:
    page.on(
        "console",
        lambda message: console_errors.append(message.text) if message.type == "error" else None,
    )
    page.on("pageerror", lambda error: page_errors.append(str(error)))
    page.on(
        "response",
        lambda response: server_errors.append(f"{response.status} {response.url}")
        if response.status >= 500 else None,
    )


def run_smoke(work: Path) -> None:
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
    base_url = f"http://127.0.0.1:{port}"
    environment = os.environ.copy()
    environment["LOCAL_RAG_DB"] = str(work / "knowledge.sqlite3")
    environment["TMPDIR"] = str(work)
    environment["PYTHONDONTWRITEBYTECODE"] = "1"
    for name in (
        "LOCAL_RAG_BASE_URL", "LOCAL_RAG_MODEL", "LOCAL_RAG_API_KEY",
        "OPENAI_BASE_URL", "OPENAI_API_BASE", "OPENAI_MODEL", "OPENAI_API_KEY",
    ):
        environment.pop(name, None)

    log_path = work / "uvicorn.log"
    with log_path.open("w", encoding="utf-8") as log:
        server = subprocess.Popen(
            [
                sys.executable, "-m", "uvicorn", "local_rag.web:create_app", "--factory",
                "--host", "127.0.0.1", "--port", str(port),
            ],
            cwd=ROOT,
            env=environment,
            stdout=log,
            stderr=subprocess.STDOUT,
        )
        try:
            wait_for_server(base_url, server, log_path)
            request_json(f"{base_url}/api/collections", {"name": COLLECTION})
            for filename, (amount, _) in DOCUMENTS.items():
                content = f"# 差旅住宿\n差旅住宿每日报销上限为 {amount} 元。\n"
                uploaded = upload_document(base_url, filename, content)
                assert not uploaded.get("errors"), uploaded

            query = urlencode({"collection": COLLECTION})
            documents = request_json(f"{base_url}/api/documents?{query}")["documents"]
            by_title = {document["title"]: document for document in documents}
            assert set(by_title) == set(DOCUMENTS), documents

            with sync_playwright() as playwright:
                browser = playwright.chromium.launch(headless=True)
                context: BrowserContext = browser.new_context()
                console_errors: list[str] = []
                page_errors: list[str] = []
                server_errors: list[str] = []
                context.on(
                    "page",
                    lambda page: monitor_page(page, console_errors, page_errors, server_errors),
                )
                try:
                    page = context.new_page()
                    page.goto(
                        f"{base_url}/?collection={quote(COLLECTION)}",
                        wait_until="domcontentloaded",
                    )
                    expect(page.locator("#question-source-options input")).to_have_count(
                        len(DOCUMENTS), timeout=30_000,
                    )
                    for filename, (amount, excluded_amount) in DOCUMENTS.items():
                        ask_and_open_citation(page, by_title[filename], amount, excluded_amount)
                    assert not console_errors, console_errors
                    assert not page_errors, page_errors
                    assert not server_errors, server_errors
                finally:
                    context.close()
                    browser.close()
        finally:
            server.terminate()
            try:
                server.wait(timeout=5)
            except subprocess.TimeoutExpired:
                server.kill()
                server.wait(timeout=5)


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="import-citation-recovery-") as temporary:
        work = Path(temporary)
        tempfile.tempdir = str(work)
        try:
            run_smoke(work)
        except Exception as error:
            print(f"失败：{error}", file=sys.stderr)
            log_path = work / "uvicorn.log"
            if log_path.exists():
                log = log_path.read_text(encoding="utf-8").strip()
                if log:
                    print(f"工作台日志：\n{log}", file=sys.stderr)
            return 1
    print("上传引用恢复浏览器冒烟验证完成（本地提取式检索，无模型伪造）。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
