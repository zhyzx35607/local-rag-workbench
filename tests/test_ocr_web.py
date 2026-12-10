import hashlib
import shutil
from pathlib import Path

import pytest


@pytest.mark.parametrize(
    ("message", "hint"),
    [
        (
            "缺少 OCR 可选 Python 依赖。请在项目目录运行 `uv sync --extra ocr`，或运行 "
            "`python -m pip install '.[ocr]'`，然后安装 Tesseract OCR。",
            "uv sync --extra ocr",
        ),
        (
            "找不到 Tesseract OCR 程序。Debian 或 Ubuntu 可运行 `sudo apt install "
            "tesseract-ocr tesseract-ocr-chi-sim`；macOS 可运行 `brew install "
            "tesseract tesseract-lang`；Windows 请安装 Tesseract OCR 并将程序目录加入 PATH。",
            "sudo apt install tesseract-ocr",
        ),
    ],
)
def test_ocr_dependency_failure_is_actionable(tmp_path, monkeypatch, message, hint):
    import local_rag.ingest
    from local_rag.web import ImportRequest, create_app

    def missing_runtime():
        raise ValueError(message)

    monkeypatch.setattr(local_rag.ingest, "_ocr_modules", missing_runtime)
    pdf = Path(__file__).parents[1] / "examples/ocr_ingest/scanned-manual.pdf"
    app = create_app(tmp_path / "collection.sqlite3")
    import_endpoint = next(
        route.endpoint for route in app.routes if getattr(route, "path", None) == "/api/import"
    )

    result = import_endpoint(ImportRequest(path=str(pdf), ocr=True))

    assert result["imported"] == 0
    assert result["errors"][0]["error"] == message
    assert hint in result["errors"][0]["error"]


def test_failed_ocr_upload_restores_previous_pdf(tmp_path, monkeypatch):
    import local_rag.ingest
    from fastapi.testclient import TestClient
    from local_rag.web import create_app

    def missing_runtime():
        raise ValueError("缺少 OCR 可选 Python 依赖。")

    monkeypatch.setattr(local_rag.ingest, "_ocr_modules", missing_runtime)
    samples = Path(__file__).parents[1] / "examples"
    original = (samples / "ocr_ingest/scanned-manual.pdf").read_bytes()
    replacement = (samples / "scanned_pdf/双语扫描样例.pdf").read_bytes()
    app = create_app(tmp_path / "collection.sqlite3")

    with TestClient(app) as client:
        client.post("/api/upload?filename=记录.pdf&ocr=false", content=original).raise_for_status()
        document = app.state.collection.documents()[0]
        uploaded_path = Path(document["path"])

        failed = client.post(
            "/api/upload?filename=记录.pdf&ocr=true", content=replacement
        )

    assert failed.status_code == 200
    assert failed.json()["errors"]
    assert uploaded_path.read_bytes() == original
    record = app.state.collection.document_record(str(uploaded_path.resolve()))
    assert record["checksum"] == hashlib.sha256(original).hexdigest()


@pytest.mark.skipif(shutil.which("tesseract") is None, reason="requires local Tesseract")
def test_ocr_import_shows_page_evidence_in_workspace(tmp_path, monkeypatch):
    pytest.importorskip("pytesseract")
    pytest.importorskip("pypdfium2")
    from local_rag.web import AskRequest, ImportRequest, create_app

    for key in (
        "LOCAL_RAG_BASE_URL",
        "OPENAI_BASE_URL",
        "OPENAI_API_BASE",
        "LOCAL_RAG_API_KEY",
        "OPENAI_API_KEY",
        "LOCAL_RAG_MODEL",
        "OPENAI_MODEL",
    ):
        monkeypatch.delenv(key, raising=False)

    pdf = Path(__file__).parents[1] / "examples/ocr_ingest/scanned-manual.pdf"
    app = create_app(tmp_path / "collection.sqlite3")
    endpoints = {
        route.path: route.endpoint
        for route in app.routes
        if hasattr(route, "path") and hasattr(route, "endpoint")
    }

    upload_screen = endpoints["/"]().body.decode()
    assert 'id="ocr-enabled"' in upload_screen
    assert 'id="import-progress"' in upload_screen
    assert 'id="ocr-note"' in upload_screen
    assert "Tesseract" in upload_screen and "pypdfium2" in upload_screen

    status = endpoints["/api/status"](name="default")
    assert status["ocr"]["available"]
    imported = endpoints["/api/import"](ImportRequest(path=str(pdf), ocr=True))
    assert imported["imported"] == 1
    answer = endpoints["/api/ask"](
        AskRequest(question="What is the replacement filter part number?")
    )
    source = next(item for item in answer["sources"] if item["page"] == 2)

    evidence = endpoints["/source/{passage_id}"](source["id"], name="default")
    page = evidence.body.decode()
    assert "扫描页 2" in page
    assert "原文片段" in page
    assert "RF-2084" in page
    assert "page-region-highlight" in page

    image = endpoints["/source/{passage_id}/page.png"](source["id"], name="default")
    assert image.media_type == "image/png"
    assert image.body.startswith(b"\x89PNG\r\n\x1a\n")
