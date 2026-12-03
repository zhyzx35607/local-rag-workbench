#!/usr/bin/env python3
"""Exercise FAQ CLI export and the live workspace API using the handbook sample."""

from __future__ import annotations

import json
import os
import re
import socket
import subprocess
import sys
import tempfile
import time
from html.parser import HTMLParser
from pathlib import Path
from urllib.error import URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
QUESTIONS = [
    "How many paid time-off days do employees receive each year?",
    "How should an employee report a workplace hazard?",
    "What is the reimbursement limit for international airfare?",
]


class Destinations(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.links: list[str] = []
        self.ids: set[str] = set()

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = dict(attrs)
        if tag == "a" and values.get("href", "").startswith("#"):
            self.links.append(values["href"][1:])
        if values.get("id"):
            self.ids.add(values["id"] or "")


def request(url: str, payload: dict[str, object] | None = None) -> tuple[object, str]:
    headers = {"Accept": "application/json"}
    data = None
    if payload is not None:
        headers["Content-Type"] = "application/json"
        data = json.dumps(payload).encode("utf-8")
    outgoing = Request(url, data=data, headers=headers)
    with urlopen(outgoing, timeout=5) as response:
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
    with tempfile.TemporaryDirectory(prefix=".local-rag-faq-", dir=ROOT) as temporary:
        workdir = Path(temporary)
        (workdir / "examples").symlink_to(ROOT / "examples", target_is_directory=True)
        environment = os.environ.copy()
        environment["LOCAL_RAG_DB"] = str(workdir / "collections.sqlite3")
        environment["PYTHONPATH"] = str(ROOT) + os.pathsep + environment.get("PYTHONPATH", "")
        for key in (
            "LOCAL_RAG_BASE_URL", "LOCAL_RAG_MODEL", "LOCAL_RAG_API_KEY",
            "OPENAI_BASE_URL", "OPENAI_API_BASE", "OPENAI_MODEL", "OPENAI_API_KEY",
        ):
            environment.pop(key, None)

        cli = [sys.executable, "-m", "local_rag.cli"]
        subprocess.run(
            [*cli, "collection", "create", "faq-demo"],
            cwd=workdir,
            env=environment,
            check=True,
            capture_output=True,
            text=True,
        )
        subprocess.run(
            [*cli, "collection", "add", "faq-demo", str(ROOT / "examples/faq/handbook.md")],
            cwd=workdir,
            env=environment,
            check=True,
            capture_output=True,
            text=True,
        )

        # Keep the documented CLI invocation and relative paths intact.
        subprocess.run(
            [
                *cli, "faq", "build",
                "--collection", "faq-demo", "--questions", "examples/faq/questions.txt",
                "--out", "build/faq.html",
            ],
            cwd=workdir,
            env=environment,
            check=True,
            capture_output=True,
            text=True,
        )
        exported = workdir / "build/faq.html"
        html_text = exported.read_text(encoding="utf-8")
        parsed = Destinations()
        parsed.feed(html_text)
        if not parsed.links or any(destination not in parsed.ids for destination in parsed.links):
            raise AssertionError("an exported citation did not resolve to an included passage")
        if "handbook.md" not in html_text or "Heading: Northstar Field Guide" not in html_text:
            raise AssertionError("the export lost its source document name or passage location")
        if "No answer found in the selected documents." not in html_text:
            raise AssertionError("the unsupported question was not exported as unanswered")

        port = available_port()
        base_url = f"http://127.0.0.1:{port}"
        server = subprocess.Popen(
            [*cli, "serve", "--no-browser", "--host", "127.0.0.1", "--port", str(port)],
            cwd=workdir,
            env=environment,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        try:
            deadline = time.monotonic() + 20
            while time.monotonic() < deadline:
                if server.poll() is not None:
                    raise RuntimeError(f"web workspace exited with status {server.returncode}")
                try:
                    page, content_type = request(base_url + "/")
                    break
                except (OSError, URLError, TimeoutError):
                    time.sleep(0.2)
            else:
                raise RuntimeError("web workspace did not become ready")
            if "text/html" not in content_type or "FAQ Builder" not in page:
                raise AssertionError("the real workspace did not expose FAQ Builder")

            collections, _ = request(base_url + "/api/collections")
            if "faq-demo" not in {item["name"] for item in collections["collections"]}:
                raise AssertionError("FAQ demo collection was not visible in the workspace")
            documents, _ = request(base_url + "/api/documents?" + urlencode({"collection": "faq-demo"}))
            document_ids = [item["id"] for item in documents["documents"]]
            built, _ = request(
                base_url + "/api/faq/build",
                {"collection": "faq-demo", "questions": QUESTIONS, "documents": document_ids},
            )
            items = built["items"]
            if len(items) != len(QUESTIONS) or items[-1]["unanswered"] is not True:
                raise AssertionError(f"workspace did not preserve the unanswered question: {items[-1]}")
            if not items[0]["sources"] or items[0]["sources"][0]["title"] != "handbook.md":
                raise AssertionError("workspace FAQ omitted the handbook citation")

            # An edited question is retained in the browser's collection-scoped draft store.
            frontend = (ROOT / "local_rag/static/faq.js").read_text(encoding="utf-8")
            if any(
                snippet not in frontend
                for snippet in (
                    "local-rag-faq:${collection}",
                    "localStorage.setItem(faqKey(), JSON.stringify(faqState))",
                    "JSON.parse(localStorage.getItem(faqKey()) || '{}')",
                )
            ):
                raise AssertionError("FAQ edits are not restored from browser storage")
            items[0]["question"] = "Edited: How many paid days off are provided annually?"
            exported_edit, _ = request(
                base_url + "/api/faq/export",
                {"collection": "faq-demo", "items": items, "format": "html"},
            )
            if items[0]["question"] not in exported_edit["content"]:
                raise AssertionError("an edited question was lost in the FAQ export")
            exported_markdown, _ = request(
                base_url + "/api/faq/export",
                {"collection": "faq-demo", "items": items, "format": "markdown"},
            )
            markdown_ids = set(re.findall(r'<a id="([^"]+)"', exported_markdown["content"]))
            markdown_links = set(re.findall(r"\]\(#([^)]+)\)", exported_markdown["content"]))
            if not markdown_links or not markdown_links.issubset(markdown_ids):
                raise AssertionError("a Markdown citation did not resolve to an included passage")
            if items[0]["question"] not in exported_markdown["content"]:
                raise AssertionError("Markdown export lost the edited question")
        finally:
            server.terminate()
            try:
                server.wait(timeout=5)
            except subprocess.TimeoutExpired:
                server.kill()
                server.wait(timeout=5)

        # Read and validate the standalone artifact after the app has stopped.
        offline_copy = exported.read_text(encoding="utf-8")
        if "http://127.0.0.1" in offline_copy or "https://" in offline_copy:
            raise AssertionError("standalone FAQ unexpectedly depends on a running service")
        print("FAQ CLI, live workspace, edited-question export, and offline citations passed.")


if __name__ == "__main__":
    main()
