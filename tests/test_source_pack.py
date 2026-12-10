from fastapi.testclient import TestClient

from local_rag.web import create_app


def test_source_pack_exports_selected_real_sources_and_rejects_stale_answers(
    tmp_path, monkeypatch
):
    monkeypatch.setattr("local_rag.answer.generation_config", lambda: None)
    client = TestClient(create_app(tmp_path / "collection.sqlite3"))
    documents = {
        "watering-time.md": (
            "# 浇水时间\n\n番茄浇水应在日出前进行，减少水分蒸发。"
            "这个时间安排适合夏季菜园。"
        ),
        "watering-method.md": (
            "# 浇水方法\n\n番茄浇水应沿根区缓慢浇透，让水分到达下层土壤。"
            "这种方法适合夏季菜园。"
        ),
        "leaf-care.md": (
            "# 叶片养护\n\n番茄浇水时应保持叶片干燥，降低真菌病害风险。"
            "这项做法适合夏季菜园。"
        ),
    }
    upload_headers = {"Content-Type": "text/markdown; charset=utf-8"}
    for filename, content in documents.items():
        response = client.post(
            f"/api/upload?filename={filename}&collection=default&ocr=false",
            content=content.encode("utf-8"),
            headers=upload_headers,
        )
        response.raise_for_status()

    question = "番茄浇水应注意哪些方面？"
    answer_response = client.post("/api/ask", json={"question": question})
    answer_response.raise_for_status()
    answer = answer_response.json()
    assert len(answer["sources"]) >= 3
    selected_sources = answer["sources"][:3]
    assert len({source["title"] for source in selected_sources}) == 3

    payload = {
        "question": question,
        "collection": "default",
        "answer": "日出前浇水并保持叶片干燥。[1][3]",
        "mode": "llm",
        # Keep the complete original result so the API can verify every citation.
        "sources": answer["sources"],
        "source_numbers": [1, 3],
    }
    export_response = client.post("/api/source-pack", json=payload)
    export_response.raise_for_status()
    markdown = export_response.content.decode("utf-8")
    assert "# 回答引用资料包" in markdown
    assert question in markdown
    assert payload["answer"] in markdown

    for citation_number in (1, 3):
        source = selected_sources[citation_number - 1]
        assert f"[{citation_number}]" in markdown
        assert source["title"] in markdown
        assert source["location"] in markdown
        assert source["excerpt"] in markdown
        assert f"http://testserver/source/{source['id']}" in markdown

    omitted_source = selected_sources[1]
    assert omitted_source["title"] not in markdown
    assert omitted_source["excerpt"] not in markdown

    # Updating a source invalidates the saved answer, even when a subset was selected.
    changed_content = "# 新的浇水时间\n\n新版番茄浇水政策已改为周一晚上。"
    client.post(
        "/api/upload?filename=watering-time.md&collection=default&ocr=false",
        content=changed_content.encode("utf-8"),
        headers=upload_headers,
    ).raise_for_status()
    stale_response = client.post("/api/source-pack", json=payload)
    assert stale_response.status_code == 400
    assert "回答出处" in stale_response.json()["detail"]
