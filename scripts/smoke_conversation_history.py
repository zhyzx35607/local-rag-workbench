#!/usr/bin/env python3
"""通过真实 Uvicorn 服务和浏览器验证会话历史与引用持久化。"""

from __future__ import annotations

import os
import socket
import subprocess
import sys
import tempfile
import time
from datetime import datetime
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urljoin, urlsplit
from urllib.request import urlopen

from playwright.sync_api import APIResponse, Page, sync_playwright


ROOT = Path(__file__).resolve().parents[1]
COLLECTION = "conversation-smoke"
SAMPLES = (
    (
        "cancellation-policy-2024.md",
        "How many days before departure can a customer cancel without a fee?",
    ),
    (
        "field-notes.md",
        "When is the public water station open?",
    ),
)
SESSION_TITLE = "Conversation history smoke test"
RENAMED_TITLE = "Renamed conversation history smoke test"
OTHER_SESSION_TITLE = "Other knowledge base smoke test"
MODEL_ENVIRONMENT = (
    "LOCAL_RAG_BASE_URL",
    "LOCAL_RAG_MODEL",
    "LOCAL_RAG_API_KEY",
    "OPENAI_BASE_URL",
    "OPENAI_API_BASE",
    "OPENAI_MODEL",
    "OPENAI_API_KEY",
)


class BrowserRequests:
    def __init__(self, page: Page, base_url: str, server_errors: list[str]) -> None:
        self.page = page
        self.base_url = base_url
        self.server_errors = server_errors

    def _send(self, method: str, path: str, **kwargs) -> APIResponse:
        response = getattr(self.page.request, method)(urljoin(self.base_url, path), **kwargs)
        if response.status >= 500:
            self.server_errors.append(f"HTTP {response.status}: {response.url}")
        return response

    def get(self, path: str, **kwargs) -> APIResponse:
        return self._send("get", path, **kwargs)

    def post(self, path: str, **kwargs) -> APIResponse:
        return self._send("post", path, **kwargs)

    def patch(self, path: str, **kwargs) -> APIResponse:
        return self._send("patch", path, **kwargs)

    def delete(self, path: str, **kwargs) -> APIResponse:
        return self._send("delete", path, **kwargs)


def available_port() -> int:
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return int(listener.getsockname()[1])


def service_log(log_path: Path) -> str:
    return log_path.read_text(encoding="utf-8", errors="replace")[-4000:] or "no output"


def wait_for_server(
    server: subprocess.Popen[bytes],
    base_url: str,
    log_path: Path,
    server_errors: list[str],
) -> None:
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline:
        if server.poll() is not None:
            raise RuntimeError(f"Uvicorn exited during startup:\n{service_log(log_path)}")
        try:
            with urlopen(f"{base_url}/api/status", timeout=2) as response:
                if response.status == 200:
                    return
        except HTTPError as error:
            if error.code >= 500:
                server_errors.append(f"HTTP {error.code}: {error.url}")
            time.sleep(0.1)
        except (OSError, URLError, TimeoutError):
            time.sleep(0.1)
    raise RuntimeError(f"Timed out waiting for Uvicorn:\n{service_log(log_path)}")


def require_success(response: APIResponse, action: str) -> APIResponse:
    if not response.ok:
        raise RuntimeError(
            f"{action} failed with HTTP {response.status}: {response.text()[:500]}"
        )
    return response


def iso_datetime(value: str, field: str) -> datetime:
    try:
        parsed = datetime.fromisoformat(value)
    except (TypeError, ValueError) as error:
        raise RuntimeError(f"Conversation field {field} is not a valid datetime: {value!r}") from error
    if parsed.tzinfo is None:
        raise RuntimeError(f"Conversation field {field} has no timezone: {value!r}")
    return parsed


def expect(condition: bool, message: str) -> None:
    if not condition:
        raise RuntimeError(message)


def track_browser_errors(
    page: Page,
    console_errors: list[str],
    page_errors: list[str],
    http_errors: list[str],
) -> None:
    page.on(
        "console",
        lambda message: console_errors.append(message.text) if message.type == "error" else None,
    )
    page.on("pageerror", lambda error: page_errors.append(str(error)))
    page.on(
        "response",
        lambda response: http_errors.append(f"HTTP {response.status}: {response.url}")
        if response.status >= 400
        else None,
    )


def verify_conversation(page: Page, base_url: str, requests: BrowserRequests) -> None:
    created_collection = require_success(
        requests.post("/api/collections", data={"name": COLLECTION}),
        "create knowledge base",
    ).json()
    expect(created_collection.get("name") == COLLECTION, "API did not create the requested knowledge base")

    for filename, _ in SAMPLES:
        sample_path = ROOT / "samples" / filename
        expect(sample_path.is_file(), f"Repository sample is missing: {sample_path}")
        uploaded = require_success(
            requests.post(
                "/api/upload",
                params={"filename": filename, "collection": COLLECTION, "ocr": "false"},
                data=sample_path.read_bytes(),
                headers={"Content-Type": "text/markdown; charset=utf-8"},
            ),
            f"upload sample {filename}",
        ).json()
        expect(
            uploaded.get("imported") == 1 and not uploaded.get("errors"),
            f"Markdown sample was not indexed: {filename}: {uploaded}",
        )

    documents = require_success(
        requests.get("/api/documents", params={"collection": COLLECTION}),
        "list imported documents",
    ).json().get("documents", [])
    expect(
        {item.get("title") for item in documents} == {name for name, _ in SAMPLES},
        "Uploaded sample Markdown documents are missing from the knowledge base",
    )

    other_session = require_success(
        requests.post(
            "/api/conversations",
            data={"collection": "default", "title": OTHER_SESSION_TITLE},
        ),
        "create conversation in another knowledge base",
    ).json()
    other_session_id = int(other_session["id"])

    created_session = require_success(
        requests.post(
            "/api/conversations",
            data={"collection": COLLECTION, "title": SESSION_TITLE},
        ),
        "create conversation",
    ).json()
    session = created_session.get("session", created_session)
    session_id = int(session["id"])
    expect(session.get("collection") == COLLECTION, "Conversation uses the wrong knowledge base")
    expect(session.get("turns") == [], "New conversation is not empty")

    for turn_number, (filename, question) in enumerate(SAMPLES, start=1):
        answer_response = require_success(
            requests.post(
                f"/api/conversations/{session_id}/ask",
                data={"question": question},
            ),
            f"ask conversation turn {turn_number}",
        ).json()
        answer = answer_response.get("answer")
        sources = answer_response.get("sources")
        if answer is None or sources is None:
            turn = answer_response.get("turn", {})
            answer = turn.get("answer", answer)
            sources = turn.get("sources", sources)
        expect(isinstance(answer, str) and bool(answer.strip()), f"Turn {turn_number} has no answer")
        expect(
            isinstance(sources, list) and bool(sources),
            f"Turn {turn_number} did not save retrieval citations",
        )
        expect(
            all(isinstance(source, dict) and source.get("url") for source in sources),
            f"Turn {turn_number} contains an invalid citation",
        )
        expect(
            any(source.get("title") == filename for source in sources),
            f"Turn {turn_number} did not cite its matching sample document",
        )

    detail = require_success(
        requests.get(f"/api/conversations/{session_id}"),
        "restore conversation details",
    ).json()
    detail = detail.get("session", detail)
    original_turns = detail.get("turns", [])
    expect(len(original_turns) == len(SAMPLES), "Conversation detail did not restore both turns")
    expect(
        [turn.get("question") for turn in original_turns] == [question for _, question in SAMPLES],
        "Conversation detail restored turns in the wrong order",
    )
    expect(
        all(turn.get("answer", "").strip() and turn.get("sources") for turn in original_turns),
        "Conversation detail did not restore saved answers and citations",
    )
    original_sources = [turn["sources"] for turn in original_turns]
    created_at = iso_datetime(detail.get("created_at"), "created_at")
    updated_at = iso_datetime(detail.get("updated_at"), "updated_at")
    expect(updated_at >= created_at, "Conversation update time predates its creation")

    filtered_list = require_success(
        requests.get("/api/conversations", params={"collection": COLLECTION}),
        "filter conversations by knowledge base",
    ).json()
    filtered_sessions = filtered_list.get("sessions", filtered_list.get("conversations", []))
    listed_session = next((item for item in filtered_sessions if item.get("id") == session_id), None)
    expect(listed_session is not None, "Knowledge-base filter omitted the new conversation")
    expect(
        all(item.get("collection") == COLLECTION for item in filtered_sessions),
        "Knowledge-base filter returned a conversation from another collection",
    )
    expect(
        all(item.get("id") != other_session_id for item in filtered_sessions),
        "Knowledge-base filter included a conversation from the default collection",
    )
    expect(
        listed_session.get("recent_question") == SAMPLES[-1][1],
        "Conversation list does not show its latest question",
    )
    listed_updated_at = iso_datetime(listed_session.get("updated_at"), "updated_at")
    expect(listed_updated_at == updated_at, "Conversation list update time does not match restored conversation")
    unfiltered_list = require_success(requests.get("/api/conversations"), "list all conversations").json()
    all_sessions = unfiltered_list.get("sessions", unfiltered_list.get("conversations", []))
    all_session_ids = {item.get("id") for item in all_sessions}
    expect(
        {session_id, other_session_id}.issubset(all_session_ids),
        "Unfiltered conversation list omitted a session",
    )

    renamed = require_success(
        requests.patch(
            f"/api/conversations/{session_id}",
            data={"title": RENAMED_TITLE},
        ),
        "rename conversation",
    ).json()
    renamed = renamed.get("session", renamed)
    expect(renamed.get("title") == RENAMED_TITLE, "Conversation rename was not persisted")
    expect(renamed.get("turns") == original_turns, "Renaming the conversation changed its saved turns")

    page.reload(wait_until="domcontentloaded")
    page.locator("#ask-form").wait_for(state="visible")
    refreshed_list = require_success(
        requests.get("/api/conversations", params={"collection": COLLECTION}),
        "restore conversations after browser refresh",
    ).json()
    refreshed_sessions = refreshed_list.get("sessions", refreshed_list.get("conversations", []))
    expect(
        any(item.get("id") == session_id for item in refreshed_sessions),
        "Conversation did not persist after refreshing the application",
    )
    expect(
        all(item.get("id") != other_session_id for item in refreshed_sessions),
        "Knowledge-base filter included another collection after browser refresh",
    )
    reopened = require_success(
        requests.get(f"/api/conversations/{session_id}"),
        "reopen conversation after browser refresh",
    ).json()
    reopened = reopened.get("session", reopened)
    expect(reopened.get("title") == RENAMED_TITLE, "Refreshed conversation lost its renamed title")
    reopened_turns = reopened.get("turns", [])
    expect(len(reopened_turns) == len(original_turns), "Refreshed conversation lost one or more turns")
    expect(
        [turn.get("sources") for turn in reopened_turns] == original_sources,
        "Refreshed conversation did not restore its citation snapshots",
    )

    citation_count = 0
    for turn in reopened_turns:
        for source in turn.get("sources", []):
            source_url = str(source["url"])
            expect(
                urlsplit(source_url).path.startswith("/source/"),
                f"Citation does not point to a source page: {source_url}",
            )
            source_page = page.context.new_page()
            response = source_page.goto(urljoin(base_url, source_url), wait_until="domcontentloaded")
            expect(response is not None and response.status == 200, f"Could not open citation: {source_url}")
            expect(
                source_page.locator("body").inner_text().strip(),
                f"Citation page is empty: {source_url}",
            )
            source_page.close()
            citation_count += 1
    expect(citation_count >= len(SAMPLES), "Not all conversation turns retained citations")

    require_success(requests.delete(f"/api/conversations/{session_id}"), "delete conversation")
    after_delete = require_success(
        requests.get("/api/conversations", params={"collection": COLLECTION}),
        "confirm conversation deletion",
    ).json()
    remaining = after_delete.get("sessions", after_delete.get("conversations", []))
    expect(all(item.get("id") != session_id for item in remaining), "Deleted conversation remains in the list")
    require_success(
        requests.delete(f"/api/conversations/{other_session_id}"),
        "delete conversation in other knowledge base",
    )


def main() -> None:
    for filename, _ in SAMPLES:
        expect((ROOT / "samples" / filename).is_file(), f"Repository sample is missing: {filename}")

    console_errors: list[str] = []
    page_errors: list[str] = []
    http_errors: list[str] = []
    startup_errors: list[str] = []

    with tempfile.TemporaryDirectory(prefix="smoke-conversation-history-") as directory:
        runtime = Path(directory)
        port = available_port()
        base_url = f"http://127.0.0.1:{port}"
        log_path = runtime / "uvicorn.log"
        environment = os.environ.copy()
        environment["LOCAL_RAG_DB"] = str(runtime / "conversation.sqlite3")
        for name in MODEL_ENVIRONMENT:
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
                wait_for_server(server, base_url, log_path, startup_errors)
                with sync_playwright() as playwright:
                    browser = playwright.chromium.launch(headless=True)
                    try:
                        context = browser.new_context()
                        context.on(
                            "page",
                            lambda opened_page: track_browser_errors(
                                opened_page, console_errors, page_errors, http_errors
                            ),
                        )
                        page = context.new_page()
                        response = page.goto(base_url, wait_until="domcontentloaded")
                        expect(response is not None and response.status == 200, "Could not open the workbench")
                        page.locator("#ask-form").wait_for(state="visible")
                        verify_conversation(page, base_url, BrowserRequests(page, base_url, http_errors))
                    finally:
                        browser.close()
                expect(not console_errors, f"Browser console errors: {console_errors}")
                expect(not page_errors, f"Browser page errors: {page_errors}")
                expect(not startup_errors, f"HTTP 5xx responses during startup: {startup_errors}")
                expect(not http_errors, f"HTTP error responses: {http_errors}")
            except Exception:
                print(f"Uvicorn log:\n{service_log(log_path)}", file=sys.stderr)
                print(f"Browser console errors: {console_errors}", file=sys.stderr)
                print(f"Browser page errors: {page_errors}", file=sys.stderr)
                print(f"Browser HTTP errors: {http_errors}", file=sys.stderr)
                print(f"HTTP 5xx responses during startup: {startup_errors}", file=sys.stderr)
                raise
            finally:
                server.terminate()
                try:
                    server.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    server.kill()
                    server.wait(timeout=5)

    print(
        "Passed: real Uvicorn/browser upload, two conversation turns, citation persistence, "
        "collection filtering, rename, refresh/reopen, source navigation, and deletion."
    )
    print("Browser console errors: none; page errors: none; HTTP errors: none.")


if __name__ == "__main__":
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    main()
