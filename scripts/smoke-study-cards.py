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
        raise RuntimeError(f"CLI command failed ({result.returncode}): {result.stderr.strip()}")
    return result.stdout


def available_port() -> int:
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return int(listener.getsockname()[1])


def request(
    base_url: str,
    path: str,
    payload: dict | None = None,
    *,
    method: str | None = None,
) -> tuple[object, str]:
    headers = {"Accept": "application/json"}
    data = None
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"
    outgoing = Request(urljoin(base_url, path), data=data, headers=headers, method=method)
    with urlopen(outgoing, timeout=10) as response:
        body = response.read().decode("utf-8")
        content_type = response.headers.get("Content-Type", "")
    if "json" in content_type and body:
        return json.loads(body), content_type
    return body, content_type


class StudyModelHandler(BaseHTTPRequestHandler):
    """Small OpenAI-compatible endpoint used only when no model is configured."""

    def do_POST(self) -> None:
        size = int(self.headers.get("Content-Length", "0"))
        request_body = json.loads(self.rfile.read(size).decode("utf-8"))
        prompt = request_body["messages"][-1]["content"]
        if "evaporates" not in prompt or "condenses" not in prompt:
            self.send_error(400, "Expected the bundled water-cycle passage")
            return
        content = json.dumps({"cards": [
            {
                "question": "What causes liquid water to evaporate?",
                "answer": "Sunlight warms liquid water, causing some of it to evaporate into water vapor.",
                "sources": [1],
            },
            {
                "question": "How do clouds form?",
                "answer": "Rising water vapor cools and condenses into tiny droplets that form clouds.",
                "sources": [1],
            },
            {
                "question": "What powers the repeating water cycle?",
                "answer": "The Sun powers the repeating cycle of evaporation, condensation, precipitation, and returning water.",
                "sources": [1],
            },
        ]})
        body = json.dumps({"choices": [{"message": {"content": content}}]}).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, _format: str, *_args: object) -> None:
        return


def fixture_model(environment: dict[str, str]) -> ThreadingHTTPServer:
    server = ThreadingHTTPServer(("127.0.0.1", 0), StudyModelHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    environment["LOCAL_RAG_BASE_URL"] = f"http://127.0.0.1:{server.server_port}/v1"
    environment["LOCAL_RAG_MODEL"] = "study-cards-smoke"
    environment.pop("LOCAL_RAG_API_KEY", None)
    return server


def verify_browser(base_url: str, deck: dict) -> bool:
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return False
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        page = browser.new_page()
        page.goto(base_url, wait_until="networkidle")
        collection_select = page.locator("#collection-select")
        if collection_select.is_disabled():
            raise AssertionError("Workspace did not load its collections")
        collection_select.select_option(deck["collection"])
        page.get_by_role("button", name="学习卡片").click()
        page.locator(".study-deck-open").filter(has_text=deck["topic"]).click()
        first_card = page.locator(".study-card").first
        if not first_card.count():
            raise AssertionError("Saved deck did not open in the study-card screen")
        answer = first_card.locator("textarea").input_value()
        if not answer.strip():
            raise AssertionError("Opened deck displayed an empty answer")
        first_card.get_by_role("button", name="显示答案").click()
        source = first_card.locator(".study-card-source-link").first
        if not source.count():
            raise AssertionError("Revealed answer has no supporting source link")
        source_url = urljoin(base_url, source.get_attribute("href"))
        source_page = browser.new_page()
        source_page.goto(source_url, wait_until="domcontentloaded")
        if not source_page.locator(".source-transcript pre").inner_text().strip():
            raise AssertionError("Source link opened without its supporting passage")
        browser.close()
    return True


def main() -> None:
    parser = argparse.ArgumentParser(description="Exercise source-linked study-card creation and export")
    parser.add_argument(
        "--require-configured-model",
        action="store_true",
        help="fail when a configured model endpoint is unavailable instead of using the local fixture",
    )
    arguments = parser.parse_args()
    configured_model = generation_config()
    if configured_model is None and arguments.require_configured_model:
        parser.error(
            "Configure a supported OpenAI-compatible model endpoint before requiring model-backed generation"
        )
    fixture = None
    environment = os.environ.copy()
    database_directory = ROOT / ".tmp"
    database_directory.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="study-cards-smoke-", dir=database_directory) as temporary:
        temporary_path = Path(temporary)
        database = temporary_path / "study-cards.sqlite3"
        tsv_path = temporary_path / "water-cycle.tsv"
        markdown_path = temporary_path / "water-cycle.md"
        environment["LOCAL_RAG_DB"] = str(database)
        if configured_model is None:
            fixture = fixture_model(environment)
            model_label = "local OpenAI-compatible smoke endpoint"
        else:
            model_label = "configured model endpoint"

        try:
            run_cli(["collection", "create", "study-smoke"], environment)
            run_cli(["collection", "add", "study-smoke", str(SAMPLE)], environment)
            indexed = Collection(database, "study-smoke").documents()
            if len(indexed) != 1 or indexed[0]["title"] != SAMPLE.name:
                raise AssertionError(f"Sample document was not ingested: {indexed}")

            create_command = [
                "study", "create", "--collection", "study-smoke", "--source", SAMPLE.name,
                "--topic", "water cycle evaporation condensation", "--count", "4",
            ]
            try:
                created = json.loads(run_cli(create_command, environment))
            except RuntimeError:
                if fixture is not None or arguments.require_configured_model:
                    raise
                fixture = fixture_model(environment)
                model_label = "local OpenAI-compatible smoke endpoint (configured endpoint unavailable)"
                print("Configured model endpoint was unavailable; retrying with the local compatibility endpoint.")
                created = json.loads(run_cli(create_command, environment))
            deck_id = created["id"]
            card_count = len(created["cards"])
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
            if not all("The Water Cycle" in row[1] for row in tsv_rows):
                raise AssertionError("Anki records are missing their source references")
            markdown = markdown_path.read_text(encoding="utf-8")
            if "The Water Cycle" not in markdown or "/source/" not in markdown:
                raise AssertionError("Markdown export is missing source citations")

            port = available_port()
            base_url = f"http://127.0.0.1:{port}/"
            server = subprocess.Popen(
                [*cli_command(), "serve", "--no-browser", "--host", "127.0.0.1", "--port", str(port)],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                env=environment,
            )
            try:
                deadline = time.monotonic() + 20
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
                reopened, _ = request(base_url, f"/api/study-cards/{deck_id}?{urlencode({'collection': 'study-smoke'})}")
                if len(reopened["cards"]) != card_count:
                    raise AssertionError("Deck did not reopen with the saved card records")
                first_card = reopened["cards"][0]
                reopened, _ = request(
                    base_url,
                    f"/api/study-cards/{deck_id}/cards/{first_card['id']}?{urlencode({'collection': 'study-smoke'})}",
                    {
                        "question": first_card["question"] + " (reviewed)",
                        "answer": first_card["answer"],
                        "status": "kept",
                    },
                    method="PUT",
                )
                if not reopened["cards"][0]["question"].endswith("(reviewed)"):
                    raise AssertionError("Edited question was not saved")
                practice_input = "".join("\nk\n" for _ in reopened["cards"])
                run_cli(
                    ["study", "practice", deck_id, "--collection", "study-smoke"],
                    environment,
                    input_text=practice_input,
                )
                practiced, _ = request(
                    base_url,
                    f"/api/study-cards/{deck_id}?{urlencode({'collection': 'study-smoke'})}",
                )
                if any(card["status"] != "known" for card in practiced["cards"]):
                    raise AssertionError("Terminal practice did not persist known-card marks")
                run_cli([
                    "study", "export", deck_id, "--collection", "study-smoke",
                    "--format", "tsv", "--out", str(tsv_path),
                ], environment)
                with tsv_path.open(encoding="utf-8", newline="") as exported:
                    tsv_rows = list(csv.reader(exported, delimiter="\t"))
                if not tsv_rows or not tsv_rows[0][0].endswith("(reviewed)"):
                    raise AssertionError("CLI export did not include the saved card edit")
                for card in reopened["cards"]:
                    if not card["answer"].strip() or not card["sources"]:
                        raise AssertionError(f"Card has no answer or supporting passage: {card}")
                    source, source_type = request(base_url, card["sources"][0]["url"])
                    if "text/html" not in source_type or card["sources"][0]["title"] not in source:
                        raise AssertionError("Saved source link did not open its original passage")
                browser_checked = verify_browser(base_url, reopened)
                if not browser_checked:
                    print("Playwright is unavailable; verified the running UI/API and source viewer over HTTP.")
            finally:
                server.terminate()
                try:
                    server.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    server.kill()
                    server.wait(timeout=5)
        finally:
            if fixture is not None:
                fixture.shutdown()
                fixture.server_close()

    print(f"Study-card smoke passed using the {model_label}: created deck, reopened it, opened each supporting source, and checked UTF-8 Anki TSV and Markdown exports.")


if __name__ == "__main__":
    main()
