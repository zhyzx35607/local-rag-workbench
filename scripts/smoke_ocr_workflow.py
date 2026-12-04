#!/usr/bin/env python3
"""Exercise scanned-PDF upload, local OCR, question answering, and page evidence."""

from __future__ import annotations

import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path
from urllib.error import URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen


def available_port() -> int:
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return listener.getsockname()[1]


def get(base_url: str, path: str) -> tuple[bytes, str]:
    with urlopen(base_url + path, timeout=10) as response:
        return response.read(), response.headers.get("Content-Type", "")


def post_json(base_url: str, path: str, payload: dict[str, object]) -> dict[str, object]:
    request = Request(
        base_url + path,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", "Accept": "application/json"},
        method="POST",
    )
    with urlopen(request, timeout=90) as response:
        return json.loads(response.read().decode("utf-8"))


def main() -> None:
    if shutil.which("tesseract") is None:
        raise SystemExit("Install Tesseract OCR before running this smoke workflow.")

    port = available_port()
    base_url = f"http://127.0.0.1:{port}"
    sample_pdf = Path(__file__).parents[1] / "examples/ocr_ingest/scanned-manual.pdf"
    with tempfile.TemporaryDirectory(prefix="local-rag-ocr-") as temporary_directory:
        environment = os.environ.copy()
        environment["LOCAL_RAG_DB"] = str(Path(temporary_directory) / "collections.sqlite3")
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
            [
                sys.executable,
                "-c",
                "import uvicorn; from local_rag.web import create_app; "
                f"uvicorn.run(create_app(), host='127.0.0.1', port={port}, log_level='error')",
            ],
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
                    get(base_url, "/api/status")
                    break
                except (OSError, URLError, TimeoutError):
                    time.sleep(0.2)
            else:
                raise RuntimeError("Workspace did not become ready within 20 seconds")

            page, content_type = get(base_url, "/")
            page_text = page.decode("utf-8")
            if "text/html" not in content_type or 'id="ocr-enabled"' not in page_text:
                raise AssertionError("OCR selection was not available in the upload screen")
            post_json(base_url, "/api/collections", {"name": "ocr-demo"})

            upload_result: list[dict[str, object]] = []
            upload_error: list[Exception] = []

            def upload() -> None:
                try:
                    upload_result.append(
                        post_json(
                            base_url,
                            "/api/import",
                            {
                                "path": str(sample_pdf),
                                "collection": "ocr-demo",
                                "ocr": True,
                            },
                        )
                    )
                except Exception as error:
                    upload_error.append(error)

            upload_thread = threading.Thread(target=upload, daemon=True)
            upload_thread.start()
            saw_progress = False
            while upload_thread.is_alive():
                status_body, _ = get(base_url, "/api/status?" + urlencode({"collection": "ocr-demo"}))
                status = json.loads(status_body.decode("utf-8"))
                current = status["progress"]
                saw_progress |= bool(current["active"] and current["total"])
                time.sleep(0.15)
            upload_thread.join()
            if upload_error:
                raise upload_error[0]
            imported = upload_result[0]
            if not saw_progress or imported["imported"] != 1 or imported["errors"]:
                raise AssertionError(f"OCR upload or progress failed: {imported}")

            answer = post_json(
                base_url,
                "/api/ask",
                {
                    "question": "What is the replacement filter part number?",
                    "collection": "ocr-demo",
                },
            )
            citation = next(source for source in answer["sources"] if source["page"] == 2)
            if "RF-2084" not in answer["answer"] or not citation["region"]:
                raise AssertionError(f"Page-two OCR evidence was not returned: {answer}")

            citation_path = citation["url"]
            evidence, evidence_type = get(base_url, citation_path)
            evidence_text = evidence.decode("utf-8")
            if (
                "text/html" not in evidence_type
                or "Scanned page 2" not in evidence_text
                or "RF-2084" not in evidence_text
                or "page-region-highlight" not in evidence_text
                or "Open original PDF at page 2" not in evidence_text
            ):
                raise AssertionError("Citation page did not show page-two OCR evidence")

            page_image, image_type = get(
                base_url,
                f"/source/{citation['id']}/page.png?collection=ocr-demo",
            )
            original_pdf, pdf_type = get(
                base_url,
                f"/source/{citation['id']}/pdf?collection=ocr-demo",
            )
            if not page_image.startswith(b"\x89PNG\r\n\x1a\n") or image_type != "image/png":
                raise AssertionError("Page-two scanned image could not be opened")
            if not original_pdf.startswith(b"%PDF-") or "application/pdf" not in pdf_type:
                raise AssertionError("Original scanned PDF could not be opened")

            print("OCR smoke passed: upload → page-two fact → cited scanned page and PDF.")
            print(f"Answer: {answer['answer']}")
            print(f"Citation: {citation['title']} · {citation['location']}")
        finally:
            server.terminate()
            try:
                server.wait(timeout=10)
            except subprocess.TimeoutExpired:
                server.kill()
                server.wait(timeout=5)


if __name__ == "__main__":
    main()
