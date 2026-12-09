import pytest

from local_rag.answer import answer_question
from local_rag.ingest import import_path
from local_rag.storage import Collection
from rag_workbench.collections import move_document


def test_move_preserves_passages_and_retrieval_after_restart(tmp_path):
    database_path = tmp_path / "knowledge.sqlite3"
    source = tmp_path / "harbor.txt"
    source.write_text("The harbor project uses a blue lighthouse marker.", encoding="utf-8")
    manager = Collection(database_path)
    manager.create_collection("harbor")
    manager.create_collection("orchard")
    harbor = manager.for_collection("harbor")
    orchard = manager.for_collection("orchard")
    import_path(harbor, source)

    original_passage = harbor.search("blue lighthouse")[0]
    moved = move_document(harbor, str(source), "orchard")

    assert moved == {
        "moved": 1,
        "path": str(source.resolve()),
        "title": "harbor.txt",
        "collection": "orchard",
    }
    assert harbor.counts() == {"documents": 0, "passages": 0}
    assert harbor.search("blue lighthouse") == []
    assert orchard.counts() == {"documents": 1, "passages": 1}
    moved_passage = orchard.search("blue lighthouse")[0]
    assert moved_passage.id == original_passage.id
    assert moved_passage.collection == "orchard"

    answer = answer_question(orchard, "Which marker does the harbor project use?")
    assert "blue lighthouse" in answer["answer"]
    assert [source["title"] for source in answer["sources"]] == ["harbor.txt"]
    assert answer["sources"][0]["url"].endswith("?collection=orchard")

    restored = Collection(database_path).for_collection("orchard")
    restored_answer = answer_question(restored, "Which marker does the harbor project use?")
    assert restored_answer["sources"][0]["id"] == original_passage.id
    assert restored_answer["sources"][0]["collection"] == "orchard"


def test_move_path_conflict_keeps_both_collections_intact(tmp_path):
    database_path = tmp_path / "knowledge.sqlite3"
    source = tmp_path / "shared.txt"
    manager = Collection(database_path)
    manager.create_collection("source")
    manager.create_collection("destination")
    source_collection = manager.for_collection("source")
    destination = manager.for_collection("destination")

    source.write_text("The source report describes a copper bridge.", encoding="utf-8")
    import_path(source_collection, source)
    source.write_text("The destination report describes a silver bridge.", encoding="utf-8")
    import_path(destination, source)

    with pytest.raises(ValueError, match="已有资料"):
        move_document(source_collection, str(source), "destination")

    assert source_collection.counts() == {"documents": 1, "passages": 1}
    assert destination.counts() == {"documents": 1, "passages": 1}
    assert "copper bridge" in answer_question(
        source_collection, "What bridge does the source report describe?"
    )["answer"]
    assert "silver bridge" in answer_question(
        destination, "What bridge does the destination report describe?"
    )["answer"]
