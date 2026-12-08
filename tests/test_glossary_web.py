from fastapi.testclient import TestClient

from local_rag.web import create_app


def test_glossary_web_flow_uploads_edits_reopens_links_and_exports(tmp_path):
    app = create_app(tmp_path / "collection.sqlite3")
    client = TestClient(app)
    client.post("/api/collections", json={"name": "术语资料"}).raise_for_status()
    source_text = (
        "Retrieval-Augmented Generation (RAG) combines a retriever with a language model.\n"
        "RAG is defined as a method that retrieves source passages before generation.\n"
        "向量索引是指把文档片段映射到可搜索向量的结构。\n"
        "重排器（Reranker）根据相关度重新排列候选片段。"
    )
    uploaded = client.post(
        "/api/upload?filename=检索说明.md&collection=术语资料&ocr=false",
        content=source_text.encode("utf-8"),
        headers={"Content-Type": "text/markdown; charset=utf-8"},
    )
    uploaded.raise_for_status()
    document_id = client.get("/api/documents?collection=%E6%9C%AF%E8%AF%AD%E8%B5%84%E6%96%99").json()["documents"][0]["id"]

    candidates_response = client.post(
        "/api/glossaries/candidates",
        json={"collection": "术语资料", "documents": [document_id]},
    )
    candidates_response.raise_for_status()
    candidates = candidates_response.json()["candidates"]
    assert candidates
    selected = [
        entry for entry in candidates
        if entry["term"] in {"RAG", "向量索引", "重排器"}
    ]
    assert {entry["term"] for entry in selected} == {"RAG", "向量索引", "重排器"}
    glossary = client.post(
        "/api/glossaries",
        json={"collection": "术语资料", "title": "检索术语", "entries": selected},
    ).json()

    rag = next(entry for entry in glossary["entries"] if entry["term"] == "RAG")
    updated = client.patch(
        f"/api/glossaries/{glossary['id']}/entries/{rag['id']}",
        json={
            "collection": "术语资料",
            "explanation": "用户整理的检索增强生成方法。",
        },
    )
    updated.raise_for_status()
    reopened = client.get(
        f"/api/glossaries/{glossary['id']}?collection=%E6%9C%AF%E8%AF%AD%E8%B5%84%E6%96%99"
    ).json()
    saved_rag = next(entry for entry in reopened["entries"] if entry["term"] == "RAG")
    assert saved_rag["explanation"] == "用户整理的检索增强生成方法。"
    assert saved_rag["explanation_origin"] == "user_added"

    for entry in reopened["entries"]:
        source = entry["sources"][0]
        page = client.get(source["url"])
        page.raise_for_status()
        assert source["excerpt"] in page.text
        assert source["location"] in page.text

    markdown = client.get(
        f"/api/glossaries/{glossary['id']}/export?format=markdown&collection=%E6%9C%AF%E8%AF%AD%E8%B5%84%E6%96%99"
    )
    csv_export = client.get(
        f"/api/glossaries/{glossary['id']}/export?format=csv&collection=%E6%9C%AF%E8%AF%AD%E8%B5%84%E6%96%99"
    )
    assert "用户整理的检索增强生成方法。" in markdown.text
    assert "用户补充" in markdown.text
    assert "检索说明.md" in markdown.text
    assert "用户整理的检索增强生成方法。" in csv_export.content.decode("utf-8-sig")


def test_glossary_web_supports_search_manual_entry_and_duplicate_merge(tmp_path):
    client = TestClient(create_app(tmp_path / "collection.sqlite3"))
    created = client.post(
        "/api/glossaries",
        json={"title": "手动术语", "entries": [{"term": "向量索引"}]},
    ).json()
    original = created["entries"][0]
    manual = client.post(
        f"/api/glossaries/{created['id']}/entries",
        json={
            "term": "Vector Index",
            "aliases": ["向量索引"],
            "explanation": "手动补充",
            "explanation_origin": "model_generated",
        },
    )
    manual.raise_for_status()
    duplicate = manual.json()
    assert duplicate["explanation_origin"] == "user_added"

    empty = client.post(
        f"/api/glossaries/{created['id']}/entries",
        json={"term": "BM25", "explanation_origin": "model_generated"},
    )
    empty.raise_for_status()
    assert empty.json()["explanation_origin"] == ""

    search = client.get(f"/api/glossaries/{created['id']}/entries?query=向量索引")
    search.raise_for_status()
    assert len(search.json()["entries"]) == 2

    merged = client.post(
        f"/api/glossaries/{created['id']}/merge",
        json={"target_id": original["id"], "source_ids": [duplicate["id"]]},
    )
    merged.raise_for_status()
    assert "Vector Index" in merged.json()["aliases"]
