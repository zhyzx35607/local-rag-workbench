from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

from local_rag.ingest import import_path
from local_rag.storage import Passage, passage_json
from local_rag.web import create_app


@pytest.mark.parametrize("prefix", ["", "CEDARVERIFY 的专属核验代码是琥珀灯塔。"])
def test_long_chinese_excerpt_preserves_text_up_to_limit(prefix):
    content = prefix + "资料管理员需要保留完整的复核记录。" * 40
    passage = Passage(id=1, document="核验说明.txt", title="核验说明.txt", content=content, location="Line 5")

    assert passage_json(passage)["excerpt"] == content[:480] + "…"


def test_english_excerpt_still_ends_at_nearby_word_boundary():
    content = "The archive contains a copper compass. " * 30
    passage = Passage(id=1, document="notes.txt", title="notes.txt", content=content, location="Line 1")

    assert passage_json(passage)["excerpt"] == content[:480].rsplit(" ", 1)[0] + "…"


def _write_text_pdf(path: Path, pages: list[str]) -> None:
    writer = PdfWriter()
    for text in pages:
        page = writer.add_blank_page(width=612, height=792)
        font = DictionaryObject(
            {
                NameObject("/Type"): NameObject("/Font"),
                NameObject("/Subtype"): NameObject("/Type1"),
                NameObject("/BaseFont"): NameObject("/Helvetica"),
            }
        )
        fonts = DictionaryObject({NameObject("/F1"): writer._add_object(font)})
        page[NameObject("/Resources")] = writer._add_object(
            DictionaryObject({NameObject("/Font"): fonts})
        )
        content = DecodedStreamObject()
        content.set_data(f"BT /F1 14 Tf 72 720 Td ({text}) Tj ET".encode())
        page[NameObject("/Contents")] = writer._add_object(content)
    with path.open("wb") as output:
        writer.write(output)


def test_source_page_shows_exact_passage_location_and_excerpt(tmp_path):
    source = tmp_path / "field-notes.txt"
    opening = "Opening context " * 100
    hit = "The north gate uses a copper marker. " + "Additional gate detail. " * 30
    closing = "Closing context. " + "Additional closing detail. " * 30
    source.write_text(
        f"{opening}\n\n{hit}\n\n{closing}",
        encoding="utf-8",
    )
    app = create_app(tmp_path / "collection.sqlite3")
    import_path(app.state.collection, source)
    passage = next(
        item
        for item in app.state.collection.document_passages(
            app.state.collection.documents()[0]["id"]
        )
        if "north gate" in item.content
    )

    with TestClient(app) as client:
        response = client.get(f"/source/{passage.id}?collection=default")

    assert response.status_code == 200
    assert "<small>前一处 · Line 1</small>" in response.text
    assert "<small>命中片段 · Line 3</small>" in response.text
    assert "<small>后一处 · Line 5</small>" in response.text
    assert "<small class='source-location'>Line 3</small>" in response.text
    assert f">{passage.content}</pre>" in response.text
    assert "Opening context" in response.text
    assert "The north gate uses a copper marker." in response.text
    assert "Closing context." in response.text


def test_pdf_source_page_shows_page_number_and_surrounding_page_text(tmp_path):
    source = tmp_path / "harbor-guide.pdf"
    _write_text_pdf(
        source,
        [
            "First page contains an unrelated decoy passage.",
            "Harbor access notes begin here. The north gate uses a copper marker. "
            "The path continues toward the old lighthouse.",
        ],
    )
    app = create_app(tmp_path / "collection.sqlite3")
    import_path(app.state.collection, source)
    passage = next(
        item
        for item in app.state.collection.document_passages(
            app.state.collection.documents()[0]["id"]
        )
        if "north gate" in item.content
    )

    with TestClient(app) as client:
        response = client.get(f"/source/{passage.id}?collection=default")

    assert response.status_code == 200
    assert "第 2 页识别文字" in response.text
    assert "The north gate uses a copper marker." in response.text
    assert "Harbor access notes begin here." in response.text
    assert "The path continues toward the old lighthouse." in response.text
    assert "First page contains an unrelated decoy passage." not in response.text


def test_missing_original_file_returns_gone_but_other_source_remains(
    tmp_path,
):
    missing_source = tmp_path / "removed.txt"
    missing_source.write_text("The archived report records a violet bridge.", encoding="utf-8")
    available_source = tmp_path / "available.txt"
    available_source.write_text("The active report records a silver bridge.", encoding="utf-8")
    app = create_app(tmp_path / "collection.sqlite3")
    import_path(app.state.collection, missing_source)
    import_path(app.state.collection, available_source)
    passages = {
        item.title: item
        for document in app.state.collection.documents()
        for item in app.state.collection.document_passages(document["id"])
    }
    removed_passage = passages["removed.txt"]
    available_passage = passages["available.txt"]
    missing_source.unlink()

    with TestClient(app) as client:
        evidence = client.get(f"/source/{removed_passage.id}?collection=default")
        original_file = client.get(f"/source/{removed_passage.id}/file?collection=default")
        other_evidence = client.get(f"/source/{available_passage.id}?collection=default")

    assert evidence.status_code == 410
    assert "role='status'" in evidence.text
    assert "请恢复文件，或从新位置重新导入后再查看原文。" in evidence.text
    assert "The archived report records a violet bridge." not in evidence.text
    assert original_file.status_code == 404
    assert original_file.json()["detail"] == "原始资料已不可用。"
    assert other_evidence.status_code == 200
    assert "The active report records a silver bridge." in other_evidence.text


def test_source_lookup_is_scoped_to_collection(tmp_path):
    source = tmp_path / "private-notes.txt"
    source.write_text("The west archive contains a bronze compass.", encoding="utf-8")
    app = create_app(tmp_path / "collection.sqlite3")
    app.state.collection.create_collection("archive")
    archive = app.state.collection.for_collection("archive")
    import_path(archive, source)
    passage = archive.document_passages(archive.documents()[0]["id"])[0]

    with TestClient(app) as client:
        wrong_collection = client.get(f"/source/{passage.id}?collection=default")
        correct_collection = client.get(f"/source/{passage.id}?collection=archive")

    assert wrong_collection.status_code == 404
    assert wrong_collection.json()["detail"] == "找不到原文片段"
    assert correct_collection.status_code == 200
    assert "The west archive contains a bronze compass." in correct_collection.text
