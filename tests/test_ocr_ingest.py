import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from pypdf import PdfReader, PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

from local_rag.answer import answer_question
from local_rag.storage import Collection


@pytest.mark.skipif(shutil.which("tesseract") is None, reason="requires local Tesseract")
def test_ocr_import_mixed_pdf_keeps_native_text_and_scanned_page_evidence(tmp_path):
    pytest.importorskip("pytesseract")
    pytest.importorskip("pypdfium2")
    scanned_pdf = Path(__file__).parents[1] / "examples/ocr_ingest/scanned-manual.pdf"
    scanned_pages = PdfReader(scanned_pdf).pages
    assert len(scanned_pages) == 2
    assert all(not (page.extract_text() or "").strip() for page in scanned_pages)

    source = tmp_path / "mixed-manual.pdf"
    writer = PdfWriter()
    text_page = writer.add_blank_page(width=612, height=792)
    font = DictionaryObject(
        {
            NameObject("/Type"): NameObject("/Font"),
            NameObject("/Subtype"): NameObject("/Type1"),
            NameObject("/BaseFont"): NameObject("/Helvetica"),
        }
    )
    fonts = DictionaryObject({NameObject("/F1"): writer._add_object(font)})
    text_page[NameObject("/Resources")] = writer._add_object(
        DictionaryObject({NameObject("/Font"): fonts})
    )
    content = DecodedStreamObject()
    content.set_data(b"BT /F1 14 Tf 72 720 Td (The setup code is amber-17.) Tj ET")
    text_page[NameObject("/Contents")] = writer._add_object(content)
    writer.add_page(scanned_pages[1])
    with source.open("wb") as output:
        writer.write(output)

    database_path = tmp_path / "collection.sqlite3"
    environment = os.environ.copy()
    environment["LOCAL_RAG_DB"] = str(database_path)
    command = subprocess.run(
        [
            sys.executable,
            "-m",
            "rag_workbench.ocr_ingest",
            "ingest",
            str(source),
            "--collection",
            "ocr-test",
        ],
        cwd=Path(__file__).parents[1],
        env=environment,
        capture_output=True,
        text=True,
        check=True,
    )
    result = json.loads(command.stdout)
    assert result["imported"] == 1
    assert result["errors"] == []

    collection = Collection(database_path).for_collection("ocr-test")
    document = collection.documents()[0]
    assert (document["page_count"], document["searchable_pages"], document["ocr_pages"]) == (2, 2, 1)
    native = collection.search("setup code amber")[0]
    assert native.location == "Page 1"
    assert native.page == 1

    answer = answer_question(collection, "What is the replacement filter part number?")
    citation = answer["sources"][0]
    assert "RF-2084" in answer["answer"]
    assert citation["location"] == "第 2 页 · OCR"
    assert citation["page"] == 2
    assert citation["region"]
    assert any("RF-2084" in passage.content for passage in collection.page_passages(source, 2))
    assert all("RF-2084" not in passage.content for passage in collection.page_passages(source, 1))
