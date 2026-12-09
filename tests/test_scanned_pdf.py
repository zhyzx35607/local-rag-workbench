from pathlib import Path

from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

from local_rag.ingest import _normalize_ocr_text, import_path
from local_rag.storage import Collection


def _write_text_pdf(path: Path, pages: list[str]) -> None:
    writer = PdfWriter()
    for sentence in pages:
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
        content.set_data(f"BT /F1 14 Tf 72 720 Td ({sentence}) Tj ET".encode())
        page[NameObject("/Contents")] = writer._add_object(content)
    with path.open("wb") as output:
        writer.write(output)


def test_pdf_index_keeps_original_page_mapping_and_page_counts(tmp_path):
    source = tmp_path / "pages.pdf"
    _write_text_pdf(
        source,
        [
            "First page describes CEDAR RIVER and the north entrance.",
            "Second page describes LANTERN QUARTZ and the south entrance.",
        ],
    )
    collection = Collection(tmp_path / "collection.sqlite3")

    result = import_path(collection, source)
    document = collection.documents()[0]

    assert result["imported"] == 1
    assert (document["page_count"], document["searchable_pages"], document["ocr_pages"]) == (2, 2, 0)
    assert [item.page for item in collection.page_passages(source, 1)] == [1]
    page_two = collection.page_passages(source, 2)
    assert len(page_two) == 1
    assert "LANTERN QUARTZ" in page_two[0].content


def test_text_pdf_with_ocr_enabled_uses_text_layer_without_ocr_runtime(tmp_path, monkeypatch):
    import local_rag.ingest

    def unexpected_ocr_runtime():
        raise AssertionError("带文字层的页面不应加载 OCR 依赖")

    monkeypatch.setattr(local_rag.ingest, "_ocr_modules", unexpected_ocr_runtime)
    source = tmp_path / "native-text.pdf"
    _write_text_pdf(source, ["Native CEDAR RIVER.", "Native LANTERN QUARTZ."])
    collection = Collection(tmp_path / "collection.sqlite3")
    progress = []

    result = import_path(
        collection,
        source,
        ocr=True,
        on_page_progress=lambda *event: progress.append(event),
    )

    assert result["imported"] == 1
    assert result["errors"] == []
    assert progress == [(source.name, 1, 2, 1, 0), (source.name, 2, 2, 2, 0)]
    document = collection.documents()[0]
    assert (document["page_count"], document["searchable_pages"], document["ocr_pages"]) == (2, 2, 0)
    assert "LANTERN QUARTZ" in collection.page_passages(source, 2)[0].content
    assert import_path(collection, source, ocr=True)["unchanged"] == 1


def test_image_only_pdf_is_registered_before_local_ocr(tmp_path):
    source = Path(__file__).parents[1] / "examples/ocr_ingest/scanned-manual.pdf"
    collection = Collection(tmp_path / "collection.sqlite3")

    result = import_path(collection, source, ocr=False)

    assert result["imported"] == 1
    document = collection.documents()[0]
    assert document["page_count"] == 2
    assert document["searchable_pages"] == document["ocr_pages"] == 0
    assert collection.search("RF-2084") == []


def test_chinese_search_handles_ocr_spaces_and_single_character_errors(tmp_path):
    assert _normalize_ocr_text("青 警 归 航 742") == "青警归航742"
    collection = Collection(tmp_path / "collection.sqlite3")
    collection.add_document(
        str(tmp_path / "scan.pdf"),
        "scan.pdf",
        "pdf",
        [("独特校验短语：青警归航742", "第 2 页 · OCR", 2, None)],
    )

    hit = collection.search("青鹭归航742")[0]

    assert hit.page == 2
    assert hit.content == "独特校验短语：青警归航742"
