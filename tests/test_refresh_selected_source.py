import sqlite3
from urllib.parse import quote

import pytest
from fastapi.testclient import TestClient

from local_rag.web import create_app


COLLECTION = "设备资料"
OLD_MARKER = "ORBITOLD7391"
NEW_MARKER = "ORBITNEW4826"
SIBLING_MARKER = "NEIGHBOR5842"
UPDATED_CONTENT = (
    f"# 设备手册\n\n## 状态\n\nThe controller status token is {NEW_MARKER}.\n\n"
    "## 维护\n\nThe controller inspection interval is 30 days.\n\n"
    "## 复核\n\nRecord the inspection result before restarting.\n"
)


@pytest.fixture
def refreshable_documents(tmp_path, monkeypatch):
    monkeypatch.setattr("local_rag.answer.generation_config", lambda: None)
    source = tmp_path / "设备手册.md"
    source.write_text(
        f"# 设备手册\n\n## 状态\n\nThe controller status token is {OLD_MARKER}.\n\n"
        "## 维护\n\nThe controller inspection interval is 90 days.\n",
        encoding="utf-8",
    )
    sibling = tmp_path / "锅炉手册.md"
    sibling.write_text(
        f"# 锅炉手册\n\nThe boiler status token is {SIBLING_MARKER}.\n",
        encoding="utf-8",
    )
    with TestClient(create_app(tmp_path / "knowledge.sqlite3")) as client:
        client.post("/api/collections", json={"name": COLLECTION}).raise_for_status()
        for path, collection in (
            (source, COLLECTION), (sibling, COLLECTION), (source, "default")
        ):
            imported = client.post(
                "/api/import", json={"path": str(path), "collection": collection}
            )
            imported.raise_for_status()
            assert imported.json()["imported"] == 1
        selected = client.app.state.collection.for_collection(COLLECTION)
        document = selected.document_record(source)
        sibling_document = selected.document_record(sibling)
        yield client, selected, source, document, sibling_document


def _search(client, collection, document_id, query):
    response = client.get(
        "/api/search",
        params={"collection": collection, "document_ids": document_id, "q": query},
    )
    response.raise_for_status()
    return response.json()["results"]


def test_refresh_replaces_selected_source_and_preserves_identity_and_collection_scope(
    refreshable_documents,
):
    client, selected, source, document, sibling = refreshable_documents
    document_id = document["id"]
    sibling_passages = selected.document_passages(sibling["id"])
    other_collection = client.app.state.collection
    other_document = other_collection.document_record(source)
    other_passages = other_collection.document_passages(other_document["id"])
    client.patch(
        f"/api/documents/{document_id}/tags",
        params={"collection": COLLECTION},
        json={"tags": ["设备", "检修"]},
    ).raise_for_status()
    source.write_text(UPDATED_CONTENT, encoding="utf-8")

    response = client.post(
        f"/api/documents/{document_id}/reindex", json={"collection": COLLECTION}
    )
    response.raise_for_status()
    result = response.json()

    assert result["success"] is True
    assert result["imported"] == 1
    assert result["unchanged"] == 0
    assert result["documents"] == 2
    assert result["passages"] == result["chunks"] == 3
    assert result["errors"] == []
    assert result["document_id"] == result["document"]["id"] == document_id
    assert result["document"]["passages"] == 3
    assert result["document"]["tags"] == ["检修", "设备"]
    assert selected.document_record(source)["checksum"] != document["checksum"]
    assert selected.counts() == {"documents": 2, "passages": 4}
    assert selected.document_passages(sibling["id"]) == sibling_passages
    assert other_collection.document_record(source) == other_document
    assert other_collection.document_passages(other_document["id"]) == other_passages
    assert _search(client, COLLECTION, document_id, OLD_MARKER) == []
    matches = _search(client, COLLECTION, document_id, NEW_MARKER)
    assert {match["document_id"] for match in matches} == {document_id}
    assert _search(client, COLLECTION, sibling["id"], SIBLING_MARKER)
    assert _search(client, "default", other_document["id"], OLD_MARKER)

    catalog = client.get("/api/documents", params={"collection": COLLECTION}).json()
    updated = next(item for item in catalog["documents"] if item["id"] == document_id)
    assert updated["passages"] == 3
    question = "What is the controller status token?"
    answer_response = client.post(
        "/api/ask",
        json={
            "question": question,
            "collection": COLLECTION,
            "document_ids": [document_id],
        },
    )
    answer_response.raise_for_status()
    answer = answer_response.json()
    assert NEW_MARKER in answer["answer"]
    assert OLD_MARKER not in answer["answer"]
    assert answer["source_scope"]["document_ids"] == [document_id]
    assert {item["document_id"] for item in answer["sources"]} == {document_id}
    source_url = (
        f"http://testserver/source/{matches[0]['id']}?collection={quote(COLLECTION)}"
    )
    for endpoint in ("/api/answer-export", "/api/citations-export"):
        exported = client.post(
            endpoint, json={"question": question, "collection": COLLECTION, **answer}
        )
        exported.raise_for_status()
        markdown = exported.content.decode("utf-8")
        assert f"> The controller status token is {NEW_MARKER}." in markdown
        assert OLD_MARKER not in markdown
        assert SIBLING_MARKER not in markdown
        assert sibling["title"] not in markdown
        assert source_url in markdown
    preview_response = client.get(
        f"/api/source-preview/{matches[0]['id']}", params={"collection": COLLECTION}
    )
    preview_response.raise_for_status()
    preview = preview_response.json()
    assert NEW_MARKER in preview["hit"]["text"]
    assert preview["source"]["document_id"] == document_id
    assert preview["text_origin"] == "original"
    assert client.get(answer["sources"][0]["url"]).status_code == 200


def test_refresh_forces_reindex_even_when_source_is_unchanged(refreshable_documents):
    client, selected, _source, document, _sibling = refreshable_documents

    response = client.post(
        f"/api/documents/{document['id']}/reindex", json={"collection": COLLECTION}
    )

    response.raise_for_status()
    result = response.json()
    assert result["success"] is True
    assert result["imported"] == 1
    assert result["unchanged"] == 0
    assert result["chunks"] == 2
    assert result["document_id"] == document["id"]
    assert len(selected.document_passages(document["id"])) == 2


def test_refresh_rejects_unknown_and_cross_collection_document_ids(refreshable_documents):
    client, selected, source, document, _sibling = refreshable_documents
    passages = selected.document_passages(document["id"])
    source.write_text(UPDATED_CONTENT, encoding="utf-8")

    for document_id, collection in ((999999, COLLECTION), (document["id"], "default")):
        response = client.post(
            f"/api/documents/{document_id}/reindex", json={"collection": collection}
        )
        assert response.status_code == 404

    assert selected.document_record(source) == document
    assert selected.document_passages(document["id"]) == passages


def test_missing_source_preserves_old_index_and_allows_retry(refreshable_documents):
    client, selected, source, document, _sibling = refreshable_documents
    passages = selected.document_passages(document["id"])
    source.unlink()

    response = client.post(
        f"/api/documents/{document['id']}/reindex", json={"collection": COLLECTION}
    )

    assert response.status_code == 200
    result = response.json()
    assert result["success"] is False
    assert result["imported"] == 0
    assert "旧索引已保留" in result["error"]
    assert "旧索引" in result["errors"][0]["error"]
    assert "源文件" in result["errors"][0]["error"]
    assert selected.document_record(source) == document
    assert selected.document_passages(document["id"]) == passages
    assert _search(client, COLLECTION, document["id"], OLD_MARKER)
    source.write_text(UPDATED_CONTENT, encoding="utf-8")
    retry = client.post(
        f"/api/documents/{document['id']}/reindex", json={"collection": COLLECTION}
    )
    retry.raise_for_status()
    assert retry.json()["chunks"] == 3


@pytest.mark.parametrize(
    ("content", "error", "expected_status"),
    [
        (" \n\t\n", None, 200),
        (UPDATED_CONTENT, PermissionError("simulated unreadable source"), 200),
        (UPDATED_CONTENT, RuntimeError("simulated parser failure"), 422),
    ],
    ids=["empty-text", "unreadable-source", "parser-failure"],
)
def test_failed_refresh_preserves_old_index_and_releases_progress(
    refreshable_documents, monkeypatch, content, error, expected_status
):
    client, selected, source, document, _sibling = refreshable_documents
    passages = selected.document_passages(document["id"])
    source.write_text(content, encoding="utf-8")

    def fail_read(*args, **kwargs):
        raise error

    with monkeypatch.context() as patches:
        if error is not None:
            patches.setattr("local_rag.ingest._read_document", fail_read)
        response = client.post(
            f"/api/documents/{document['id']}/reindex", json={"collection": COLLECTION}
        )

    assert response.status_code == expected_status
    if expected_status == 200:
        result = response.json()
        assert result["success"] is False
        assert "旧索引" in result["error"]
        assert "检查" in result["error"]
    else:
        assert "旧索引" in response.json()["detail"]
    assert selected.document_record(source) == document
    assert selected.document_passages(document["id"]) == passages
    assert _search(client, COLLECTION, document["id"], OLD_MARKER)
    assert _search(client, COLLECTION, document["id"], NEW_MARKER) == []
    status = client.get("/api/status", params={"collection": COLLECTION}).json()
    assert status["progress"]["active"] is False
    source.write_text(UPDATED_CONTENT, encoding="utf-8")
    client.post(
        f"/api/documents/{document['id']}/reindex", json={"collection": COLLECTION}
    ).raise_for_status()
    assert _search(client, COLLECTION, document["id"], NEW_MARKER)


def test_index_write_failure_rolls_back_passages_and_full_text_index(refreshable_documents):
    client, selected, source, document, _sibling = refreshable_documents
    passages = selected.document_passages(document["id"])
    source.write_text(UPDATED_CONTENT, encoding="utf-8")
    with sqlite3.connect(selected.database_path) as connection:
        connection.execute(
            "CREATE TRIGGER reject_refresh_passage BEFORE INSERT ON passages "
            f"WHEN NEW.document_id = {document['id']} AND NEW.content LIKE '%30 days%' "
            "BEGIN SELECT RAISE(ABORT, 'simulated index write failure'); END"
        )

    response = client.post(
        f"/api/documents/{document['id']}/reindex", json={"collection": COLLECTION}
    )

    assert response.status_code == 422
    assert "旧索引" in response.json()["detail"]
    assert selected.document_record(source) == document
    assert selected.document_passages(document["id"]) == passages
    assert _search(client, COLLECTION, document["id"], OLD_MARKER)
    assert _search(client, COLLECTION, document["id"], NEW_MARKER) == []
    with sqlite3.connect(selected.database_path) as connection:
        connection.execute("DROP TRIGGER reject_refresh_passage")
    retry = client.post(
        f"/api/documents/{document['id']}/reindex", json={"collection": COLLECTION}
    )
    retry.raise_for_status()
    assert retry.json()["chunks"] == 3
    assert _search(client, COLLECTION, document["id"], OLD_MARKER) == []
    assert _search(client, COLLECTION, document["id"], NEW_MARKER)
