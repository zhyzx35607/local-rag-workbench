from __future__ import annotations

import csv
import io
import os
import subprocess
import sys
from pathlib import Path

from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

from local_rag.ingest import import_path
from local_rag.storage import Collection
from rag_workbench.batch_answers import (
    export_run,
    get_run,
    list_runs,
    parse_question_set,
    rerun_question,
    run_batch,
)

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "examples" / "batch_answers"
QUESTIONS = [
    "How many days do customers have to return an item?",
    "Where is the refund sent and how long does it take?",
    "What color is the lunar warranty?",
]


def test_question_set_accepts_json() -> None:
    parsed = parse_question_set(
        '{"name": "JSON set", "questions": ["What is the return window?"]}',
        "questions.json",
    )
    assert parsed == {"name": "JSON set", "questions": ["What is the return window?"]}


def _offline_environment(database_path: Path) -> dict[str, str]:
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


def test_cli_run_persists_cited_answers_and_unanswered_row(tmp_path: Path) -> None:
    database_path = tmp_path / "collections.sqlite3"
    report_path = tmp_path / "answers.html"
    command = [
        sys.executable,
        "-m",
        "rag_workbench.batch_answers",
        "run",
        str(EXAMPLES / "questions.yaml"),
        "--collection",
        str(EXAMPLES / "demo"),
        "--offline",
        "--export",
        str(report_path),
    ]
    result = subprocess.run(
        command,
        cwd=ROOT,
        env=_offline_environment(database_path),
        check=True,
        capture_output=True,
        text=True,
    )

    collection = Collection(database_path).for_collection("demo")
    runs = list_runs(collection)
    assert len(runs) == 1
    run = get_run(collection, runs[0]["id"])
    assert run is not None
    assert len(run["items"]) == 3

    returned, refund, unsupported = run["items"]
    assert "30" in returned["answer"]
    assert returned["sources"]
    assert returned["sources"][0]["title"] == "returns.md"
    assert returned["sources"][0]["url"].startswith("/source/")
    assert "original payment method" in refund["answer"].lower()
    assert unsupported["unanswered"] is True
    assert unsupported["sources"] == []
    assert "30" in result.stdout
    assert "unanswered" in result.stdout.lower() or "no answer" in result.stdout.lower()
    assert report_path.is_file()
    assert "returns.md" in report_path.read_text(encoding="utf-8")


def test_markdown_csv_and_html_exports_include_evidence_links(tmp_path: Path) -> None:
    collection = Collection(tmp_path / "collections.sqlite3")
    import_path(collection, EXAMPLES / "demo")
    run = run_batch(collection, QUESTIONS, name="Export check", offline=True)
    unchanged_items = run["items"][1:]

    updated = rerun_question(collection, run["id"], 0, offline=True)
    saved = get_run(collection, run["id"])
    assert updated["items"][1:] == unchanged_items
    assert saved is not None and saved["items"] == updated["items"]

    markdown = export_run(saved, "md")
    assert "How many days" in markdown
    assert "30" in markdown
    assert "returns.md" in markdown
    assert "[" in markdown and "](" in markdown

    csv_text = export_run(saved, "csv")
    rows = list(csv.DictReader(io.StringIO(csv_text)))
    assert len(rows) == 3
    assert any("returns.md" in value for value in rows[0].values())
    assert any(value.startswith(("http", "file:")) for value in rows[0].values())
    assert any("unanswered" in value.lower() or "no answer" in value.lower() for value in rows[2].values())

    html = export_run(saved, "html")
    assert "<html" in html.lower()
    assert "returns.md" in html
    assert "href=" in html.lower()
    assert "lunar warranty" in html.lower()


def test_pdf_exports_link_to_the_cited_page(tmp_path: Path) -> None:
    writer = PdfWriter()
    page = writer.add_blank_page(width=612, height=792)
    font = DictionaryObject(
        {
            NameObject("/Type"): NameObject("/Font"),
            NameObject("/Subtype"): NameObject("/Type1"),
            NameObject("/BaseFont"): NameObject("/Helvetica"),
        }
    )
    page[NameObject("/Resources")] = writer._add_object(
        DictionaryObject({NameObject("/Font"): DictionaryObject({NameObject("/F1"): writer._add_object(font)})})
    )
    content = DecodedStreamObject()
    content.set_data(b"BT /F1 14 Tf 72 720 Td (The replacement filter part number is RF-2084.) Tj ET")
    page[NameObject("/Contents")] = writer._add_object(content)
    pdf_path = tmp_path / "manual.pdf"
    with pdf_path.open("wb") as output:
        writer.write(output)

    collection = Collection(tmp_path / "collections.sqlite3")
    import_path(collection, pdf_path)
    run = run_batch(collection, ["What is the replacement filter part number?"], offline=True)
    source = run["items"][0]["sources"][0]
    assert source["page"] == 1
    assert source["page_url"].endswith("#page=1&toolbar=0&view=FitH")
    assert "#page=1" in export_run(run, "md")
    assert "#page=1" in export_run(run, "csv")
    assert "#page=1" in export_run(run, "html")
