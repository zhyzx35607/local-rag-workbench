from pathlib import Path

from fastapi.testclient import TestClient

from local_rag.web import create_app


SAMPLE = Path(__file__).resolve().parents[1] / "examples/docs/refund-policy.md"


def test_ask_with_selected_source_context_and_citations(tmp_path, monkeypatch):
    # Keep the smoke test deterministic even when a model endpoint is configured.
    for name in (
        "LOCAL_RAG_BASE_URL",
        "OPENAI_BASE_URL",
        "OPENAI_API_BASE",
        "LOCAL_RAG_API_KEY",
        "OPENAI_API_KEY",
    ):
        monkeypatch.delenv(name, raising=False)
    client = TestClient(create_app(tmp_path / "collection.sqlite3"))
    client.post(
        "/api/upload?filename=refund-policy.md&ocr=false", content=SAMPLE.read_bytes()
    ).raise_for_status()
    document = client.get("/api/documents").json()["documents"][0]
    passage = client.app.state.collection.passage(document["source_id"])
    selected_text = "Unused items may be returned for a full refund within 30 days of purchase."
    assert selected_text in passage.content

    response = client.post(
        "/api/ask",
        json={
            "question": "What is the return window for unused items?",
            "selected_text": selected_text,
            "selected_passage_id": passage.id,
        },
    )
    response.raise_for_status()
    answer = response.json()

    assert answer["selection"] == {
        "text": selected_text,
        "passage_id": passage.id,
        "source_url": f"/source/{passage.id}#annotation-source-text",
    }
    assert "30 days" in answer["answer"]
    assert answer["sources"]
    assert answer["sources"][0]["id"] == passage.id
    assert answer["sources"][0]["url"].startswith(f"/source/{passage.id}")
    assert "annotation-source-text" in client.get(answer["selection"]["source_url"]).text

    ordinary_answer = client.post(
        "/api/ask", json={"question": "When can damaged items be replaced?"}
    )
    ordinary_answer.raise_for_status()
    assert "selection" not in ordinary_answer.json()
    assert "90 days" in ordinary_answer.json()["answer"]

    client.post("/api/collections", json={"name": "other"}).raise_for_status()
    cross_collection_selection = client.post(
        "/api/ask",
        json={
            "collection": "other",
            "question": "What is the return window?",
            "selected_text": selected_text,
            "selected_passage_id": passage.id,
        },
    )
    assert cross_collection_selection.status_code == 400

    wrong_passage = client.post(
        "/api/ask",
        json={
            "question": "Explain this.",
            "selected_text": selected_text,
            "selected_passage_id": passage.id + 10000,
        },
    )
    assert wrong_passage.status_code == 400

    wrong_text = client.post(
        "/api/ask",
        json={
            "question": "Explain this.",
            "selected_text": "Text from another document.",
            "selected_passage_id": passage.id,
        },
    )
    assert wrong_text.status_code == 400
