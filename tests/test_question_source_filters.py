import pytest
from fastapi.testclient import TestClient

from local_rag.web import create_app
from rag_workbench.question_source_filters import resolve_document_scope


@pytest.fixture
def scoped_documents(tmp_path, monkeypatch):
    for name in (
        "LOCAL_RAG_BASE_URL", "LOCAL_RAG_MODEL", "LOCAL_RAG_API_KEY",
        "OPENAI_BASE_URL", "OPENAI_API_BASE", "OPENAI_MODEL", "OPENAI_API_KEY",
    ):
        monkeypatch.delenv(name, raising=False)
    with TestClient(create_app(tmp_path / "knowledge.sqlite3")) as client:
        for filename, content in (
            ("差旅制度旧版.md", "差旅住宿每日报销上限为 300 元。"),
            ("差旅制度新版.md", "差旅住宿每日报销上限为 500 元。"),
            ("盆栽养护.md", "盆栽浇灌遵循干透浇透原则。"),
        ):
            client.post(
                "/api/upload", params={"filename": filename, "ocr": "false"},
                content=content.encode("utf-8"),
            ).raise_for_status()
        documents = client.get("/api/documents").json()["documents"]
        yield client, {document["title"]: document for document in documents}


def test_scope_resolution_preserves_all_empty_and_deduplicated_selection(scoped_documents):
    client, documents = scoped_documents
    collection = client.app.state.collection
    old_id = documents["差旅制度旧版.md"]["id"]
    new_id = documents["差旅制度新版.md"]["id"]
    scope = resolve_document_scope(collection, [new_id, new_id, old_id])
    assert scope == {
        "mode": "selected", "document_ids": [new_id, old_id],
        "documents": [
            {"id": new_id, "title": "差旅制度新版.md"},
            {"id": old_id, "title": "差旅制度旧版.md"},
        ],
        "document_count": 2,
    }
    assert resolve_document_scope(collection, None)["document_count"] == 3
    assert resolve_document_scope(collection, []) == {
        "mode": "selected", "document_ids": [], "documents": [], "document_count": 0,
    }
    for invalid in ([True], ["1"], [0], [-1], [999999]):
        with pytest.raises(ValueError):
            resolve_document_scope(collection, invalid)


def test_switching_document_scope_filters_search_answers_and_citations(scoped_documents):
    client, documents = scoped_documents
    question = "差旅住宿报销上限是多少？"
    for title, amount, other_amount in (
        ("差旅制度新版.md", "500", "300"),
        ("差旅制度旧版.md", "300", "500"),
    ):
        document_id = documents[title]["id"]
        search = client.get(
            "/api/search",
            params=[("q", "差旅住宿报销上限"), ("document_ids", document_id)],
        )
        search.raise_for_status()
        assert {item["title"] for item in search.json()["results"]} == {title}
        assert search.json()["source_scope"]["document_ids"] == [document_id]
        response = client.post(
            "/api/ask", json={"question": question, "document_ids": [document_id]},
        )
        response.raise_for_status()
        answer = response.json()
        assert amount in answer["answer"] and other_amount not in answer["answer"]
        assert {source["title"] for source in answer["sources"]} == {title}
        assert answer["source_scope"]["document_ids"] == [document_id]
        for source in answer["sources"]:
            assert amount in source["excerpt"] and other_amount not in source["excerpt"]
            reader = client.get(source["url"])
            reader.raise_for_status()
            assert amount in reader.text
        for endpoint in ("/api/answer-export", "/api/citations-export"):
            exported = client.post(endpoint, json={"question": question, **answer})
            exported.raise_for_status()
            markdown = exported.content.decode("utf-8")
            assert title in markdown
            assert amount in markdown and other_amount not in markdown
            assert all(other_title not in markdown for other_title in documents if other_title != title)
            for source in answer["sources"]:
                assert f"http://testserver{source['url']}" in markdown


def test_selected_document_is_filtered_before_search_limit(scoped_documents):
    client, documents = scoped_documents
    collection = client.app.state.collection
    selected_id = documents["差旅制度新版.md"]["id"]
    for index in range(3):
        response = client.post(
            "/api/upload",
            params={"filename": f"other-travel-{index}.md", "ocr": "false"},
            content=("差旅住宿报销上限 " * 30).encode("utf-8"),
        )
        response.raise_for_status()

    assert collection.search("差旅住宿报销上限", limit=1)[0].document_id != selected_id
    selected_hits = collection.search(
        "差旅住宿报销上限", limit=1, document_ids=[selected_id],
    )
    assert selected_hits
    assert selected_hits[0].document_id == selected_id


def test_legacy_all_scope_and_empty_or_unrelated_selection_do_not_fall_back(scoped_documents):
    client, documents = scoped_documents
    question = "差旅住宿报销上限是多少？"
    for response in (
        client.get("/api/search", params={"q": question}),
        client.post("/api/ask", json={"question": question}),
    ):
        response.raise_for_status()
        payload = response.json()
        assert payload["source_scope"]["mode"] == "all"
        assert payload["source_scope"]["document_ids"] is None
        assert payload["source_scope"]["document_count"] == 3
        assert {item["title"] for item in payload.get("results", payload.get("sources", []))} == {
            "差旅制度新版.md", "差旅制度旧版.md",
        }
    selected_ids = [documents[title]["id"] for title in ("差旅制度新版.md", "差旅制度旧版.md")]
    combined = client.get(
        "/api/search",
        params=[("q", question), ("document_ids", selected_ids[0]), ("document_ids", selected_ids[1])],
    )
    combined.raise_for_status()
    assert combined.json()["source_scope"]["document_ids"] == selected_ids
    assert len(combined.json()["results"]) == 2
    unrelated_id = documents["盆栽养护.md"]["id"]
    for document_ids in ([], [unrelated_id]):
        response = client.post(
            "/api/ask", json={"question": question, "document_ids": document_ids},
        )
        response.raise_for_status()
        answer = response.json()
        assert answer["sources"] == []
        assert "选定资料范围内未找到匹配内容" in answer["answer"]
        assert answer["source_scope"]["document_ids"] == document_ids
        for endpoint in ("/api/answer-export", "/api/citations-export"):
            exported = client.post(endpoint, json={"question": question, **answer})
            exported.raise_for_status()
            markdown = exported.content.decode("utf-8")
            assert "本条回答未附原文出处。" in markdown
            assert all(title not in markdown for title in documents)
            assert "[1]" not in markdown and "/source/" not in markdown
    search = client.get("/api/search", params={"q": question, "document_ids": unrelated_id})
    search.raise_for_status()
    assert search.json()["results"] == []


def test_invalid_cross_collection_ids_and_out_of_scope_selection_are_rejected(scoped_documents):
    client, documents = scoped_documents
    client.post("/api/collections", json={"name": "其他项目"}).raise_for_status()
    client.post(
        "/api/upload", params={"filename": "其他制度.md", "collection": "其他项目", "ocr": "false"},
        content="差旅住宿每日报销上限为 900 元。".encode("utf-8"),
    ).raise_for_status()
    foreign_id = client.get(
        "/api/documents", params={"collection": "其他项目"},
    ).json()["documents"][0]["id"]
    for invalid in ([foreign_id], [999999], [0], [-1], [True], ["1"]):
        response = client.post("/api/ask", json={"question": "差旅住宿上限？", "document_ids": invalid})
        assert response.status_code in (400, 422)
    for invalid in (foreign_id, 999999, 0):
        assert client.get(
            "/api/search", params={"q": "差旅住宿", "document_ids": invalid},
        ).status_code == 400
    old_passage = client.app.state.collection.document_passages(documents["差旅制度旧版.md"]["id"])[0]
    response = client.post(
        "/api/ask",
        json={
            "question": "解释这段。", "document_ids": [documents["差旅制度新版.md"]["id"]],
            "selected_text": old_passage.content, "selected_passage_id": old_passage.id,
        },
    )
    assert response.status_code == 400
    assert "本次资料范围" in response.json()["detail"]
