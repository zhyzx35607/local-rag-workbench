#!/usr/bin/env python3
"""Exercise collection CLI, filtered answers, and the browser API end to end."""

from __future__ import annotations

import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import URLError
from urllib.parse import urlencode, urljoin
from urllib.request import Request, urlopen


def cli_command() -> list[str]:
    executable = shutil.which("rag-workbench") or shutil.which("local-rag")
    if executable:
        return [executable]
    return [sys.executable, "-m", "local_rag.cli"]


def run_cli(command: list[str], environment: dict[str, str], cwd: Path | None = None) -> str:
    result = subprocess.run(
        [*cli_command(), *command],
        check=True,
        capture_output=True,
        text=True,
        env=environment,
        cwd=cwd,
    )
    return result.stdout


def request(
    base_url: str,
    path: str,
    payload: dict | None = None,
    method: str | None = None,
) -> tuple[object, str]:
    headers = {"Accept": "application/json"}
    data = None
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"
    request_method = method or ("POST" if payload is not None else "GET")
    outgoing = Request(urljoin(base_url, path), data=data, headers=headers, method=request_method)
    with urlopen(outgoing, timeout=5) as response:
        body = response.read().decode("utf-8")
        content_type = response.headers.get("Content-Type", "")
    if "json" in content_type and body:
        return json.loads(body), content_type
    return body, content_type


def available_port() -> int:
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return listener.getsockname()[1]


def ask_cli(environment: dict[str, str], *filters: str, cwd: Path | None = None) -> dict:
    output = run_cli(
        [
            "ask",
            "demo",
            "What are the refund rules?",
            "--format",
            "json",
            *filters,
        ],
        environment,
        cwd=cwd,
    )
    return json.loads(output)


def main() -> None:
    port = available_port()
    base_url = f"http://127.0.0.1:{port}/"
    with tempfile.TemporaryDirectory(prefix="local-rag-collections-") as temporary_directory:
        temporary_path = Path(temporary_directory)
        documents = temporary_path / "documents"
        documents.mkdir()
        refund_file = documents / "refund-policy.md"
        refund_file.write_text(
            "# Refund policy\n\nUnused items receive a full refund within 30 days.\n",
            encoding="utf-8",
        )
        (documents / "shipping.txt").write_text(
            "The standard parcel service takes four business days.\n",
            encoding="utf-8",
        )
        known_date = datetime(2025, 6, 15, 12, tzinfo=timezone.utc).timestamp()
        os.utime(refund_file, (known_date, known_date))

        environment = os.environ.copy()
        environment["LOCAL_RAG_DB"] = str(temporary_path / "collections.sqlite3")
        for key in (
            "LOCAL_RAG_BASE_URL",
            "LOCAL_RAG_MODEL",
            "LOCAL_RAG_API_KEY",
            "OPENAI_BASE_URL",
            "OPENAI_API_BASE",
            "OPENAI_MODEL",
            "OPENAI_API_KEY",
        ):
            environment.pop(key, None)

        run_cli(["collection", "create", "demo"], environment)
        run_cli(["collection", "add", "demo", str(documents)], environment)
        listed = json.loads(run_cli(["collection", "list"], environment))
        if not any(item["name"] == "demo" for item in listed):
            raise AssertionError(f"collection list omitted the new collection: {listed}")
        filtered = ask_cli(
            environment,
            "--file",
            "refund-policy.md",
            "--type",
            "md",
            "--after",
            "2025-01-01",
            "--before",
            "2025-12-31",
        )
        if not filtered["sources"] or any(
            source["title"] != "refund-policy.md" for source in filtered["sources"]
        ):
            raise AssertionError(f"CLI source filters returned unexpected citations: {filtered}")
        relative_filtered = ask_cli(
            environment,
            "--file",
            "./documents/refund-policy.md",
            "--type",
            "md",
            cwd=temporary_path,
        )
        if not relative_filtered["sources"] or any(
            source["title"] != "refund-policy.md" for source in relative_filtered["sources"]
        ):
            raise AssertionError(f"relative file filter returned unexpected citations: {relative_filtered}")

        refund_file.write_text(
            "# Refund policy\n\nUnused items receive a full refund within 30 days. "
            "Approved refunds are paid by bank transfer within five business days.\n",
            encoding="utf-8",
        )
        os.utime(refund_file, (known_date, known_date))
        reindexed = json.loads(run_cli(["collection", "add", "demo", str(documents)], environment))
        if reindexed["imported"] != 1 or reindexed["unchanged"] != 1:
            raise AssertionError(f"incremental import did not reindex only the changed file: {reindexed}")
        updated = ask_cli(environment, "--file", "refund-policy.md", "--type", "md")
        if not any("bank transfer" in source["excerpt"].lower() for source in updated["sources"]):
            raise AssertionError(f"changed document was not reindexed: {updated}")

        server = subprocess.Popen(
            [
                *cli_command(),
                "serve",
                "--no-browser",
                "--host",
                "127.0.0.1",
                "--port",
                str(port),
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            env=environment,
        )
        try:
            deadline = time.monotonic() + 20
            while time.monotonic() < deadline:
                if server.poll() is not None:
                    raise RuntimeError(f"web server exited with status {server.returncode}")
                try:
                    status, _ = request(base_url, "/api/status?collection=demo")
                    break
                except (OSError, URLError, TimeoutError):
                    time.sleep(0.2)
            else:
                raise RuntimeError("web server did not become ready within 20 seconds")

            page, content_type = request(base_url, "/")
            if "text/html" not in content_type or "browser interface is not installed" in page.lower():
                raise AssertionError("the browser workspace did not load")
            collections, _ = request(base_url, "/api/collections")
            names = {item["name"] for item in collections["collections"]}
            if "demo" not in names:
                raise AssertionError(f"collection was not visible in the browser API: {collections}")

            request(base_url, "/api/collections", {"name": "browser-temp"})
            request(base_url, "/api/collections/browser-temp", {"new_name": "browser-renamed"}, "PATCH")
            renamed, _ = request(base_url, "/api/collections")
            renamed_names = {item["name"] for item in renamed["collections"]}
            if "browser-renamed" not in renamed_names:
                raise AssertionError(f"browser collection rename failed: {renamed}")
            request(base_url, "/api/collections/browser-renamed", method="DELETE")

            extra_file = documents / "browser-import.txt"
            extra_file.write_text("The browser import path indexes plain text files too.\n", encoding="utf-8")
            imported, _ = request(
                base_url,
                "/api/import",
                {"path": str(extra_file), "collection": "demo"},
            )
            if imported.get("errors"):
                raise AssertionError(f"browser import reported errors: {imported}")
            status, _ = request(base_url, "/api/status?collection=demo")
            if status["progress"]["active"]:
                raise AssertionError(f"browser import progress did not finish: {status}")

            documents_result, _ = request(base_url, "/api/documents?collection=demo")
            if len(documents_result["documents"]) != 3:
                raise AssertionError(f"unexpected indexed documents: {documents_result}")

            api_answer, _ = request(
                base_url,
                "/api/ask",
                {
                    "question": "What are the refund rules?",
                    "collection": "demo",
                    "file": "refund-policy.md",
                    "file_type": "md",
                    "modified_after": "2025-01-01",
                    "modified_before": "2025-12-31",
                },
            )
            if not api_answer["sources"] or any(
                source["title"] != "refund-policy.md" for source in api_answer["sources"]
            ):
                raise AssertionError(f"browser Q&A returned unexpected citations: {api_answer}")
            source_url = api_answer["sources"][0]["url"]
            passage, content_type = request(base_url, source_url)
            if "text/html" not in content_type or "bank transfer" not in passage.lower():
                raise AssertionError("the filtered citation did not open its updated evidence")

            request(
                base_url,
                f"/api/documents?{urlencode({'collection': 'demo', 'path': str(documents / 'shipping.txt')})}",
                method="DELETE",
            )
            remaining, _ = request(base_url, "/api/documents?collection=demo")
            if any(item["title"] == "shipping.txt" for item in remaining["documents"]):
                raise AssertionError("the browser remove action left the document indexed")
        finally:
            server.terminate()
            try:
                server.wait(timeout=5)
            except subprocess.TimeoutExpired:
                server.kill()
                server.wait(timeout=5)

        run_cli(["collection", "remove", "demo", str(refund_file)], environment)
        no_citations = ask_cli(environment)
        if no_citations["sources"]:
            raise AssertionError(f"CLI remove action left citations in the collection: {no_citations}")
        run_cli(["collection", "create", "temporary"], environment)
        run_cli(["collection", "rename", "temporary", "renamed"], environment)
        run_cli(["collection", "delete", "renamed"], environment)
        print("Collection smoke passed: import, filtered citations, changed-file reindex, browser evidence, and removal.")


if __name__ == "__main__":
    main()
