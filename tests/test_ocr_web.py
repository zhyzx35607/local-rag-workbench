import shutil
from pathlib import Path

import pytest


@pytest.mark.parametrize(
    ("message", "hint"),
    [
        (
            "OCR needs the optional Python packages. From the project checkout, "
            "install them with `uv sync --extra ocr` or "
            "`python -m pip install '.[ocr]'`, then install Tesseract OCR.",
            "uv sync --extra ocr",
        ),
        (
            "OCR needs the Tesseract executable. On Debian or Ubuntu, run "
            "`sudo apt install tesseract-ocr`; on macOS, run `brew install "
            "tesseract`. On Windows, install Tesseract OCR and add its install "
            "directory to PATH, then retry the import.",
            "sudo apt install tesseract-ocr",
        ),
    ],
)
def test_ocr_dependency_failure_is_actionable(tmp_path, monkeypatch, message, hint):
    from fastapi import HTTPException

    import local_rag.ingest
    from local_rag.web import ImportRequest, create_app

    def missing_runtime():
        raise ValueError(message)

    monkeypatch.setattr(local_rag.ingest, "_ocr_modules", missing_runtime)
    pdf = tmp_path / "scanned.pdf"
    pdf.write_bytes(b"placeholder")
    app = create_app(tmp_path / "collection.sqlite3")
    import_endpoint = next(
        route.endpoint for route in app.routes if getattr(route, "path", None) == "/api/import"
    )

    with pytest.raises(HTTPException) as raised:
        import_endpoint(ImportRequest(path=str(pdf), ocr=True))

    assert raised.value.status_code == 400
    assert raised.value.detail == message
    assert hint in raised.value.detail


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
    assert "Scanned page 2" in page
    assert "Recognized passage" in page
    assert "RF-2084" in page
    assert "page-region-highlight" in page

    image = endpoints["/source/{passage_id}/page.png"](source["id"], name="default")
    assert image.media_type == "image/png"
    assert image.body.startswith(b"\x89PNG\r\n\x1a\n")
