#!/usr/bin/env python3
"""Exercise installed audio import, retrieval, and browser citation playback."""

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
from urllib.parse import parse_qs, urljoin, urlsplit
from urllib.request import Request, urlopen


ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "examples" / "audio_ingest" / "pacific-ocean.wav"
COLLECTION = "audio-smoke"


def request(
    base_url: str,
    path: str,
    payload: dict | None = None,
    *,
    headers: dict[str, str] | None = None,
) -> tuple[object, dict[str, str], int]:
    outgoing_headers = {"Accept": "application/json"}
    outgoing_headers.update(headers or {})
    data = None
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        outgoing_headers["Content-Type"] = "application/json"
    outgoing = Request(urljoin(base_url, path), data=data, headers=outgoing_headers)
    with urlopen(outgoing, timeout=5) as response:
        body = response.read()
        response_headers = dict(response.headers.items())
        status = response.status
    content_type = response_headers.get("Content-Type", "")
    if "json" in content_type and body:
        return json.loads(body.decode("utf-8")), response_headers, status
    return body, response_headers, status


def available_port() -> int:
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return int(listener.getsockname()[1])


def configured_model() -> str:
    # A local model name or path may be supplied to reuse an existing install.
    return os.environ.get("LOCAL_RAG_AUDIO_MODEL", "tiny.en")


def clean_environment(database_path: Path) -> dict[str, str]:
    environment = os.environ.copy()
    environment["LOCAL_RAG_DB"] = str(database_path)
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
    return environment


def run_import(audio_cli: str, environment: dict[str, str]) -> dict:
    model = configured_model()
    result = subprocess.run(
        [audio_cli, str(FIXTURE), "--collection", COLLECTION, "--model", model],
        check=True,
        capture_output=True,
        text=True,
        env=environment,
        cwd=ROOT,
    )
    try:
        summary = json.loads(result.stdout)
    except json.JSONDecodeError as error:
        raise RuntimeError(f"Audio importer did not return JSON: {result.stdout!r}") from error
    if summary.get("errors"):
        raise AssertionError(f"Audio importer reported errors: {summary['errors']}")
    if not summary.get("imported") or not summary.get("segments"):
        raise AssertionError(f"Audio importer did not persist timestamped speech: {summary}")
    return summary


def start_server(
    workbench_cli: str,
    environment: dict[str, str],
    port: int,
    log_path: Path,
) -> subprocess.Popen:
    log = log_path.open("w", encoding="utf-8")
    try:
        process = subprocess.Popen(
            [workbench_cli, "serve", "--no-browser", "--host", "127.0.0.1", "--port", str(port)],
            stdout=log,
            stderr=subprocess.STDOUT,
            env=environment,
            cwd=ROOT,
        )
    finally:
        log.close()
    return process


def wait_until_ready(server: subprocess.Popen, base_url: str, log_path: Path) -> None:
    deadline = time.monotonic() + 20
    while time.monotonic() < deadline:
        if server.poll() is not None:
            break
        try:
            status, _, _ = request(base_url, f"/api/status?collection={COLLECTION}")
            if isinstance(status, dict) and status.get("collection") == COLLECTION:
                return
        except (OSError, URLError, TimeoutError):
            time.sleep(0.2)
    log = log_path.read_text(encoding="utf-8", errors="replace")
    if server.poll() is None:
        server.terminate()
        server.wait(timeout=5)
    raise RuntimeError(f"Installed workbench did not become ready within 20 seconds. Server log:\n{log[-4000:]}")


def verify_citation(base_url: str, answer: dict, audio_bytes: bytes) -> None:
    response_text = str(answer.get("answer", ""))
    if "pacific" not in response_text.casefold():
        raise AssertionError(f"The answer omitted the spoken fact: {answer}")
    sources = answer.get("sources") or []
    source = next(
        (
            item for item in sources
            if "pacific" in str(item.get("excerpt", "")).casefold()
        ),
        None,
    )
    if source is None:
        raise AssertionError(f"No returned citation contains the spoken fact: {answer}")

    citation_url = urljoin(base_url, str(source.get("url", "")))
    citation = urlsplit(citation_url)
    expected_path = f"/audio/{source['id']}"
    if citation.path != expected_path:
        raise AssertionError(f"Audio citation did not open its recording reader: {citation_url}")
    citation_query = parse_qs(citation.query)
    collection = citation_query.get("collection", [COLLECTION])[0]
    if collection != COLLECTION:
        raise AssertionError(f"Citation points to the wrong collection: {citation_url}")
    segment_fragment = citation.fragment
    if segment_fragment and segment_fragment != f"segment-{source['id']}":
        raise AssertionError(f"Citation fragment does not identify the cited segment: {citation_url}")

    reader_html, html_headers, status = request(base_url, citation.path + (f"?{citation.query}" if citation.query else ""))
    if status != 200 or "text/html" not in html_headers.get("Content-Type", ""):
        raise AssertionError(f"Audio citation did not open an HTML reader ({status})")
    page = reader_html.decode("utf-8", errors="replace") if isinstance(reader_html, bytes) else str(reader_html)
    if "<audio" not in page.casefold() or "pacific" not in page.casefold():
        raise AssertionError("Audio reader did not render the cited transcript and player")

    api_path = f"/api/audio/{source['id']}?collection={collection}"
    if "t" in citation_query:
        api_path += f"&t={citation_query['t'][0]}"
    reader, _, _ = request(base_url, api_path)
    if not isinstance(reader, dict):
        raise AssertionError(f"Audio reader API did not return JSON: {reader!r}")
    segments = reader.get("segments") or []
    matching = next(
        (
            item for item in segments
            if item.get("id", item.get("passage_id")) == source["id"]
        ),
        None,
    )
    if matching is None:
        raise AssertionError(f"Reader API did not resolve the cited timestamp segment: {reader}")
    expected_seek = float(citation_query["t"][0]) if "t" in citation_query else float(
        matching.get("start_seconds", 0)
    )
    actual_seek = float(reader.get("seek_seconds", -1))
    if abs(actual_seek - expected_seek) > 0.02:
        raise AssertionError(f"Reader seeks to {actual_seek}s instead of the cited {expected_seek}s")
    current = reader.get("current_segment")
    current_id = current.get("id", current.get("passage_id")) if isinstance(current, dict) else current
    if current_id != source["id"]:
        raise AssertionError(f"Reader selected segment {current_id}, expected {source['id']}")

    audio_url = str(reader.get("audio_url", ""))
    if not audio_url:
        raise AssertionError(f"Reader API omitted the audio URL: {reader}")
    audio_path = urlsplit(urljoin(base_url, audio_url))
    audio_request = Request(
        urljoin(base_url, audio_url),
        headers={"Accept": "audio/*", "Range": "bytes=0-15"},
    )
    with urlopen(audio_request, timeout=5) as response:
        data = response.read()
        content_range = response.headers.get("Content-Range", "")
        media_type = response.headers.get("Content-Type", "")
    if not audio_path.path.endswith("/file") or content_range != f"bytes 0-15/{len(audio_bytes)}":
        raise AssertionError(f"Recording endpoint did not honor playback seeking: {content_range!r}")
    if data != audio_bytes[:16] or "audio/" not in media_type:
        raise AssertionError("Recording endpoint did not serve the imported audio bytes")


def main() -> None:
    audio_cli = shutil.which("rag-workbench-audio-import")
    if not audio_cli:
        raise SystemExit("Install the project first; the required rag-workbench-audio-import command is not on PATH.")
    workbench_cli = shutil.which("rag-workbench")
    if not workbench_cli:
        raise SystemExit("Install the project first; the required rag-workbench serve command is not on PATH.")
    if not FIXTURE.is_file():
        raise SystemExit(f"Audio fixture is missing: {FIXTURE}")

    with tempfile.TemporaryDirectory(prefix=".audio-ingest-smoke-", dir=ROOT / "scripts") as temporary_directory:
        temporary_path = Path(temporary_directory)
        database_path = temporary_path / "collections.sqlite3"
        environment = clean_environment(database_path)
        environment["HF_HOME"] = str(temporary_path / "huggingface")
        environment["HF_HUB_CACHE"] = str(temporary_path / "huggingface" / "hub")
        summary = run_import(audio_cli, environment)

        port = available_port()
        base_url = f"http://127.0.0.1:{port}/"
        server_log = temporary_path / "server.log"
        server = start_server(workbench_cli, environment, port, server_log)
        try:
            wait_until_ready(server, base_url, server_log)
            answer, _, _ = request(
                base_url,
                "/api/ask",
                {"collection": COLLECTION, "question": "Which ocean is the largest on Earth?"},
            )
            if not isinstance(answer, dict):
                raise AssertionError(f"Ask endpoint did not return JSON: {answer!r}")
            verify_citation(base_url, answer, FIXTURE.read_bytes())
        finally:
            if server.poll() is None:
                server.terminate()
                try:
                    server.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    server.kill()
                    server.wait(timeout=5)

    print(
        f"Audio smoke passed: imported {summary.get('segments')} timestamped segment(s), "
        f"retrieved the Pacific Ocean fact, and opened its seeking citation."
    )


if __name__ == "__main__":
    main()
