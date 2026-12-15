#!/usr/bin/env python3
"""Exercise scoped model answers, Markdown export, and retry in a real browser."""

from __future__ import annotations

import html
import json
import os
import re
import socket
import subprocess
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlparse
from urllib.request import urlopen

from playwright.sync_api import BrowserContext, Page, expect, sync_playwright


ROOT = Path(__file__).resolve().parents[1]
COLLECTION = "Markdown 答案导出冒烟验证"
QUESTION = "差旅住宿报销上限是多少？"
SELECTED_TITLE = "差旅住宿报销标准（脱敏现行版）.md"
EXCLUDED_TITLE = "差旅住宿报销标准（脱敏旧版）.md"
SELECTED_EXCERPT = "差旅住宿报销上限为每人每晚 500 元。申请时需提交住宿发票。"
EXCLUDED_EXCERPT = "差旅住宿报销上限为每人每晚 300 元。旧版专属内容：纸质登记。"
MODEL_NAME = "smoke-answer-markdown-model"
MODEL_ANSWER = "根据所选脱敏资料，差旅住宿报销上限为每人每晚 500 元。[1]"
RETRY_MESSAGE = "模拟临时导出失败，请重试。"
DRAFT_QUESTION = "尚未提交的草稿问题，不应出现在已生成的答案卡中。"


class ModelStubServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self) -> None:
        super().__init__(("127.0.0.1", 0), ModelStubHandler)
        self.captured_requests: list[dict[str, object]] = []
        self.capture_lock = threading.Lock()

    def snapshot(self) -> list[dict[str, object]]:
        with self.capture_lock:
            return list(self.captured_requests)


class ModelStubHandler(BaseHTTPRequestHandler):
    server: ModelStubServer

    def do_POST(self) -> None:
        length = int(self.headers.get("Content-Length", "0"))
        payload = json.loads(self.rfile.read(length).decode("utf-8"))
        with self.server.capture_lock:
            self.server.captured_requests.append({"path": self.path, "payload": payload})
        body = json.dumps(
            {"choices": [{"message": {"role": "assistant", "content": MODEL_ANSWER}}]},
            ensure_ascii=False,
        ).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format: str, *args: object) -> None:
        del format, args


def wait_for_app(base_url: str, server: subprocess.Popen[bytes], log_path: Path) -> None:
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline:
        if server.poll() is not None:
            break
        try:
            with urlopen(f"{base_url}/api/status", timeout=2) as response:
                if response.status == 200:
                    return
        except (OSError, TimeoutError):
            time.sleep(0.1)
    log = log_path.read_text(encoding="utf-8", errors="replace")
    raise RuntimeError(f"工作台未能就绪；服务日志：{log[-4000:] or '无输出'}")


def assert_model_request(model_server: ModelStubServer) -> None:
    captured = model_server.snapshot()
    assert len(captured) == 1, f"预期仅调用模型一次，实际请求为：{captured}"
    entry = captured[0]
    assert entry["path"] == "/v1/chat/completions", entry
    payload = entry["payload"]
    assert isinstance(payload, dict) and payload.get("model") == MODEL_NAME, payload
    messages = payload.get("messages")
    assert isinstance(messages, list) and messages, payload
    context = "\n".join(str(message.get("content", "")) for message in messages)
    assert QUESTION in context and SELECTED_EXCERPT in context, context
    assert SELECTED_TITLE.removesuffix(".md") in context, context
    assert EXCLUDED_TITLE.removesuffix(".md") not in context, context
    assert "300 元" not in context and "旧版专属内容" not in context, context


def unescape_markdown_text(value: str) -> str:
    unescaped = re.sub(
        r"\\([!\"#$%'()*+,\-./:<=>?@\[\]\\^_`{|}~])",
        r"\1",
        value,
    )
    return html.unescape(unescaped)


def run_browser(base_url: str, work: Path, model_server: ModelStubServer) -> dict[str, object]:
    console_errors: list[str] = []
    page_errors: list[str] = []
    server_errors: list[str] = []
    requests: dict[str, list[dict[str, object]]] = {
        "/api/ask": [], "/api/answer-preview": [], "/api/answer-export": [],
    }

    def monitor_page(page: Page) -> None:
        page.on("console", lambda message: console_errors.append(message.text)
                if message.type == "error" else None)
        page.on("pageerror", lambda error: page_errors.append(str(error)))
        page.on("response", lambda response: server_errors.append(
            f"{response.status} {response.url}") if response.status >= 500 else None)
        page.on("request", lambda request: requests[urlparse(request.url).path].append(
            request.post_data_json) if request.method == "POST"
            and urlparse(request.url).path in requests else None)

    def monitor_context(context: BrowserContext) -> None:
        context.on("page", monitor_page)

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        page: Page | None = None
        try:
            context = browser.new_context(accept_downloads=True)
            context.set_default_timeout(30_000)
            monitor_context(context)
            page = context.new_page()
            page.goto(base_url, wait_until="domcontentloaded")
            page.locator("#ask-form").wait_for(state="visible")
            page.locator("#new-collection-name").fill(COLLECTION)
            with page.expect_response(
                lambda response: response.request.method == "POST"
                and urlparse(response.url).path == "/api/collections",
                timeout=30_000,
            ) as pending:
                page.locator('#create-collection-form button[type="submit"]').click()
            response = pending.value
            assert response.ok, response.text()
            expect(page.locator("#collection-feedback")).to_contain_text(f'已创建资料集“{COLLECTION}”。')
            expect(page.locator("#collection-select")).to_have_value(COLLECTION)

            for count, title in enumerate((SELECTED_TITLE, EXCLUDED_TITLE), start=1):
                page.locator("#upload-file").set_input_files(str(work / title))
                with page.expect_response("**/api/upload?*", timeout=60_000) as pending:
                    page.locator("#import-button").click()
                response = pending.value
                assert response.ok, response.text()
                expect(page.locator("#import-feedback")).to_contain_text("已添加 1 份文档")
                expect(page.locator("#import-button")).to_be_enabled()
                expect(page.locator("#question-source-options input")).to_have_count(count)

            documents_response = page.request.get(
                f"{base_url}/api/documents?{urlencode({'collection': COLLECTION})}"
            )
            assert documents_response.ok, documents_response.text()
            documents = documents_response.json()["documents"]
            by_title = {document["title"]: document for document in documents}
            assert set(by_title) == {SELECTED_TITLE, EXCLUDED_TITLE}, documents
            selected_id = by_title[SELECTED_TITLE]["id"]
            page.locator(f'#question-source-options input[value="{selected_id}"]').check()
            expect(page.locator("#question-source-summary")).to_contain_text("仅所选 1 份资料")
            assert page.locator("#question-source-options input:checked").count() == 1
            assert model_server.snapshot() == [], model_server.snapshot()

            page.locator("#question").fill(QUESTION)
            with page.expect_response("**/api/ask", timeout=120_000) as pending:
                page.locator("#ask-button").click()
            response = pending.value
            assert response.ok, response.text()
            answer = response.json()
            assert requests["/api/ask"][0]["document_ids"] == [selected_id], requests
            assert requests["/api/ask"][0]["collection"] == COLLECTION, requests
            assert answer["mode"] == "llm" and answer["answer"] == MODEL_ANSWER, answer
            scope = answer["source_scope"]
            assert scope["mode"] == "selected" and scope["document_ids"] == [selected_id], scope
            assert scope["document_count"] == 1, scope
            assert scope["matched_document_ids"] == [selected_id], scope
            assert [document["title"] for document in scope["documents"]] == [SELECTED_TITLE], scope
            sources = answer["sources"]
            assert len(sources) == 1 and scope["result_count"] == 1, answer
            source = sources[0]
            assert source["document_id"] == selected_id and source["title"] == SELECTED_TITLE, source
            assert source["excerpt"] == SELECTED_EXCERPT, source
            expect(page.locator(".answer-text")).to_have_text(MODEL_ANSWER)
            expect(page.locator('.answer-mode[data-mode="llm"]')).to_be_visible()
            assert_model_request(model_server)
            (work / "answer.json").write_text(json.dumps(answer, ensure_ascii=False, indent=2), encoding="utf-8")

            page.locator("#question").fill(DRAFT_QUESTION)
            with page.expect_response("**/api/answer-preview") as pending:
                page.get_by_role("button", name="预览 Markdown 答案卡", exact=True).click()
            response = pending.value
            assert response.ok, response.text()
            preview = response.json()["markdown"]
            expect(page.locator(".answer-markdown-preview-content")).to_have_text(preview)
            assert_model_request(model_server)

            page.evaluate("""message => {
                const originalFetch = window.fetch;
                window.__smokeExportFailures = 0;
                window.fetch = function(input, options) {
                    if (new URL(input, location.href).pathname === '/api/answer-export') {
                        window.fetch = originalFetch;
                        window.__smokeExportFailures += 1;
                        return Promise.reject(new Error(message));
                    }
                    return originalFetch.call(this, input, options);
                };
            }""", RETRY_MESSAGE)
            downloads = []
            page.on("download", lambda download: downloads.append(download))
            export_button = page.get_by_role("button", name="下载 Markdown 答案卡", exact=True)
            markdown_feedback = page.locator(".answer-download-row .answer-export-feedback")
            expect(markdown_feedback).to_have_count(1)
            export_button.click()
            expect(markdown_feedback).to_have_text(
                "Markdown 答案卡下载失败，请点击“下载 Markdown 答案卡”重试。"
            )
            expect(export_button).to_be_enabled()
            expect(page.locator(".answer-text")).to_have_text(MODEL_ANSWER)
            assert not downloads and not requests["/api/answer-export"], requests
            assert page.evaluate("window.__smokeExportFailures") == 1
            assert_model_request(model_server)
            page.screenshot(path=str(work / "export-retry.png"), full_page=True)

            with page.expect_response("**/api/answer-export") as pending:
                with page.expect_download(timeout=15_000) as download_info:
                    export_button.click()
            response = pending.value
            assert response.ok, response.text()
            assert "attachment" in response.headers.get("content-disposition", ""), response.headers
            assert response.headers.get("content-type", "").startswith("text/markdown"), response.headers
            download = download_info.value
            assert download.suggested_filename == "answer-note.md", download.suggested_filename
            downloaded = work / download.suggested_filename
            download.save_as(downloaded)
            assert downloaded.read_bytes() == response.body()
            markdown = downloaded.read_text(encoding="utf-8")
            assert markdown == preview, markdown
            assert source["file"] not in markdown, markdown
            assert str(ROOT.resolve()) not in markdown, markdown
            plain_markdown = re.sub(r"\[(\d+)\]\(<https?://[^>]+>\)", r"[\1]", markdown)
            assert QUESTION in markdown and MODEL_ANSWER in plain_markdown, markdown
            assert DRAFT_QUESTION not in markdown, markdown
            assert f"**知识库空间：** {COLLECTION}" in markdown, markdown
            assert SELECTED_TITLE in markdown and f"> {SELECTED_EXCERPT}" in markdown, markdown
            assert EXCLUDED_TITLE not in markdown and "300 元" not in markdown, markdown
            assert "旧版专属内容" not in markdown, markdown
            entries = re.findall(r"^\[1\] \[([^\]]+)\]\(<(https?://[^>]+)>\) — (.+)$", markdown, re.MULTILINE)
            assert len(entries) == 1, markdown
            title, source_url, location = entries[0]
            assert title == SELECTED_TITLE, entries
            assert unescape_markdown_text(location) == source["location"], entries
            assert f"[1](<{source_url}>)" in markdown, markdown
            parsed_url = urlparse(source_url)
            assert parsed_url.netloc == urlparse(base_url).netloc, source_url
            assert parsed_url.path == f'/source/{source["id"]}', source_url
            assert parse_qs(parsed_url.query).get("collection") == [COLLECTION], source_url
            expect(markdown_feedback).to_have_text("已下载 Markdown 答案卡。")
            assert_model_request(model_server)
            page.screenshot(path=str(work / "answer-markdown-export.png"), full_page=True)

            source_context = browser.new_context()
            monitor_context(source_context)
            reader = source_context.new_page()
            reader.goto(source_url, wait_until="domcontentloaded")
            expect(reader.locator(".source-location")).to_have_text(source["location"])
            expect(reader.locator(".source-transcript pre")).to_have_text(SELECTED_EXCERPT)
            assert SELECTED_TITLE in reader.title(), reader.title()
            assert EXCLUDED_EXCERPT not in reader.locator("body").inner_text()
            source_context.close()

            assert_model_request(model_server)
            assert len(requests["/api/ask"]) == 1, requests
            assert len(requests["/api/answer-preview"]) == 1, requests
            assert len(requests["/api/answer-export"]) == 1, requests
            exported = requests["/api/answer-export"][0]
            assert exported["question"] == QUESTION and exported["answer"] == MODEL_ANSWER, exported
            assert exported["mode"] == "llm" and exported["collection"] == COLLECTION, exported
            assert [item["document_id"] for item in exported["sources"]] == [selected_id], exported
            assert len(downloads) == 1, downloads
            assert not console_errors, console_errors
            assert not page_errors, page_errors
            assert not server_errors, server_errors
            return {
                "status": "passed", "model_requests": 1, "ask_requests": 1,
                "preview_requests": 1, "export_requests": 1, "simulated_export_failures": 1,
                "console_errors": 0, "page_errors": 0, "http_5xx": 0,
                "artifacts": str(work), "download": str(downloaded),
                "screenshot": str(work / "answer-markdown-export.png"),
                "retry_screenshot": str(work / "export-retry.png"),
            }
        except Exception:
            if page is not None and not page.is_closed():
                try:
                    page.screenshot(path=str(work / "failure.png"), full_page=True, timeout=5_000)
                except Exception:
                    pass
            raise
        finally:
            browser.close()
            (work / "browser-observations.json").write_text(json.dumps({
                "console_errors": console_errors, "page_errors": page_errors,
                "http_5xx": server_errors, "requests": requests,
            }, ensure_ascii=False, indent=2), encoding="utf-8")


def main() -> int:
    work = Path(tempfile.mkdtemp(prefix="answer-markdown-export-smoke-", dir=os.environ.get("TMPDIR") or None))
    for title, excerpt in ((SELECTED_TITLE, SELECTED_EXCERPT), (EXCLUDED_TITLE, EXCLUDED_EXCERPT)):
        (work / title).write_text(f"# {title.removesuffix('.md')}\n\n## 住宿标准\n\n{excerpt}\n", encoding="utf-8")
    model_server = ModelStubServer()
    model_thread = threading.Thread(target=model_server.serve_forever, daemon=True)
    model_thread.start()
    app_server: subprocess.Popen[bytes] | None = None
    try:
        with socket.socket() as listener:
            listener.bind(("127.0.0.1", 0))
            app_port = listener.getsockname()[1]
        base_url = f"http://127.0.0.1:{app_port}"
        environment = os.environ.copy()
        environment.update({
            "LOCAL_RAG_DB": str(work / "workbench.sqlite3"),
            "LOCAL_RAG_BASE_URL": f"http://127.0.0.1:{model_server.server_port}/v1",
            "LOCAL_RAG_MODEL": MODEL_NAME, "LOCAL_RAG_API_KEY": "smoke-test-key",
        })
        for name in ("OPENAI_BASE_URL", "OPENAI_API_BASE", "OPENAI_MODEL", "OPENAI_API_KEY"):
            environment.pop(name, None)
        log_path = work / "uvicorn.log"
        with log_path.open("w", encoding="utf-8") as log:
            app_server = subprocess.Popen([
                sys.executable, "-m", "uvicorn", "local_rag.web:create_app", "--factory",
                "--host", "127.0.0.1", "--port", str(app_port),
            ], cwd=ROOT, env=environment, stdout=log, stderr=subprocess.STDOUT)
            wait_for_app(base_url, app_server, log_path)
            result = run_browser(base_url, work, model_server)
        print(json.dumps(result, ensure_ascii=False))
        return 0
    except Exception as error:
        print(json.dumps({"status": "failed", "error": str(error), "artifacts": str(work)}, ensure_ascii=False))
        raise
    finally:
        if app_server is not None and app_server.poll() is None:
            app_server.terminate()
            try:
                app_server.wait(timeout=5)
            except subprocess.TimeoutExpired:
                app_server.kill()
                app_server.wait(timeout=5)
        model_server.shutdown()
        model_server.server_close()
        model_thread.join(timeout=5)
        (work / "model-requests.json").write_text(json.dumps(model_server.snapshot(), ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    raise SystemExit(main())
