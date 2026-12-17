from fastapi.testclient import TestClient

from local_rag.web import create_app


def test_missing_cited_source_shows_html_404_without_losing_saved_answer(tmp_path, monkeypatch):
    for name in (
        "LOCAL_RAG_BASE_URL",
        "LOCAL_RAG_MODEL",
        "LOCAL_RAG_API_KEY",
        "OPENAI_BASE_URL",
        "OPENAI_API_BASE",
        "OPENAI_MODEL",
        "OPENAI_API_KEY",
    ):
        monkeypatch.delenv(name, raising=False)

    app = create_app(tmp_path / "knowledge.sqlite3")
    with TestClient(app) as client:
        uploaded = client.post(
            "/api/upload?filename=watering.md&ocr=false",
            content="# Watering\n\nWater tomatoes in the morning.\n",
            headers={"Content-Type": "text/markdown; charset=utf-8"},
        )
        uploaded.raise_for_status()
        answer_response = client.post(
            "/api/ask", json={"question": "When should I water tomatoes?"}
        )
        answer_response.raise_for_status()
        answer = answer_response.json()
        source = answer["sources"][0]

        bookmark_response = client.post(
            "/api/answer-bookmarks",
            json={
                "question": "When should I water tomatoes?",
                "answer": answer["answer"],
                "collection": "default",
                "mode": answer["mode"],
                "sources": answer["sources"],
            },
        )
        bookmark_response.raise_for_status()
        bookmark = bookmark_response.json()["bookmark"]

        changed = client.post(
            "/api/upload?filename=watering.md&ocr=false",
            content=(
                "# Watering\n\nWater tomatoes in the morning, before the soil dries.\n"
            ),
            headers={"Content-Type": "text/markdown; charset=utf-8"},
        )
        changed.raise_for_status()
        changed_source = client.get(
            source["url"], params={"content_sha256": source["content_sha256"]}
        )
        changed_answer = client.get(f"/api/answer-bookmarks/{bookmark['id']}")
        assert changed_source.status_code == 410
        assert "原文已更新" in changed_source.text
        assert 'href="/?collection=default"' in changed_source.text
        assert changed_answer.json()["bookmark"]["answer"] == answer["answer"]

        removed = client.delete("/api/documents", params={"path": source["file"]})
        removed.raise_for_status()

        opened_source = client.get(
            source["url"], params={"content_sha256": source["content_sha256"]}
        )
        restored_answer = client.get(f"/api/answer-bookmarks/{bookmark['id']}")

    assert opened_source.status_code == 404
    assert "text/html" in opened_source.headers["content-type"]
    assert "找不到这条引用对应的原文片段" in opened_source.text
    assert restored_answer.status_code == 200
    assert restored_answer.json()["bookmark"]["answer"] == answer["answer"]
