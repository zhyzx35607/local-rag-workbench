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
DEFAULT_MODEL_REPOSITORY = "Systran/faster-whisper-tiny.en"
DEFAULT_MODEL_REVISION = "0d3d19a32d3338f10357c0889762bd8d64bbdeba"
DEFAULT_MODEL_BIN_SIZE = 75_537_502
MODEL_FILES = ("config.json", "model.bin", "tokenizer.json", "vocabulary.txt")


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
        response_headers = {
            key.title(): value for key, value in response.headers.items()
        }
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


def _validate_model_directory(path: Path, *, expected_size: int | None = None) -> Path:
    model_path = path.expanduser().resolve()
    missing = [filename for filename in MODEL_FILES if not (model_path / filename).is_file()]
    if missing:
        raise RuntimeError(
            f"Audio model at {model_path} is incomplete; missing: {', '.join(missing)}"
        )
    model_size = (model_path / "model.bin").stat().st_size
    if model_size == 0 or (expected_size is not None and model_size != expected_size):
        expected = f"{expected_size} bytes" if expected_size is not None else "a nonempty file"
        raise RuntimeError(
            f"Audio model at {model_path} has an incomplete model.bin "
            f"({model_size} bytes; expected {expected})."
        )
    return model_path


def prepare_model(model: str, cache_dir: Path) -> Path:
    """Download a complete CTranslate2 snapshot and return its actual load path."""
    expected_size: int | None = None
    if Path(model).expanduser().is_dir():
        return _validate_model_directory(Path(model))

    if "/" in model:
        repository = model
    else:
        repository = f"Systran/faster-whisper-{model}"
    if repository == DEFAULT_MODEL_REPOSITORY:
        revision = os.environ.get("LOCAL_RAG_AUDIO_MODEL_REVISION", DEFAULT_MODEL_REVISION)
        if revision == DEFAULT_MODEL_REVISION:
            expected_size = DEFAULT_MODEL_BIN_SIZE
    else:
        revision = os.environ.get("LOCAL_RAG_AUDIO_MODEL_REVISION", "main")

    try:
        from huggingface_hub import snapshot_download
    except ImportError as error:
        raise RuntimeError(
            "The audio smoke needs huggingface-hub from the audio extra to download its model."
        ) from error

    cache_dir.mkdir(parents=True, exist_ok=True)
    configured_endpoint = os.environ.get("HF_ENDPOINT")
    endpoints = list(dict.fromkeys(
        endpoint.rstrip("/")
        for endpoint in (configured_endpoint, "https://hf-mirror.com", "https://huggingface.co")
        if endpoint
    ))
    errors: list[str] = []
    snapshot: Path | None = None
    for endpoint in endpoints:
        try:
            snapshot = Path(
                snapshot_download(
                    repo_id=repository,
                    revision=revision,
                    cache_dir=str(cache_dir),
                    allow_patterns=list(MODEL_FILES),
                    endpoint=endpoint,
                    local_files_only=True,
                )
            )
            break
        except Exception:
            pass
    if snapshot is None:
        for endpoint in endpoints:
            try:
                snapshot = Path(
                    snapshot_download(
                        repo_id=repository,
                        revision=revision,
                        cache_dir=str(cache_dir),
                        allow_patterns=list(MODEL_FILES),
                        endpoint=endpoint,
                    )
                )
                break
            except Exception as error:
                errors.append(f"{endpoint}: {type(error).__name__}")
    if snapshot is None:
        details = "; ".join(errors) or "no download endpoint was configured"
        raise RuntimeError(
            f"Could not obtain the complete audio model {repository}@{revision}: {details}"
        ) from None

    return _validate_model_directory(snapshot, expected_size=expected_size)


def clean_environment(database_path: Path, model_cache: Path) -> dict[str, str]:
    environment = os.environ.copy()
    environment["LOCAL_RAG_DB"] = str(database_path)
    environment["HF_HOME"] = str(model_cache)
    environment["HF_HUB_CACHE"] = str(model_cache)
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


def run_import(audio_cli: str, environment: dict[str, str], model_path: Path) -> dict:
    result = subprocess.run(
        [audio_cli, str(FIXTURE), "--collection", COLLECTION, "--model", str(model_path)],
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
    last_status: object = None
    while time.monotonic() < deadline:
        if server.poll() is not None:
            break
        try:
            status, _, _ = request(base_url, f"/api/status?collection={COLLECTION}")
            last_status = status
            if isinstance(status, dict) and status.get("collection") == COLLECTION:
                return
        except (OSError, URLError, TimeoutError):
            time.sleep(0.2)
    log = log_path.read_text(encoding="utf-8", errors="replace")
    if server.poll() is None:
        server.terminate()
        server.wait(timeout=5)
    raise RuntimeError(
        f"Installed workbench did not become ready within 20 seconds. "
        f"Last status: {last_status!r}. Server log:\n{log[-4000:]}"
    )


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
    if "<audio" not in page.casefold() or 'id="audio-segments"' not in page.casefold():
        raise AssertionError("Audio reader did not render its player and transcript container")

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
    if "pacific" not in str(matching.get("text", "")).casefold():
        raise AssertionError(f"Audio reader API omitted the recognized spoken fact: {matching}")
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

    configured = configured_model()
    cache_root = Path(
        os.environ.get(
            "LOCAL_RAG_AUDIO_MODEL_CACHE",
            Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache"))
            / "local-rag-workbench"
            / "audio-models",
        )
    ).expanduser()
    model_path = prepare_model(configured, cache_root)
    print(
        f"Audio model ready: {model_path} "
        f"(model.bin: {(model_path / 'model.bin').stat().st_size} bytes).",
        flush=True,
    )

    with tempfile.TemporaryDirectory(
        prefix="audio-ingest-smoke-",
        dir=os.environ.get("TMPDIR") or None,
    ) as temporary_directory:
        temporary_path = Path(temporary_directory)
        database_path = temporary_path / "collections.sqlite3"
        environment = clean_environment(database_path, cache_root)
        summary = run_import(audio_cli, environment, model_path)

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
