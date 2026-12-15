#!/usr/bin/env python3
"""Verify browser-selected source scope reaches retrieval and model context."""

from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.error import URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from playwright.sync_api import BrowserContext, Page, expect, sync_playwright


ROOT = Path(__file__).resolve().parents[1]
SAMPLES = ROOT / "examples" / "question_source_filters"
COLLECTION = "提问前限定资料冒烟验证"
QUESTION = "差旅住宿报销上限是多少？"
SELECTED_TITLE = "差旅报销制度_2025版.md"
EXCLUDED_TITLE = "差旅报销制度_2024版.md"
UNRELATED_TITLE = "会议室使用须知.md"


class ModelStubServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, address: tuple[str, int]):
        super().__init__(address, ModelStubHandler)
        self.captured_requests: list[dict[str, object]] = []
        self.capture_lock = threading.Lock()


class ModelStubHandler(BaseHTTPRequestHandler):
    server: ModelStubServer

    def do_POST(self) -> None:
        length = int(self.headers.get("Content-Length", "0"))
        payload = json.loads(self.rfile.read(length).decode("utf-8"))
        with self.server.capture_lock:
            self.server.captured_requests.append({"path": self.path, "payload": payload})

        body = json.dumps(
            {
                "id": "smoke-prequery-source-answer",
                "object": "chat.completion",
                "choices": [
                    {
                        "index": 0,
                        "message": {
                            "role": "assistant",
                            "content": "差旅住宿报销上限为每人每晚 500 元。[1]",
                        },
                        "finish_reason": "stop",
                    }
                ],
            },
            ensure_ascii=False,
        ).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format: str, *args: object) -> None:
        del format, args


def request(url: str, payload: dict[str, object] | None = None) -> dict[str, object]:
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    headers = {} if payload is None else {"Content-Type": "application/json"}
    with urlopen(Request(url, data=data, headers=headers), timeout=120) as response:
        return json.load(response)


def wait_for_app(base_url: str, server: subprocess.Popen[bytes], log_path: Path) -> None:
    for _ in range(300):
        if server.poll() is not None:
            raise RuntimeError(f"工作台启动失败：{log_path.read_text(encoding='utf-8')}")
        try:
            request(f"{base_url}/api/status")
            return
        except (OSError, URLError, TimeoutError):
            time.sleep(0.1)
    raise RuntimeError("等待工作台启动超时。")


def install_browser_monitors(
    context: BrowserContext,
    console_errors: list[str],
    page_errors: list[str],
    server_errors: list[str],
) -> None:
    def monitor_page(page: Page) -> None:
        page.on(
            "console",
            lambda message: console_errors.append(message.text)
            if message.type == "error"
            else None,
        )
        page.on("pageerror", lambda error: page_errors.append(str(error)))
        page.on(
            "response",
            lambda response: server_errors.append(f"{response.status} {response.url}")
            if response.status >= 500
            else None,
        )

    context.on("page", monitor_page)
    for page in context.pages:
        monitor_page(page)


def assert_model_context(captured: list[dict[str, object]], selected_id: int) -> None:
    assert captured, "模型替身没有收到任何生成请求。"
    for entry in captured:
        assert entry["path"] == "/v1/chat/completions", entry
        payload = entry["payload"]
        assert isinstance(payload, dict), entry
        assert payload.get("model") == "smoke-prequery-model", payload
        messages = payload.get("messages")
        assert isinstance(messages, list) and messages, payload
        combined = "\n".join(
            str(message.get("content", ""))
            for message in messages
            if isinstance(message, dict)
        )
        assert "国内公务出差的住宿报销上限调整为每人每晚 500 元" in combined, combined
        assert SELECTED_TITLE.removesuffix(".md") in combined, combined
        assert "300 元" not in combined, combined
        assert EXCLUDED_TITLE.removesuffix(".md") not in combined, combined
        assert UNRELATED_TITLE.removesuffix(".md") not in combined, combined
        assert "会议组织者可在工作台预约会议室" not in combined, combined
    assert selected_id > 0


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="prequery-source-smoke-") as temporary:
        work = Path(temporary)
        model_server = ModelStubServer(("127.0.0.1", 0))
        model_thread = threading.Thread(target=model_server.serve_forever, daemon=True)
        model_thread.start()
        model_port = model_server.server_address[1]
        model_url = f"http://127.0.0.1:{model_port}/v1"

        with socket.socket() as listener:
            listener.bind(("127.0.0.1", 0))
            app_port = listener.getsockname()[1]
        base_url = f"http://127.0.0.1:{app_port}"
        environment = os.environ.copy()
        environment["LOCAL_RAG_DB"] = str(work / "workbench.sqlite3")
        environment["LOCAL_RAG_BASE_URL"] = model_url
        environment["LOCAL_RAG_MODEL"] = "smoke-prequery-model"
        environment["LOCAL_RAG_API_KEY"] = "smoke-test-key"
        for name in ("OPENAI_BASE_URL", "OPENAI_API_BASE", "OPENAI_MODEL", "OPENAI_API_KEY"):
            environment.pop(name, None)

        log_path = work / "uvicorn.log"
        with log_path.open("w", encoding="utf-8") as log:
            app_server = subprocess.Popen(
                [
                    sys.executable,
                    "-m",
                    "uvicorn",
                    "local_rag.web:create_app",
                    "--factory",
                    "--host",
                    "127.0.0.1",
                    "--port",
                    str(app_port),
                ],
                cwd=ROOT,
                env=environment,
                stdout=log,
                stderr=subprocess.STDOUT,
            )
            try:
                wait_for_app(base_url, app_server, log_path)
                request(f"{base_url}/api/collections", {"name": COLLECTION})
                imported = request(
                    f"{base_url}/api/import",
                    {"path": str(SAMPLES), "collection": COLLECTION, "ocr": False},
                )
                assert not imported.get("errors"), imported
                documents_url = f"{base_url}/api/documents?{urlencode({'collection': COLLECTION})}"
                documents = request(documents_url)["documents"]
                by_title = {document["title"]: document for document in documents}
                assert set(by_title) == {SELECTED_TITLE, EXCLUDED_TITLE, UNRELATED_TITLE}, documents
                selected = by_title[SELECTED_TITLE]

                # Verify the retrieval endpoint independently before asking through the
                # browser.  This keeps the smoke check useful when the answer endpoint
                # happens to return a model response despite an incorrectly scoped search.
                search_query = urlencode({
                    'q': '住宿报销上限',
                    'collection': COLLECTION,
                    'document_ids': selected['id'],
                })
                search_url = f"{base_url}/api/search?{search_query}"
                search = request(search_url)
                search_results = search["results"]
                search_scope = search["source_scope"]
                assert search_results, search
                assert search_scope["mode"] == "selected", search_scope
                assert search_scope["document_ids"] == [selected["id"]], search_scope
                assert search_scope["matched_document_ids"] == [selected["id"]], search_scope
                assert search_scope["result_count"] == len(search_results), search_scope
                assert all(
                    result["document_id"] == selected["id"]
                    and result["title"] == SELECTED_TITLE
                    and EXCLUDED_TITLE not in result["title"]
                    and UNRELATED_TITLE not in result["title"]
                    and "300 元" not in result["excerpt"]
                    for result in search_results
                ), search_results
                assert any("500 元" in result["excerpt"] for result in search_results), search_results

                console_errors: list[str] = []
                page_errors: list[str] = []
                server_errors: list[str] = []
                request_payloads: list[dict[str, object]] = []
                screenshot_path: Path | None = None
                with tempfile.NamedTemporaryFile(
                    prefix="smoke-prequery-sources-", suffix=".png", delete=False
                ) as screenshot_file:
                    screenshot_path = Path(screenshot_file.name)

                with sync_playwright() as playwright:
                    browser = playwright.chromium.launch(headless=True)
                    try:
                        context = browser.new_context()
                        install_browser_monitors(
                            context, console_errors, page_errors, server_errors
                        )
                        page = context.new_page()
                        page.on(
                            "request",
                            lambda browser_request: request_payloads.append(
                                json.loads(browser_request.post_data)
                            )
                            if browser_request.url.endswith("/api/ask")
                            and browser_request.method == "POST"
                            and browser_request.post_data
                            else None,
                        )
                        page.goto(base_url, wait_until="domcontentloaded")
                        page.locator("#collection-select").select_option(label=COLLECTION)
                        expect(page.locator("#question-source-options input")).to_have_count(
                            3, timeout=30_000
                        )

                        selected_checkbox = page.locator(
                            f'#question-source-options input[value="{selected["id"]}"]'
                        )
                        selected_checkbox.check()
                        expect(page.locator("#question-source-summary")).to_contain_text(
                            "仅所选 1 份资料"
                        )
                        expect(page.locator(".question-source-selected-list")).to_contain_text(
                            SELECTED_TITLE
                        )
                        page.locator("#question").fill(QUESTION)
                        with page.expect_response("**/api/ask", timeout=120_000) as pending:
                            page.locator("#ask-button").click()
                        response = pending.value
                        assert response.ok, response.text()
                        answer = response.json()

                        assert len(request_payloads) == 1, request_payloads
                        submitted = request_payloads[0]
                        assert submitted.get("document_ids") == [selected["id"]], submitted
                        assert submitted.get("collection") == COLLECTION, submitted
                        scope = answer["source_scope"]
                        assert scope["mode"] == "selected", scope
                        assert scope["document_ids"] == [selected["id"]], scope
                        assert scope["document_count"] == 1, scope
                        assert [document["title"] for document in scope["documents"]] == [
                            SELECTED_TITLE
                        ], scope
                        assert scope["matched_document_ids"] == [selected["id"]], scope
                        assert scope["result_count"] > 0, scope
                        sources = answer["sources"]
                        assert sources and all(
                            source["document_id"] == selected["id"]
                            and source["title"] == SELECTED_TITLE
                            for source in sources
                        ), sources
                        assert all(
                            "300 元" not in source["excerpt"]
                            and EXCLUDED_TITLE not in source["title"]
                            and UNRELATED_TITLE not in source["title"]
                            for source in sources
                        ), sources
                        assert any("500 元" in source["excerpt"] for source in sources), sources
                        assert answer["mode"] == "llm", answer
                        assert "500 元" in answer["answer"] and "300 元" not in answer["answer"], answer
                        expect(page.locator("#answer-area .answer-text")).to_contain_text("500 元")

                        with page.expect_popup() as popup:
                            page.locator("#answer-area .source-card").first.click()
                        reader = popup.value
                        reader.wait_for_load_state("domcontentloaded")
                        assert reader.url.split("#", 1)[0].split("?", 1)[0].endswith(
                            f'/source/{sources[0]["id"]}'
                        ), reader.url
                        expect(reader.locator("#annotation-source-text")).to_contain_text(
                            "500 元"
                        )
                        reader.close()

                        with model_server.capture_lock:
                            captured = list(model_server.captured_requests)
                        assert_model_context(captured, selected["id"])
                        page.screenshot(path=str(screenshot_path), full_page=True)

                        assert not console_errors, console_errors
                        assert not page_errors, page_errors
                        assert not server_errors, server_errors
                        print(
                            "通过：浏览器提问仅提交 2025 版资料，API 来源和模型上下文均未包含未选资料。"
                        )
                        print(
                            f"浏览器错误：console={len(console_errors)}，pageerror={len(page_errors)}，HTTP 5xx={len(server_errors)}。"
                        )
                    finally:
                        browser.close()
                assert screenshot_path is not None and screenshot_path.is_file()
                print(f"截图已保存：{screenshot_path}")
                print(
                    f"捕获模型生成请求：{len(model_server.captured_requests)} 次，截图路径保留在临时目录中。"
                )
            finally:
                app_server.terminate()
                try:
                    app_server.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    app_server.kill()
                    app_server.wait(timeout=5)
                model_server.shutdown()
                model_server.server_close()
                model_thread.join(timeout=5)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
