#!/usr/bin/env python3
"""Import two sample policies, compare them, and open their source citations."""

from __future__ import annotations

import argparse
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import webbrowser
from pathlib import Path
from urllib.error import URLError
from urllib.parse import urljoin
from urllib.request import Request, urlopen


ROOT = Path(__file__).resolve().parents[1]
QUESTION = "What cancellation fee applies before departure?"


def request(base_url: str, path: str, payload: dict | None = None) -> tuple[object, str]:
    headers = {"Accept": "application/json"}
    data = None
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"
    request = Request(urljoin(base_url, path), data=data, headers=headers)
    with urlopen(request, timeout=5) as response:
        body = response.read().decode("utf-8")
        content_type = response.headers.get("Content-Type", "")
    if "json" in content_type:
        return json.loads(body), content_type
    return body, content_type


def available_port() -> int:
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return listener.getsockname()[1]


def command_prefix() -> list[str]:
    executable = shutil.which("local-rag")
    return [executable] if executable else [sys.executable, "-m", "local_rag.cli"]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--download",
        type=Path,
        help="Markdown export destination (default: a temporary file)",
    )
    parser.add_argument("--open", action="store_true", help="Open both source citations in browser tabs")
    args = parser.parse_args()
    if args.download:
        output_path = args.download.expanduser().resolve()
    else:
        output_descriptor, output_name = tempfile.mkstemp(
            prefix="local-rag-cancellation-comparison-", suffix=".md"
        )
        os.close(output_descriptor)
        output_path = Path(output_name)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    port = available_port()
    base_url = f"http://127.0.0.1:{port}/"
    cli = command_prefix()
    with tempfile.TemporaryDirectory(prefix=".compare-walkthrough-", dir=ROOT) as temporary_directory:
        environment = os.environ.copy()
        environment["LOCAL_RAG_DB"] = str(Path(temporary_directory) / "collection.sqlite3")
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

        server = subprocess.Popen(
            cli + ["serve", "--no-browser", "--host", "127.0.0.1", "--port", str(port)],
            cwd=ROOT,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            env=environment,
        )
        try:
            deadline = time.monotonic() + 20
            while time.monotonic() < deadline:
                if server.poll() is not None:
                    raise RuntimeError(f"local-rag server exited with status {server.returncode}")
                try:
                    request(base_url, "/api/status")
                    break
                except (OSError, URLError, TimeoutError):
                    time.sleep(0.2)
            else:
                raise RuntimeError("local-rag server did not become ready within 20 seconds")

            for filename in ("cancellation-policy-2024.md", "cancellation-policy-2025.md"):
                imported, _ = request(base_url, "/api/import", {"path": str(ROOT / "samples" / filename)})
                if imported["imported"] != 1 or imported["errors"]:
                    raise RuntimeError(f"Could not import {filename}: {imported}")

            listed, _ = request(base_url, "/api/documents")
            documents = {item["title"]: item for item in listed["documents"]}
            first = documents["cancellation-policy-2024.md"]
            second = documents["cancellation-policy-2025.md"]
            comparison, _ = request(
                base_url,
                "/api/compare",
                {
                    "document_a_id": first["id"],
                    "document_b_id": second["id"],
                    "question": QUESTION,
                },
            )
            if comparison["mode"] != "evidence" or not str(comparison.get("notice", "")).startswith(
                "No model is configured"
            ):
                raise RuntimeError("The walkthrough did not use no-key evidence comparison mode")
            sides = comparison["sides"]
            if not sides["a"]["sources"] or not sides["b"]["sources"]:
                raise RuntimeError("The question did not retrieve evidence from both policy files")

            citation_urls = []
            for side in ("a", "b"):
                source = sides[side]["sources"][0]
                citation_url = urljoin(base_url, source["url"])
                passage, content_type = request(base_url, source["url"])
                if "text/html" not in content_type or source["title"] not in passage:
                    raise RuntimeError(f"Citation did not open the expected source: {citation_url}")
                citation_urls.append(citation_url)

            subprocess.run(
                cli
                + [
                    "compare",
                    str(first["id"]),
                    str(second["id"]),
                    QUESTION,
                    "--markdown",
                    str(output_path),
                ],
                cwd=ROOT,
                env=environment,
                check=True,
            )
            markdown = output_path.read_text(encoding="utf-8")
            if (
                "25%" not in markdown
                or "50%" not in markdown
                or "No model is configured" not in markdown
            ):
                raise RuntimeError("The Markdown export did not include the changed cancellation terms")

            print("Compared the 2024 and 2025 cancellation terms.")
            print(f"Downloaded Markdown comparison to {output_path}")
            for citation_url in citation_urls:
                print(f"Source citation: {citation_url}")
                if args.open:
                    webbrowser.open(citation_url, new=2)
            if args.open and sys.stdin.isatty():
                input("Both citations are open in your browser. Press Enter to stop the local server. ")
        finally:
            server.terminate()
            try:
                server.wait(timeout=5)
            except subprocess.TimeoutExpired:
                server.kill()
                server.wait(timeout=5)


if __name__ == "__main__":
    main()
