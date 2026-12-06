#!/usr/bin/env python3
"""Exercise the CLI answer export and follow its source citation."""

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
from urllib.parse import urljoin
from urllib.request import Request, urlopen


ROOT = Path(__file__).resolve().parents[1]


def available_port() -> int:
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return int(listener.getsockname()[1])


def run_cli(arguments: list[str], environment: dict[str, str]) -> str:
    result = subprocess.run(
        [sys.executable, "-m", "local_rag.cli", *arguments],
        cwd=ROOT,
        env=environment,
        check=False,
        capture_output=True,
        text=True,
        timeout=120,
    )
    if result.returncode:
        raise RuntimeError(f"CLI command failed ({result.returncode}): {result.stderr.strip()}")
    return result.stdout


def main() -> None:
    with tempfile.TemporaryDirectory(prefix=".answer-export-smoke-", dir=ROOT) as temporary:
        work = Path(temporary)
        database = work / "collection.sqlite3"
        source_file = work / "garden.md"
        session_file = work / "answer-session.json"
        note_file = work / "garden-note.md"
        source_file.write_text(
            "# Garden Watering\n\n"
            "Water tomato plants before sunrise to reduce evaporation.\n"
            "Give tomato plants deep watering once each week.\n",
            encoding="utf-8",
        )

        environment = os.environ.copy()
        environment["LOCAL_RAG_DB"] = str(database)
        for name in (
            "LOCAL_RAG_BASE_URL",
            "LOCAL_RAG_MODEL",
            "LOCAL_RAG_API_KEY",
            "OPENAI_BASE_URL",
            "OPENAI_API_BASE",
            "OPENAI_MODEL",
            "OPENAI_API_KEY",
        ):
            environment.pop(name, None)

        run_cli(["import", str(source_file)], environment)
        saved_json = run_cli(
            ["ask", "When should tomato plants be watered?", "--format", "json"],
            environment,
        )
        saved_session = json.loads(saved_json)
        session_file.write_text(json.dumps(saved_session, indent=2), encoding="utf-8")
        run_cli(["answer-export", str(session_file), "--out", str(note_file)], environment)

        markdown = note_file.read_text(encoding="utf-8")
        sources = saved_session.get("sources", [])
        if "before sunrise" not in markdown or not sources:
            raise AssertionError("The exported note omitted the answer or its citations")
        citation = sources[0]
        if citation["title"] not in markdown or citation["url"] not in markdown:
            raise AssertionError("The exported note omitted a source title or citation target")

        port = available_port()
        base_url = f"http://127.0.0.1:{port}/"
        server = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "local_rag.cli",
                "serve",
                "--no-browser",
                "--host",
                "127.0.0.1",
                "--port",
                str(port),
            ],
            cwd=ROOT,
            env=environment,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        try:
            deadline = time.monotonic() + 15
            while time.monotonic() < deadline:
                if server.poll() is not None:
                    raise RuntimeError(f"local-rag server exited with status {server.returncode}")
                try:
                    with urlopen(urljoin(base_url, "/api/status"), timeout=2):
                        break
                except (OSError, URLError, TimeoutError):
                    time.sleep(0.2)
            else:
                raise RuntimeError("local-rag server did not become ready")

            export_request = Request(
                urljoin(base_url, "/api/answer-export"),
                data=json.dumps(saved_session).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urlopen(export_request, timeout=5) as response:
                api_markdown = response.read().decode("utf-8")
                disposition = response.headers.get("Content-Disposition", "")
            if api_markdown != markdown or 'filename="answer-note.md"' not in disposition:
                raise AssertionError("The chat export endpoint returned a different or incomplete note")

            source_url = urljoin(base_url, citation["url"])
            with urlopen(source_url, timeout=5) as response:
                source_page = response.read().decode("utf-8")
                content_type = response.headers.get("Content-Type", "")
            if "text/html" not in content_type or citation["title"] not in source_page:
                raise AssertionError(f"The exported source reference did not open the expected passage: {source_url}")
        finally:
            server.terminate()
            try:
                server.wait(timeout=5)
            except subprocess.TimeoutExpired:
                server.kill()
                server.wait(timeout=5)

        print("Exported the saved answer to Markdown with its source excerpt.")
        print(f"Verified working source citation: {source_url}")


if __name__ == "__main__":
    main()
