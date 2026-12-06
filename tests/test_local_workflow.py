from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

from local_rag.answer import answer_question
from local_rag.ingest import import_path
from local_rag.storage import Collection


def test_markdown_heading_is_kept_as_searchable_citation(tmp_path):
    source = tmp_path / "garden.md"
    source.write_text(
        "# Garden Notes\n\n## Watering\n\nWater tomatoes deeply in the morning.\n",
        encoding="utf-8",
    )
    collection = Collection(tmp_path / "collection.sqlite3")

    result = import_path(collection, source)
    answer = answer_question(collection, "When should I water tomatoes?")

    assert result["imported"] == 1
    assert answer["mode"] == "extractive"
    assert "morning" in answer["answer"]
    assert answer["sources"][0]["location"].startswith("Heading: Garden Notes › Watering")
    assert answer["sources"][0]["url"].startswith("/source/")


def test_audio_answer_links_to_playback_reader(tmp_path):
    recording = tmp_path / "recording.wav"
    recording.write_bytes(b"audio")
    database = Collection(tmp_path / "collection.sqlite3")
    database.create_collection("recordings")
    collection = database.for_collection("recordings")
    collection.add_document(
        str(recording),
        recording.name,
        "wav",
        [("The Pacific Ocean is the largest ocean.", "00:00:01.000–00:00:02.000")],
    )

    answer = answer_question(collection, "Which ocean is the largest?")

    source = answer["sources"][0]
    assert source["url"] == f"/audio/{source['id']}?collection=recordings"


def test_text_import_has_searchable_passage(tmp_path):
    source = tmp_path / "trail.txt"
    source.write_text("The north entrance has a drinking fountain.\n", encoding="utf-8")
    collection = Collection(tmp_path / "collection.sqlite3")

    result = import_path(collection, source)
    matches = collection.search("drinking fountain")

    assert result["imported"] == 1
    assert matches[0].title == "trail.txt"
    assert matches[0].location == "Line 1"


def test_pdf_import_cites_the_page_number(tmp_path):
    source = tmp_path / "permit.pdf"
    writer = PdfWriter()

    for sentence in ("An old notice belongs on page one.", "The permit is valid for five years."):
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
        content.set_data(f"BT /F1 12 Tf 72 720 Td ({sentence}) Tj ET".encode())
        page[NameObject("/Contents")] = writer._add_object(content)

    with source.open("wb") as output:
        writer.write(output)

    collection = Collection(tmp_path / "collection.sqlite3")
    result = import_path(collection, source)
    matches = collection.search("permit valid five years")

    assert result["imported"] == 1
    assert matches[0].location == "Page 2"


def test_extractive_answer_uses_meaningful_question_terms(tmp_path):
    documents = tmp_path / "documents"
    documents.mkdir()
    (documents / "trail.txt").write_text(
        "The Riverside loop is 3.2 miles long and takes ninety minutes.", encoding="utf-8"
    )
    (documents / "garden.txt").write_text(
        "Water vegetable beds deeply in the early morning.", encoding="utf-8"
    )
    collection = Collection(tmp_path / "collection.sqlite3")
    import_path(collection, documents)

    answer = answer_question(collection, "How long is the Riverside loop?")

    assert "3.2 miles" in answer["answer"]
    assert all(source["title"] == "trail.txt" for source in answer["sources"])
