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


def test_text_import_has_searchable_passage(tmp_path):
    source = tmp_path / "trail.txt"
    source.write_text("The north entrance has a drinking fountain.\n", encoding="utf-8")
    collection = Collection(tmp_path / "collection.sqlite3")

    result = import_path(collection, source)
    matches = collection.search("drinking fountain")

    assert result["imported"] == 1
    assert matches[0].title == "trail.txt"
    assert matches[0].location == "Line 1"
