from datetime import datetime
from urllib.parse import parse_qs, urlsplit

from fastapi.testclient import TestClient

from local_rag.web import create_app


def test_answer_bookmark_survives_restart_and_keeps_openable_sources(tmp_path, monkeypatch):
    for name in (
        "LOCAL_RAG_BASE_URL", "LOCAL_RAG_MODEL", "LOCAL_RAG_API_KEY",
        "OPENAI_BASE_URL", "OPENAI_API_BASE", "OPENAI_MODEL", "OPENAI_API_KEY",
    ):
        monkeypatch.delenv(name, raising=False)
    database = tmp_path / "collection.sqlite3"
    collection = "植物养护"
    with TestClient(create_app(database)) as client:
        client.post("/api/collections", json={"name": collection}).raise_for_status()
        excerpt = "柠檬树应在土壤表层变干后浇水，并避免积水。"
        uploaded = client.post(
            f"/api/upload?filename=养护指南.md&collection={collection}&ocr=false",
            content=f"# 柠檬树养护\n\n{excerpt}\n".encode("utf-8"),
            headers={"Content-Type": "text/markdown; charset=utf-8"},
        )
        uploaded.raise_for_status()

        question = "柠檬树何时浇水？"
        answer_response = client.post(
            "/api/ask", json={"question": question, "collection": collection}
        )
        answer_response.raise_for_status()
        answer = answer_response.json()
        assert answer["sources"]

        created = client.post(
            "/api/answer-bookmarks",
            json={
                "collection": collection,
                "question": question,
                "answer": answer["answer"],
                "sources": answer["sources"],
                "topic": "植物养护",
                "mode": answer["mode"],
                "note": "复习土壤湿度判断。",
            },
        )
        created.raise_for_status()
        bookmark = created.json()["bookmark"]
        bookmark_id = bookmark["id"]
        assert bookmark["sources"][0]["excerpt"] == excerpt
        assert bookmark["question"] == question
        assert bookmark["answer"] == answer["answer"]
        assert bookmark["collection"] == collection
        assert datetime.fromisoformat(bookmark["created_at"]).tzinfo

    with TestClient(create_app(database)) as client:
        restored = client.get("/api/answer-bookmarks", params={"collection": collection})
        restored.raise_for_status()
        assert restored.json()["bookmarks"] == [bookmark]
        assert client.get("/api/answer-bookmarks").json()["bookmarks"] == []
        assert client.delete(f"/api/answer-bookmarks/{bookmark_id}").status_code == 404

        for query in ("柠檬树", "积水", "养护指南", "柠檬树 积水"):
            searched = client.get(
                "/api/answer-bookmarks",
                params={"collection": collection, "query": query},
            )
            searched.raise_for_status()
            assert [item["id"] for item in searched.json()["bookmarks"]] == [bookmark_id]
        unmatched = client.get(
            "/api/answer-bookmarks",
            params={"collection": collection, "query": "完全无关"},
        )
        unmatched.raise_for_status()
        assert unmatched.json()["bookmarks"] == []

        source_url = bookmark["sources"][0]["url"]
        assert parse_qs(urlsplit(source_url).query)["collection"] == [collection]
        source = client.get(source_url)
        source.raise_for_status()
        assert excerpt in source.text

        edited = client.patch(
            f"/api/answer-bookmarks/{bookmark_id}?collection={collection}",
            json={"topic": "果树", "note": "确认排水通畅。"},
        )
        edited.raise_for_status()
        edited_bookmark = edited.json()["bookmark"]
        assert edited_bookmark == {
            **bookmark,
            "topic": "果树",
            "note": "确认排水通畅。",
            "updated_at": edited_bookmark["updated_at"],
        }
        assert client.get(
            "/api/answer-bookmarks", params={"collection": collection}
        ).json()["bookmarks"]

        exported = client.get(
            f"/api/answer-bookmarks/{bookmark_id}/export?collection={collection}"
        )
        exported.raise_for_status()
        markdown = exported.content.decode("utf-8")
        assert answer["answer"] in markdown
        assert "确认排水通畅。" in markdown
        assert excerpt in markdown
        exported_source_url = next(
            line.split("](<", 1)[1].split(">)", 1)[0]
            for line in markdown.splitlines()
            if "养护指南.md](<" in line
        )
        parsed_source = urlsplit(exported_source_url)
        assert parsed_source.path == urlsplit(source_url).path
        assert parse_qs(parsed_source.query) == parse_qs(urlsplit(source_url).query)
        assert client.get(exported_source_url).status_code == 200

        deleted = client.delete(f"/api/answer-bookmarks/{bookmark_id}?collection={collection}")
        deleted.raise_for_status()
        assert client.get(
            "/api/answer-bookmarks", params={"collection": collection}
        ).json()["bookmarks"] == []

    with TestClient(create_app(database)) as client:
        assert client.get(
            "/api/answer-bookmarks", params={"collection": collection, "query": question}
        ).json()["bookmarks"] == []
        assert client.get(
            f"/api/answer-bookmarks/{bookmark_id}", params={"collection": collection}
        ).status_code == 404
        source = client.get(source_url)
        source.raise_for_status()
        assert excerpt in source.text
