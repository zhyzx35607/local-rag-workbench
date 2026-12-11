from fastapi.testclient import TestClient

from local_rag.storage import Collection
from local_rag.web import create_app
from rag_workbench.answer_bookmarks import create_bookmark
from rag_workbench.answer_notebook import search_bookmarks


def test_answer_notebook_searches_question_answer_source_and_notes(tmp_path):
    collection = Collection(tmp_path / "knowledge.sqlite3")
    bookmark = create_bookmark(
        collection,
        "柠檬树何时浇水？",
        "土壤表层变干后浇水。",
        [{
            "id": 987,
            "title": "果树养护指南",
            "document": "Lemon.md",
            "location": "第 3 章",
            "excerpt": "避免根部积水。",
            "url": "/source/987?collection=metadata-only",
        }],
        topic="植物养护",
        note="记住排水。",
    )

    for query in ("", "柠檬树 浇水", "柠檬树 积水", "果树养护指南", "LEMON", "第 3 章", "排水"):
        assert [item["id"] for item in search_bookmarks(collection, query)] == [
            bookmark["id"]
        ]
    for query in ("完全无关", "title", "987", "metadata-only"):
        assert search_bookmarks(collection, query) == []


def test_answer_notebook_detail_survives_restart_and_opens_source(tmp_path, monkeypatch):
    for name in (
        "LOCAL_RAG_BASE_URL", "LOCAL_RAG_MODEL", "LOCAL_RAG_API_KEY",
        "OPENAI_BASE_URL", "OPENAI_API_BASE", "OPENAI_MODEL", "OPENAI_API_KEY",
    ):
        monkeypatch.delenv(name, raising=False)

    database = tmp_path / "notebook.sqlite3"
    collection = "植物养护"
    excerpt = "柠檬树应在土壤表层变干后浇水，并避免积水。"
    with TestClient(create_app(database)) as client:
        client.post("/api/collections", json={"name": collection}).raise_for_status()
        client.post(
            f"/api/upload?filename=养护指南.md&collection={collection}&ocr=false",
            content=f"# 柠檬树养护\n\n{excerpt}\n".encode("utf-8"),
            headers={"Content-Type": "text/markdown; charset=utf-8"},
        ).raise_for_status()
        answer = client.post(
            "/api/ask", json={"question": "柠檬树何时浇水？", "collection": collection}
        )
        answer.raise_for_status()
        payload = answer.json()
        created = client.post(
            "/api/answer-bookmarks",
            json={
                "collection": collection,
                "question": "柠檬树何时浇水？",
                "answer": payload["answer"],
                "sources": payload["sources"],
                "mode": payload["mode"],
            },
        )
        created.raise_for_status()
        bookmark = created.json()["bookmark"]

    with TestClient(create_app(database)) as client:
        detail = client.get(
            f"/api/answer-bookmarks/{bookmark['id']}", params={"collection": collection}
        )
        detail.raise_for_status()
        restored = detail.json()["bookmark"]
        assert restored == bookmark
        source = client.get(restored["sources"][0]["url"])
        source.raise_for_status()
        assert excerpt in source.text
        assert client.get(
            f"/api/answer-bookmarks/{bookmark['id']}"
        ).status_code == 404
