#!/usr/bin/env python3
"""Exercise the installed CLI through the local browser API."""

from __future__ import annotations

import json
import os
import shutil
import socket
import subprocess
import tempfile
import time
from pathlib import Path
from urllib.error import URLError
from urllib.parse import urlencode, urljoin
from urllib.request import Request, urlopen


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


def main() -> None:
    executable = shutil.which("local-rag")
    if executable is None:
        raise SystemExit("local-rag is not installed in the active environment. Run this script with `uv run`.")

    port = available_port()
    base_url = f"http://127.0.0.1:{port}/"
    with tempfile.TemporaryDirectory(prefix="local-rag-smoke-") as temporary_directory:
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

        document = Path(temporary_directory) / "marker-notes.txt"
        document.write_text(
            "The restoration crew installed a bronze cap on the Alder Creek trail marker on May 6, 2024.\n",
            encoding="utf-8",
        )

        server = subprocess.Popen(
            [
                executable,
                "serve",
                "--demo",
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
                    raise RuntimeError(f"local-rag server exited with status {server.returncode}")
                try:
                    status, _ = request(base_url, "/api/status")
                    break
                except (OSError, URLError, TimeoutError):
                    time.sleep(0.2)
            else:
                raise RuntimeError("local-rag server did not become ready within 20 seconds")

            page, content_type = request(base_url, "/")
            if "text/html" not in content_type or not page:
                raise AssertionError("the browser UI did not return an HTML page")
            if "browser interface is not installed" in page.lower():
                raise AssertionError("the package did not serve the browser interface")

            imported, _ = request(base_url, "/api/import", {"path": str(document)})
            if imported["imported"] < 1 or imported["errors"]:
                raise AssertionError(f"document import failed: {imported}")

            query = urlencode({"q": "Alder Creek trail marker bronze cap"})
            search, _ = request(base_url, f"/api/search?{query}")
            if not any("bronze cap" in result["excerpt"].lower() for result in search["results"]):
                raise AssertionError("search did not return the imported passage")

            answer, _ = request(
                base_url,
                "/api/ask",
                {"question": "What material was installed on the Alder Creek trail marker?"},
            )
            if answer["mode"] != "extractive" or "bronze cap" not in answer["answer"].lower():
                raise AssertionError(f"unexpected offline answer: {answer}")
            if not answer["sources"]:
                raise AssertionError("the answer did not include a cited source")

            source = answer["sources"][0]
            source_url = source.get("url") or f"/source/{source['id']}"
            passage, content_type = request(base_url, source_url)
            if "text/html" not in content_type or "bronze cap" not in passage.lower():
                raise AssertionError("opening the cited passage did not show the imported evidence")

            print("Smoke workflow passed: imported, searched, answered, and opened the cited passage.")
        finally:
            server.terminate()
            try:
                server.wait(timeout=5)
            except subprocess.TimeoutExpired:
                server.kill()
                server.wait(timeout=5)


if __name__ == "__main__":
    main()
