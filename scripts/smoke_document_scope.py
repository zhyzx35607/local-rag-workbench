#!/usr/bin/env python3
"""通过真实目录导入和浏览器问答验证限定资料范围。"""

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
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen

from playwright.sync_api import Page, expect, sync_playwright


ROOT = Path(__file__).resolve().parents[1]
COLLECTION = "资料范围冒烟验证"
QUESTION = "差旅住宿报销上限是多少？"
DOCUMENTS = {
    "差旅报销制度_2025版.md": "# 差旅住宿\n差旅住宿每日报销上限为 500 元。\n",
    "差旅报销制度_2024版.md": "# 差旅住宿\n差旅住宿每日报销上限为 300 元。\n",
    "会议室使用须知.md": "# 会议室使用\n会议室预约需提前一天申请。\n",
}


def request(base_url: str, path: str, body: dict[str, object] | None = None) -> dict[str, object]:
    data = None if body is None else json.dumps(body).encode("utf-8")
    headers = {} if body is None else {"Content-Type": "application/json"}
    with urlopen(Request(f"{base_url}{path}", data=data, headers=headers), timeout=30) as response:
        return json.load(response)


def wait_for_server(base_url: str, server: subprocess.Popen[bytes], log_path: Path) -> None:
    for _ in range(300):
        if server.poll() is not None:
            raise RuntimeError(f"工作台启动失败：{log_path.read_text(encoding='utf-8')}")
        try:
            request(base_url, "/api/status")
            return
        except (OSError, URLError, TimeoutError):
            time.sleep(0.1)
    raise RuntimeError("等待工作台启动超时。")


def select_document(page: Page, document: dict[str, object]) -> None:
    page.locator("#question-source-search").fill("")
    for checkbox in page.locator("#question-source-options input").all():
        if checkbox.is_checked():
            checkbox.uncheck()
    checkbox = page.locator(f'#question-source-options input[value="{document["id"]}"]')
    checkbox.check()
    expect(page.locator("#question-source-summary")).to_contain_text("仅所选 1 份资料")
    expect(page.locator(".question-source-selected-list")).to_contain_text(str(document["title"]))


def ask(page: Page, document: dict[str, object], expected_amount: str | None) -> None:
    select_document(page, document)
    page.locator("#question").fill(QUESTION)
    with page.expect_response("**/api/ask", timeout=30_000) as pending:
        page.locator("#ask-button").click()
    response = pending.value
    assert response.ok, response.text()
    answer = response.json()
    scope = answer["source_scope"]
    assert scope["mode"] == "selected" and scope["document_ids"] == [document["id"]], answer
    expect(page.locator("#answer-area .answer-source-scope")).to_contain_text(str(document["title"]))

    if expected_amount is None:
        assert answer["sources"] == [], answer
        assert scope["matched_document_ids"] == [] and scope["result_count"] == 0, answer
        expect(page.locator(".answer-source-scope-matches")).to_contain_text("未找到相关内容")
        print("通过：限定到无关资料时，浏览器显示未命中且没有混入差旅资料。")
        return

    assert scope["matched_document_ids"] == [document["id"]] and scope["result_count"] > 0, answer
    assert answer["sources"] and all(source["title"] == document["title"] for source in answer["sources"]), answer
    assert any(expected_amount in source["excerpt"] for source in answer["sources"]), answer
    other_amount = "300" if expected_amount == "500" else "500"
    assert expected_amount in answer["answer"] and other_amount not in answer["answer"], answer
    expect(page.locator("#answer-area .answer-text")).to_contain_text(expected_amount)
    print(f"通过：浏览器问答仅引用 {document['title']}，答案依据为 {expected_amount} 元。")


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="document-scope-smoke-") as temporary:
        work = Path(temporary)
        source_dir = work / "资料"
        source_dir.mkdir()
        for filename, content in DOCUMENTS.items():
            (source_dir / filename).write_text(content, encoding="utf-8")

        with socket.socket() as listener:
            listener.bind(("127.0.0.1", 0))
            port = listener.getsockname()[1]
        base_url = f"http://127.0.0.1:{port}"
        environment = os.environ.copy()
        environment["LOCAL_RAG_DB"] = str(work / "knowledge.sqlite3")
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
                request(base_url, "/api/collections", {"name": COLLECTION})
                imported = request(base_url, "/api/import", {
                    "path": str(source_dir), "collection": COLLECTION, "ocr": False,
                })
                assert not imported.get("errors"), imported

                query = urlencode({"collection": COLLECTION})
                documents = request(base_url, f"/api/documents?{query}")["documents"]
                by_title = {document["title"]: document for document in documents}
                assert set(by_title) == set(DOCUMENTS), documents

                with sync_playwright() as playwright:
                    browser = playwright.chromium.launch(headless=True)
                    try:
                        page = browser.new_page()
                        console_errors: list[str] = []
                        page_errors: list[str] = []
                        server_errors: list[str] = []
                        page.on(
                            "console",
                            lambda message: console_errors.append(message.text)
                            if message.type == "error" else None,
                        )
                        page.on("pageerror", lambda error: page_errors.append(str(error)))
                        page.on(
                            "response",
                            lambda response: server_errors.append(
                                f"{response.status} {response.url}"
                            ) if response.status >= 500 else None,
                        )
                        page.goto(
                            f"{base_url}/?collection={quote(COLLECTION)}",
                            wait_until="domcontentloaded",
                        )
                        expect(page.locator("#question-source-options input")).to_have_count(3, timeout=30_000)
                        ask(page, by_title["差旅报销制度_2025版.md"], "500")
                        ask(page, by_title["会议室使用须知.md"], None)
                        assert not console_errors, console_errors
                        assert not page_errors, page_errors
                        assert not server_errors, server_errors
                    finally:
                        browser.close()
            finally:
                server.terminate()
                try:
                    server.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    server.kill()
                    server.wait(timeout=5)

    print("资料范围浏览器冒烟验证完成。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
