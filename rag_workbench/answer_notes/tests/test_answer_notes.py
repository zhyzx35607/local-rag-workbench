from local_rag.answer import answer_question
from local_rag.ingest import import_path
from local_rag.storage import Collection
from rag_workbench.answer_notes import create_note, get_note, list_notes, render_note_markdown, update_note


def test_selected_answer_citation_survives_edit_restart_search_and_export(tmp_path):
    source_path = tmp_path / "柠檬树养护.md"
    excerpt = "柠檬树应在土壤表层变干后浇水，并避免积水。"
    source_path.write_text(f"# 柠檬树养护\n\n{excerpt}\n", encoding="utf-8")
    database_path = tmp_path / "knowledge.sqlite3"
    collection = Collection(database_path)
    import_path(collection, source_path)

    question = "柠檬树何时浇水？"
    answer = answer_question(collection, question)
    selected_source = {
        **answer["sources"][0],
        "citation_index": 1,
        "selected_excerpt": "土壤表层变干后浇水",
    }
    note = create_note(
        collection, question, str(answer["answer"]), [selected_source],
        title="浇水结论", mode=str(answer["mode"]),
    )
    edited = update_note(collection, note["id"], title="柠檬树浇水方法")
    assert edited["question"] == question
    assert edited["answer"] == answer["answer"]
    assert edited["sources"] == [selected_source]

    restored_collection = Collection(database_path)
    restored = get_note(restored_collection, note["id"])
    assert restored == edited
    assert [item["id"] for item in list_notes(restored_collection, "浇水方法 土壤表层变干")] == [note["id"]]
    assert list_notes(restored_collection, "完全无关") == []

    markdown = render_note_markdown(restored, "https://workbench.example")
    assert "# 柠檬树浇水方法" in markdown
    assert question in markdown
    assert answer["answer"] in markdown
    assert "> 土壤表层变干后浇水" in markdown
    assert source_path.name in markdown
    assert selected_source["location"] in markdown
    assert f"https://workbench.example{selected_source['url']}" in markdown
    assert "原文片段编号：**" in markdown


def test_answer_note_api_saves_searches_reopens_and_exports_source(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    from local_rag.web import create_app

    for name in (
        "LOCAL_RAG_BASE_URL", "LOCAL_RAG_MODEL", "LOCAL_RAG_API_KEY",
        "OPENAI_BASE_URL", "OPENAI_API_BASE", "OPENAI_MODEL", "OPENAI_API_KEY",
    ):
        monkeypatch.delenv(name, raising=False)

    database_path = tmp_path / "workbench.sqlite3"
    collection = "家庭园艺"
    question = "柠檬树应该何时浇水？"
    excerpt = "柠檬树应在土壤表层变干后浇水，并避免积水。"
    with TestClient(create_app(database_path)) as client:
        client.post("/api/collections", json={"name": collection}).raise_for_status()
        uploaded = client.post(
            f"/api/upload?filename=柠檬树指南.md&collection={collection}&ocr=false",
            content=f"# 柠檬树指南\n\n{excerpt}\n".encode("utf-8"),
            headers={"Content-Type": "text/markdown; charset=utf-8"},
        )
        uploaded.raise_for_status()
        answer_response = client.post(
            "/api/ask", json={"question": question, "collection": collection}
        )
        answer_response.raise_for_status()
        answer = answer_response.json()
        selected = {
            **answer["sources"][0],
            "citation_index": 1,
            "selected_excerpt": "土壤表层变干后浇水",
        }
        duplicate_citations = client.post(
            "/api/answer-notes",
            json={
                "collection": collection,
                "question": question,
                "answer": answer["answer"],
                "sources": [selected, selected],
            },
        )
        assert duplicate_citations.status_code == 400
        assert "不能重复" in duplicate_citations.json()["detail"]

        created_response = client.post(
            "/api/answer-notes",
            json={
                "collection": collection,
                "title": "园艺记录",
                "question": question,
                "answer": answer["answer"],
                "mode": answer["mode"],
                "sources": [selected],
            },
        )
        created_response.raise_for_status()
        note = created_response.json()["note"]
        assert note["sources"][0]["selected_excerpt"] == selected["selected_excerpt"]
        note_id = note["id"]

    with TestClient(create_app(database_path)) as client:
        search = client.get(
            "/api/answer-notes", params={"collection": collection, "query": "园艺记录 土壤表层变干"}
        )
        search.raise_for_status()
        assert [item["id"] for item in search.json()["notes"]] == [note_id]
        assert client.get(f"/api/answer-notes/{note_id}").status_code == 404

        detail = client.get(
            f"/api/answer-notes/{note_id}", params={"collection": collection}
        )
        detail.raise_for_status()
        restored = detail.json()["note"]
        assert restored == note
        source = client.get(restored["sources"][0]["url"])
        source.raise_for_status()
        assert f"<mark id='selection-highlight'>{selected['selected_excerpt']}</mark>" in source.text
        assert excerpt in source.text.replace("<mark id='selection-highlight'>", "").replace("</mark>", "")

        updated_response = client.patch(
            f"/api/answer-notes/{note_id}?collection={collection}",
            json={"title": "柠檬树浇水结论"},
        )
        updated_response.raise_for_status()
        updated = updated_response.json()["note"]
        assert updated["title"] == "柠檬树浇水结论"
        assert updated["sources"] == restored["sources"]

        exported = client.get(
            f"/api/answer-notes/{note_id}/export", params={"collection": collection}
        )
        exported.raise_for_status()
        markdown = exported.content.decode("utf-8")
        assert "# 柠檬树浇水结论" in markdown
        assert question in markdown
        assert answer["answer"] in markdown
        assert "> 土壤表层变干后浇水" in markdown
        assert "柠檬树指南.md" in markdown
        assert restored["sources"][0]["location"] in markdown
        assert client.get(restored["sources"][0]["url"]).status_code == 200

        changed_upload = client.post(
            f"/api/upload?filename=柠檬树指南.md&collection={collection}&ocr=false",
            content=f"# 柠檬树指南\n\n{excerpt}更新后新增的养护说明。\n".encode("utf-8"),
            headers={"Content-Type": "text/markdown; charset=utf-8"},
        )
        changed_upload.raise_for_status()
        stale_source = client.get(restored["sources"][0]["url"])
        assert stale_source.status_code == 410
        assert "原文已更新" in stale_source.text
