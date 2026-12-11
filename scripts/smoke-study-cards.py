#!/usr/bin/env python3
"""Create, reopen, navigate, and export a source-linked study deck."""

from __future__ import annotations

import argparse
import csv
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.error import URLError
from urllib.parse import urlencode, urljoin
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from local_rag.answer import generation_config  # noqa: E402 — 直接运行脚本时先加入仓库路径
from local_rag.storage import Collection  # noqa: E402 — 同上

SAMPLE = ROOT / "examples" / "study_cards" / "water_cycle.md"
FIXTURE_MODEL = "study-card-smoke-fixture"


def cli_command() -> list[str]:
    executable = shutil.which("rag-workbench") or shutil.which("local-rag")
    return [executable] if executable else [sys.executable, "-m", "local_rag.cli"]


def run_cli(args: list[str], environment: dict[str, str], input_text: str | None = None) -> str:
    result = subprocess.run(
        [*cli_command(), *args],
        check=False,
        capture_output=True,
        text=True,
        input=input_text,
        env=environment,
        timeout=120,
    )
    if result.returncode:
        stderr = result.stderr.strip()
        for variable in ("LOCAL_RAG_API_KEY", "OPENAI_API_KEY"):
            secret = environment.get(variable)
            if secret:
                stderr = stderr.replace(secret, "[已隐藏]")
        raise RuntimeError(f"CLI 命令失败（{result.returncode}）：{stderr}")
    return result.stdout


def available_port() -> int:
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return int(listener.getsockname()[1])


@contextmanager
def fixture_model_server():
    class Handler(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            if self.path != "/v1/chat/completions":
                self.send_error(404)
                return
            request_body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            user_prompt = next(
                (message.get("content", "") for message in request_body.get("messages", [])
                 if message.get("role") == "user"),
                "",
            )
            if "powered by the Sun" not in user_prompt:
                self.send_error(400, "Expected the imported source evidence in the prompt")
                return
            content = json.dumps({"cards": [{
                "question": "What powers the repeating water cycle?",
                "answer": "The Sun powers the repeating cycle.",
                "sources": [1],
            }]})
            response = json.dumps({"choices": [{"message": {"content": content}}]}).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(response)))
            self.end_headers()
            self.wfile.write(response)

        def log_message(self, _format: str, *_args: object) -> None:
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}/v1"
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def request(
    base_url: str,
    path: str,
    payload: dict | None = None,
    *,
    method: str | None = None,
    timeout: int = 10,
) -> tuple[object, str]:
    headers = {"Accept": "application/json"}
    data = None
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"
    outgoing = Request(urljoin(base_url, path), data=data, headers=headers, method=method)
    with urlopen(outgoing, timeout=timeout) as response:
        body = response.read().decode("utf-8")
        content_type = response.headers.get("Content-Type", "")
    if "json" in content_type and body:
        return json.loads(body), content_type
    return body, content_type


def verify_browser(base_url: str, collection: str, source_title: str) -> dict[str, int | str]:
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        raise RuntimeError("端到端冒烟需要 Playwright，请使用 `uv run --group dev python scripts/smoke-study-cards.py`。")
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        page = browser.new_page()
        try:
            page.goto(base_url, wait_until="networkidle")
            collection_select = page.locator("#collection-select")
            if collection_select.is_disabled():
                raise AssertionError("Workspace did not load its collections")
            collection_select.select_option(collection)
            page.get_by_role("button", name="学习卡片").click()
            source_checkbox = page.locator("#study-card-source-list input[type=checkbox]")
            source_checkbox.first.wait_for()
            if source_checkbox.count() != 1 or not source_checkbox.first.is_checked():
                raise AssertionError("The intended source document was not selected in the workspace")
            if source_title not in page.locator("#study-card-source-list").inner_text():
                raise AssertionError("The selected source title is missing from the workspace")

            page.locator("#study-card-topic").fill("water cycle evaporation condensation")
            page.locator("#study-card-count").select_option("4")
            page.get_by_role("button", name="创建卡组").click()
            cards = page.locator("#study-card-list .study-card")
            cards.first.wait_for()
            card_count = cards.count()
            first_card = cards.first
            question = first_card.locator('input[aria-label*="的问题"]')
            edited_question = question.input_value() + " (reviewed)"
            with page.expect_response(
                lambda response: "/cards/" in response.url
                and response.request.method == "PUT"
                and response.status == 200
            ) as edit_response:
                question.fill(edited_question)
                question.evaluate("element => element.dispatchEvent(new Event('change', { bubbles: true }))")
            edited_deck = edit_response.value.json()
            if edited_deck["cards"][0]["question"] != edited_question:
                raise AssertionError("The browser card edit was not saved")

            first_card.get_by_role("button", name="显示答案").click()
            answer = first_card.locator("textarea").input_value()
            if not answer.strip():
                raise AssertionError("Opened deck displayed an empty answer")
            source = first_card.locator(".study-card-source-link").first
            if not source.count():
                raise AssertionError("Revealed answer has no supporting source link")
            source_url = urljoin(base_url, source.get_attribute("href"))
            source_page = browser.new_page()
            source_page.goto(source_url, wait_until="domcontentloaded")
            if not source_page.locator(".source-transcript pre").inner_text().strip():
                raise AssertionError("Source link opened without its supporting passage")

            page.locator("#study-card-filter").select_option("review")
            pending_count = page.locator("#study-card-list .study-card").count()
            if pending_count != card_count:
                raise AssertionError("Review filter did not show exactly the newly generated pending cards")
            page.locator("#study-card-start-practice").click()
            practice_card = page.locator("#study-card-practice-card")
            practice_card.get_by_role("button", name="显示答案").click()
            if not practice_card.locator(".study-card-practice-answer-text").inner_text().strip():
                raise AssertionError("Practice answer was not revealed")
            with page.expect_response(
                lambda response: "/cards/" in response.url
                and response.request.method == "PUT"
                and response.status == 200
            ) as known_response:
                practice_card.get_by_role("button", name="已掌握").click()
            mastered_deck = known_response.value.json()
            if mastered_deck["cards"][0]["status"] != "known":
                raise AssertionError("The browser did not persist the mastered status")
            page.locator("#study-card-edit-deck").click()
            remaining_count = page.locator("#study-card-list .study-card").count()
            if remaining_count != pending_count - 1:
                raise AssertionError("Review filter did not remove the mastered card")
            return {
                "cards": card_count,
                "pending_before_mastery": pending_count,
                "pending_after_mastery": remaining_count,
                "source_title": source_title,
                "edited_question": edited_question,
            }
        finally:
            browser.close()


def run_smoke(environment: dict[str, str], model_name: str, *, generation_fixture: bool) -> None:
    with tempfile.TemporaryDirectory(prefix="study-cards-smoke-", dir=ROOT) as temporary:
        temporary_path = Path(temporary)
        database = temporary_path / "study-cards.sqlite3"
        tsv_path = temporary_path / "water-cycle.tsv"
        markdown_path = temporary_path / "water-cycle.md"
        environment["LOCAL_RAG_DB"] = str(database)
        run_cli(["collection", "create", "study-smoke"], environment)
        run_cli(["collection", "add", "study-smoke", str(SAMPLE)], environment)
        indexed = Collection(database, "study-smoke").documents()
        if len(indexed) != 1 or indexed[0]["title"] != SAMPLE.name:
            raise AssertionError(f"Sample document was not ingested: {indexed}")

        port = available_port()
        base_url = f"http://127.0.0.1:{port}/"
        server = subprocess.Popen(
            [*cli_command(), "serve", "--no-browser", "--host", "127.0.0.1", "--port", str(port)],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            env=environment,
        )
        try:
            deadline = time.monotonic() + 60
            while time.monotonic() < deadline:
                if server.poll() is not None:
                    raise RuntimeError(f"Workspace exited with status {server.returncode}")
                try:
                    request(base_url, "/api/status?collection=study-smoke")
                    break
                except (OSError, URLError, TimeoutError):
                    time.sleep(0.2)
            else:
                raise RuntimeError("Workspace did not become ready")

            page, content_type = request(base_url, "/")
            if "text/html" not in content_type or "show-study-cards-view" not in page:
                raise AssertionError("Study-card navigation is missing from the workspace")
            browser_results = verify_browser(base_url, "study-smoke", SAMPLE.name)
            deck_list, _ = request(base_url, f"/api/study-cards?{urlencode({'collection': 'study-smoke'})}")
            if len(deck_list["decks"]) != 1:
                raise AssertionError("Browser generation did not save exactly one study deck")
            deck_id = deck_list["decks"][0]["id"]
            reopened, _ = request(base_url, f"/api/study-cards/{deck_id}?{urlencode({'collection': 'study-smoke'})}")
            card_count = len(reopened["cards"])
            if card_count != browser_results["cards"]:
                raise AssertionError("Saved deck did not reopen with the browser-generated cards")
            if reopened["cards"][0]["status"] != "known" or not reopened["cards"][0]["question"].endswith("(reviewed)"):
                raise AssertionError("Browser edit and mastery state did not persist after reopening")
            for card in reopened["cards"]:
                if not card["answer"].strip() or not card["sources"]:
                    raise AssertionError(f"Card has no answer or supporting passage: {card}")
                source, source_type = request(base_url, card["sources"][0]["url"], timeout=30)
                if "text/html" not in source_type or card["sources"][0]["title"] not in source:
                    raise AssertionError("Saved source link did not open its original passage")
            run_cli([
                "study", "export", deck_id, "--collection", "study-smoke",
                "--format", "tsv", "--out", str(tsv_path),
            ], environment)
            run_cli([
                "study", "export", deck_id, "--collection", "study-smoke",
                "--format", "markdown", "--out", str(markdown_path),
            ], environment)
            if not tsv_path.is_file() or not markdown_path.is_file():
                raise AssertionError("CLI did not write both deck exports")
            with tsv_path.open(encoding="utf-8", newline="") as exported:
                tsv_rows = list(csv.reader(exported, delimiter="\t"))
            if len(tsv_rows) != card_count or any(len(row) != 2 for row in tsv_rows):
                raise AssertionError(f"Anki TSV rows do not match the saved deck: {tsv_rows}")
            if not tsv_rows or not tsv_rows[0][0].endswith("(reviewed)"):
                raise AssertionError("CLI export did not include the saved card edit")
            if not all("/source/" in row[1] for row in tsv_rows):
                raise AssertionError("Anki records are missing their source references")
            markdown = markdown_path.read_text(encoding="utf-8")
            if "/source/" not in markdown:
                raise AssertionError("Markdown export is missing source citations")
        finally:
            server.terminate()
            try:
                server.wait(timeout=5)
            except subprocess.TimeoutExpired:
                server.kill()
                server.wait(timeout=5)
    print(json.dumps({
        "result": "passed",
        "model": model_name,
        "source_document": SAMPLE.name,
        "deck_id": deck_id,
        "cards": card_count,
        "browser": browser_results,
        "source_links_checked": card_count,
        "exports": ["UTF-8 Anki TSV", "Markdown"],
        "generation_fixture": generation_fixture,
    }, ensure_ascii=False, indent=2))


def main() -> None:
    parser = argparse.ArgumentParser(description="验证学习卡片生成、出处与复习流程")
    parser.add_argument(
        "--fixture-model",
        action="store_true",
        help="通过本地 OpenAI-compatible fixture 验收端到端流程，不调用外部模型",
    )
    args = parser.parse_args()
    environment = os.environ.copy()
    if args.fixture_model:
        with fixture_model_server() as base_url:
            environment["LOCAL_RAG_BASE_URL"] = base_url
            environment["LOCAL_RAG_MODEL"] = FIXTURE_MODEL
            environment["LOCAL_RAG_API_KEY"] = ""
            environment["OPENAI_API_KEY"] = ""
            run_smoke(environment, FIXTURE_MODEL, generation_fixture=True)
        return

    configured_model = generation_config()
    if configured_model is None:
        parser.error(
            "请先配置可用的 LOCAL_RAG_BASE_URL 和 LOCAL_RAG_MODEL（或 OPENAI_BASE_URL 和 OPENAI_MODEL）；"
            "CI 可使用 --fixture-model 验收来源链接流程。"
        )
    run_smoke(environment, configured_model.model, generation_fixture=False)


if __name__ == "__main__":
    main()
