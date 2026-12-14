from pathlib import Path

import pytest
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
    selected_start = passage.content.index(selected_text)
    selected_end = selected_start + len(selected_text)

    response = client.post(
        "/api/ask",
        json={
            "question": "What is the return window for unused items?",
            "selected_text": selected_text,
            "selected_passage_id": passage.id,
            "selected_start_offset": selected_start,
            "selected_end_offset": selected_end,
        },
    )
    response.raise_for_status()
    answer = response.json()

    assert answer["selection"]["text"] == selected_text
    assert answer["selection"]["passage_id"] == passage.id
    assert answer["selection"]["start_offset"] == selected_start
    assert answer["selection"]["end_offset"] == selected_end
    assert answer["selection"]["source_url"] == (
        f"/source/{passage.id}?selection_start={selected_start}"
        f"&selection_end={selected_end}#selection-highlight"
    )
    assert "30 days" in answer["answer"]
    assert answer["sources"]
    assert answer["sources"][0]["id"] == passage.id
    assert answer["sources"][0]["url"].startswith(f"/source/{passage.id}")
    reader = client.get(answer["selection"]["source_url"])
    assert "id='selection-highlight'" in reader.text
    assert selected_text in reader.text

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


def test_selected_question_uses_document_context_and_keeps_selection_for_followup(
    tmp_path, monkeypatch
):
    for name in (
        "LOCAL_RAG_BASE_URL",
        "OPENAI_BASE_URL",
        "OPENAI_API_BASE",
        "LOCAL_RAG_API_KEY",
        "OPENAI_API_KEY",
    ):
        monkeypatch.delenv(name, raising=False)
    client = TestClient(create_app(tmp_path / "collection.sqlite3"))
    document_text = (
        "# Refund Policy\n\n"
        "## Return window\n\n"
        "Unused items may be returned for a full refund within 30 days of purchase.\n\n"
        "## Contacting support\n\n"
        "Before contacting customer support, keep the original order number and "
        "purchase confirmation email.\n"
    )
    client.post(
        "/api/upload?filename=refund-policy.md&ocr=false",
        content=document_text.encode("utf-8"),
    ).raise_for_status()
    document = client.get("/api/documents").json()["documents"][0]
    passages = client.app.state.collection.document_passages(document["id"])
    selected_text = "Unused items may be returned for a full refund within 30 days of purchase."
    selected_passage = next(item for item in passages if selected_text in item.content)
    start = selected_passage.content.index(selected_text)
    end = start + len(selected_text)

    first = client.post(
        "/api/ask",
        json={
            "question": "What should I keep before contacting customer support?",
            "selected_text": selected_text,
            "selected_passage_id": selected_passage.id,
            "selected_start_offset": start,
            "selected_end_offset": end,
        },
    )
    first.raise_for_status()
    first_answer = first.json()
    assert "order number" in first_answer["answer"].lower()
    assert first_answer["sources"][0]["id"] == selected_passage.id
    assert any(source["id"] != selected_passage.id for source in first_answer["sources"])

    followup = client.post(
        "/api/ask",
        json={
            "question": "Does it say how long I have?",
            "selected_text": selected_text,
            "selected_passage_id": selected_passage.id,
            "selected_start_offset": start,
            "selected_end_offset": end,
            "history": [
                {
                    "question": "What should I keep before contacting customer support?",
                    "answer": first_answer["answer"],
                }
            ],
        },
    )
    followup.raise_for_status()
    followup_answer = followup.json()
    assert "30 days" in followup_answer["answer"]
    assert followup_answer["selection"]["text"] == selected_text
    assert followup_answer["selection"]["source_url"] == first_answer["selection"]["source_url"]
    assert followup_answer["sources"][0]["id"] == selected_passage.id


@pytest.mark.parametrize(
    "filters",
    [
        {"file": "another-policy.md"},
        {"file_type": "pdf"},
        {"modified_after": "9999-12-31"},
        {"modified_before": "1900-01-01"},
    ],
)
def test_selected_question_rejects_passage_outside_document_filters(
    tmp_path, monkeypatch, filters
):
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
    passage = client.app.state.collection.document_passages(
        client.get("/api/documents").json()["documents"][0]["id"]
    )[0]

    response = client.post(
        "/api/ask",
        json={
            "question": "Explain this passage.",
            "selected_text": passage.content[:30],
            "selected_passage_id": passage.id,
            **filters,
        },
    )

    assert response.status_code == 400
    assert "当前筛选范围" in response.json()["detail"]
