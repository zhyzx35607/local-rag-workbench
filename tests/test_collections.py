from urllib.parse import parse_qs, urlsplit

import pytest
from fastapi.testclient import TestClient

from local_rag.answer import answer_question
from local_rag.ingest import import_path
from local_rag.storage import Collection
from local_rag.web import create_app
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


@pytest.fixture
def searchable_collections(tmp_path):
    app = create_app(tmp_path / "knowledge.sqlite3")
    manager = app.state.collection
    markers = {"default": "copperbeacon", "项目 甲": "bluebeacon", "项目乙": "silverbeacon"}
    for name, marker in markers.items():
        if name != "default":
            manager.create_collection(name)
        source = tmp_path / name / "policy.md"
        source.parent.mkdir()
        source.write_text(f"# Lighthouse\n\nThe lighthouse marker is {marker}.\n", encoding="utf-8")
        import_path(manager.for_collection(name), source)
    manager.create_collection("empty")
    with TestClient(app) as client:
        yield client, markers


@pytest.mark.parametrize("selected_name", ["default", "项目 甲", "项目乙"])
def test_search_returns_only_selected_collection_with_openable_sources(
    searchable_collections, selected_name,
):
    client, markers = searchable_collections
    response = client.get("/api/search", params={"q": "lighthouse", "collection": selected_name})
    response.raise_for_status()
    payload = response.json()
    assert len(payload["results"]) == 1
    source = payload["results"][0]
    assert source["collection"] == selected_name
    assert source["document_id"] > 0
    assert source["document"] == source["title"] == source["file"] == "policy.md"
    assert "Heading: Lighthouse" in source["location"]
    assert source["excerpt"] == f"The lighthouse marker is {markers[selected_name]}."
    assert payload["source_scope"]["document_count"] == 1
    assert payload["source_scope"]["matched_document_ids"] == [source["document_id"]]
    assert payload["source_scope"]["result_count"] == 1

    source_url = urlsplit(source["url"])
    assert parse_qs(source_url.query).get("collection", ["default"]) == [selected_name]
    original = client.get(source["url"])
    original.raise_for_status()
    assert markers[selected_name] in original.text
    for other_name, other_marker in markers.items():
        if other_name == selected_name:
            continue
        assert other_marker not in original.text
        assert client.get(source_url.path, params={"collection": other_name}).status_code == 404


@pytest.mark.parametrize("selected_name", ["项目 甲", "empty"])
def test_search_without_matches_never_falls_back_to_default(searchable_collections, selected_name):
    client, markers = searchable_collections
    query = markers["default"]
    control = client.get("/api/search", params={"q": query})
    control.raise_for_status()
    assert control.json()["results"]

    response = client.get("/api/search", params={"q": query, "collection": selected_name})
    response.raise_for_status()
    payload = response.json()
    assert payload["results"] == []
    assert payload["source_scope"]["mode"] == "all"
    assert payload["source_scope"]["document_count"] == (0 if selected_name == "empty" else 1)
    assert payload["source_scope"]["matched_document_ids"] == []
    assert payload["source_scope"]["result_count"] == 0


def test_search_unknown_collection_does_not_fall_back_to_default(searchable_collections):
    client, _ = searchable_collections
    response = client.get("/api/search", params={"q": "lighthouse", "collection": "missing"})
    assert response.status_code == 404
