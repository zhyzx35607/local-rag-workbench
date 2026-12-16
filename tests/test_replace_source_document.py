from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from local_rag.web import create_app


@pytest.fixture
def replaceable_documents(tmp_path, monkeypatch):
    for name in (
        "LOCAL_RAG_BASE_URL", "LOCAL_RAG_MODEL", "LOCAL_RAG_API_KEY",
        "OPENAI_BASE_URL", "OPENAI_API_BASE", "OPENAI_MODEL", "OPENAI_API_KEY",
    ):
        monkeypatch.delenv(name, raising=False)

    collection = "维修资料"
    original_marker = "ORBITOLD7391"
    replacement_marker = "ORBITNEW4826"
    sibling_marker = "NEIGHBOR5842"
    original_content = f"# 控制器手册\n\n设备检修代号为 {original_marker}。\n"
    sibling_content = f"# 锅炉手册\n\n独立检修代号为 {sibling_marker}。\n"

    with TestClient(create_app(tmp_path / "knowledge.sqlite3")) as client:
        client.post("/api/collections", json={"name": collection}).raise_for_status()
        for filename, content in (
            ("控制器手册.md", original_content),
            ("锅炉手册.md", sibling_content),
        ):
            client.post(
                "/api/upload",
                params={"filename": filename, "collection": collection, "ocr": "false"},
                content=content.encode("utf-8"),
            ).raise_for_status()

        documents = client.get("/api/documents", params={"collection": collection})
        documents.raise_for_status()
        by_title = {document["title"]: document for document in documents.json()["documents"]}
        yield (
            client,
            collection,
            by_title["控制器手册.md"],
            by_title["锅炉手册.md"],
            original_content,
            original_marker,
            replacement_marker,
            sibling_marker,
        )


def _search_document(client, collection, document_id, query):
    response = client.get(
        "/api/search",
        params={
            "collection": collection,
            "q": query,
            "document_ids": document_id,
        },
    )
    response.raise_for_status()
    return response.json()["results"]


def _replace_document(client, collection, document_id, filename, content):
    return client.post(
        f"/api/documents/{document_id}/replace",
        params={"collection": collection},
        files={"file": (filename, content, "text/markdown")},
    )


def test_replacement_preserves_document_selection_and_other_indexed_documents(
    replaceable_documents,
):
    (
        client,
        collection,
        document,
        sibling,
        _original_content,
        original_marker,
        replacement_marker,
        sibling_marker,
    ) = replaceable_documents
    replacement_content = (
        f"# 控制器手册修订版\n\n设备检修代号更新为 {replacement_marker}。\n"
    )
    tagged = client.patch(
        f"/api/documents/{document['id']}/tags",
        params={"collection": collection},
        json={"tags": ["控制器", "检修"]},
    )
    tagged.raise_for_status()

    replaced = _replace_document(
        client, collection, document["id"], "控制器手册修订版.md", replacement_content.encode()
    )
    replaced.raise_for_status()

    documents = client.get("/api/documents", params={"collection": collection}).json()["documents"]
    documents_by_id = {item["id"]: item for item in documents}
    assert document["id"] in documents_by_id
    assert sibling["id"] in documents_by_id
    assert len(documents) == 2
    assert documents_by_id[document["id"]]["tags"] == ["控制器", "检修"]

    current_results = _search_document(
        client, collection, document["id"], replacement_marker
    )
    assert current_results
    assert {item["document_id"] for item in current_results} == {document["id"]}
    assert any(replacement_marker in item["excerpt"] for item in current_results)
    assert _search_document(client, collection, document["id"], original_marker) == []

    sibling_results = _search_document(client, collection, sibling["id"], sibling_marker)
    assert sibling_results
    assert {item["document_id"] for item in sibling_results} == {sibling["id"]}
    assert any(sibling_marker in item["excerpt"] for item in sibling_results)

    selected_answer = client.post(
        "/api/ask",
        json={
            "question": "控制器手册中更新后的检修代号是什么？",
            "collection": collection,
            "document_ids": [document["id"]],
        },
    )
    selected_answer.raise_for_status()
    answer = selected_answer.json()
    assert answer["source_scope"]["document_ids"] == [document["id"]]
    assert answer["sources"]
    assert {source["document_id"] for source in answer["sources"]} == {document["id"]}


def test_replacement_keeps_published_answer_and_citation_snapshot_unchanged(
    replaceable_documents,
):
    (
        client,
        collection,
        document,
        _sibling,
        _original_content,
        original_marker,
        replacement_marker,
        _sibling_marker,
    ) = replaceable_documents
    question = "控制器手册中的设备检修代号是什么？"
    answer_response = client.post(
        "/api/ask",
        json={
            "question": question,
            "collection": collection,
            "document_ids": [document["id"]],
        },
    )
    answer_response.raise_for_status()
    answer = answer_response.json()
    assert answer["sources"]
    assert any(original_marker in source["excerpt"] for source in answer["sources"])

    published = client.post(
        "/api/answer-shares",
        json={"question": question, "collection": collection, **answer},
    )
    published.raise_for_status()
    share = published.json()["share"]
    original_answer = answer["answer"]

    replaced = _replace_document(
        client,
        collection,
        document["id"],
        "控制器手册修订版.md",
        f"# 控制器手册修订版\n\n设备检修代号更新为 {replacement_marker}。\n".encode(),
    )
    replaced.raise_for_status()

    snapshot = client.get(share["url"])
    snapshot.raise_for_status()
    assert original_answer in snapshot.text
    assert original_marker in snapshot.text
    assert replacement_marker not in snapshot.text
    assert original_marker in share["sources"][0]["excerpt"]


def test_failed_replacement_leaves_existing_file_and_index_searchable(replaceable_documents):
    (
        client,
        collection,
        document,
        _sibling,
        original_content,
        original_marker,
        _replacement_marker,
        _sibling_marker,
    ) = replaceable_documents

    failed = _replace_document(
        client,
        collection,
        document["id"],
        "空白手册.md",
        b" \n\t\n",
    )
    assert failed.status_code == 422

    source_path = Path(document["path"])
    assert source_path.read_text(encoding="utf-8") == original_content

    old_results = _search_document(client, collection, document["id"], original_marker)
    assert old_results
    assert any(original_marker in item["excerpt"] for item in old_results)


def test_replacement_rejects_unknown_document_id(replaceable_documents):
    client, collection, *_ = replaceable_documents

    response = _replace_document(
        client, collection, 999999, "replacement.md", b"# New content\n"
    )

    assert response.status_code == 404


def test_failed_restore_keeps_backup_for_recovery(replaceable_documents, monkeypatch):
    import local_rag.web as web

    (
        client,
        collection,
        document,
        _sibling,
        original_content,
        _original_marker,
        _replacement_marker,
        _sibling_marker,
    ) = replaceable_documents
    real_replace = web.os.replace

    def fail_backup_restore(source, target):
        if str(source).endswith(".bak"):
            raise OSError("simulated backup restore failure")
        real_replace(source, target)

    monkeypatch.setattr(web.os, "replace", fail_backup_restore)
    with pytest.raises(OSError, match="simulated backup restore failure"):
        _replace_document(client, collection, document["id"], "empty.md", b" \n")

    source_path = Path(document["path"])
    backups = list(source_path.parent.glob(f".{source_path.name}.*.bak"))
    assert len(backups) == 1
    assert backups[0].read_text(encoding="utf-8") == original_content

    monkeypatch.setattr(web.os, "replace", real_replace)
    real_replace(backups[0], source_path)
