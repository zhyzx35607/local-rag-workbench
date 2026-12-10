from fastapi.testclient import TestClient

from local_rag.web import create_app


def test_chat_pin_snapshots_answer_sources_and_can_be_removed_without_losing_source(tmp_path, monkeypatch):
    for name in (
        "LOCAL_RAG_BASE_URL", "LOCAL_RAG_MODEL", "LOCAL_RAG_API_KEY",
        "OPENAI_BASE_URL", "OPENAI_API_BASE", "OPENAI_MODEL", "OPENAI_API_KEY",
    ):
        monkeypatch.delenv(name, raising=False)

    with TestClient(create_app(tmp_path / "collection.sqlite3")) as client:
        excerpt = "未拆封商品自购买之日起 30 天内可申请退款。"
        uploaded = client.post(
            "/api/upload?filename=退款须知.md&collection=default&ocr=false",
            content=f"# 退款规则\n\n{excerpt}\n".encode(),
            headers={"Content-Type": "text/markdown; charset=utf-8"},
        )
        uploaded.raise_for_status()

        question = "未拆封商品多少天内可以申请退款？"
        answer_response = client.post(
            "/api/ask", json={"question": question, "collection": "default"}
        )
        answer_response.raise_for_status()
        answer = answer_response.json()
        assert answer["sources"]

        created = client.post(
            "/api/chat-pins",
            json={
                "collection": "default",
                "question": question,
                "answer": answer["answer"],
                "mode": answer["mode"],
                "sources": answer["sources"],
            },
        )
        created.raise_for_status()
        pin = created.json()["pin"]
        assert pin["question"] == question
        assert pin["answer"] == answer["answer"]
        assert pin["sources"][0]["excerpt"] == excerpt

        listed = client.get("/api/chat-pins?collection=default")
        listed.raise_for_status()
        assert listed.json()["pins"] == [pin]
        source_response = client.get(pin["sources"][0]["url"])
        source_response.raise_for_status()
        assert excerpt in source_response.text

        removed = client.delete(f"/api/chat-pins/{pin['id']}?collection=default")
        removed.raise_for_status()
        assert client.get("/api/chat-pins?collection=default").json()["pins"] == []
        assert client.get(pin["sources"][0]["url"]).status_code == 200


def test_chat_pins_are_isolated_by_collection(tmp_path):
    from local_rag.storage import Collection
    from rag_workbench.chat_pins import create_pin, delete_pin, list_pins

    database = tmp_path / "collection.sqlite3"
    default = Collection(database)
    default.create_collection("other")
    other = default.for_collection("other")
    pin = create_pin(default, "问题", "回答", [], mode="local")

    assert [item["id"] for item in list_pins(default)] == [pin["id"]]
    assert list_pins(other) == []
    assert not delete_pin(other, pin["id"])
    assert [item["id"] for item in list_pins(default)] == [pin["id"]]
