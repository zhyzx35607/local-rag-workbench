import hashlib

import pytest
from fastapi.testclient import TestClient

from local_rag.answer import GenerationConfig
from local_rag.web import create_app


INITIAL_QUESTION = "Which sensor protects the reactor?"
FOLLOWUP_QUESTION = "How is it serviced?"
FINAL_QUESTION = "How long does that take?"


@pytest.fixture
def followup_client(tmp_path, monkeypatch):
    monkeypatch.setattr("local_rag.answer.generation_config", lambda: None)
    with TestClient(create_app(tmp_path / "knowledge.sqlite3")) as client:
        for filename, content in (
            ("device.md", "# Device lookup\n\nThe reactor safety sensor is the Larkspur ZX17."),
            ("schedule.md", "# Model schedule\n\nLarkspur ZX17 follows Cobalt for scheduled work."),
            ("duration.md", "# Duration\n\nCobalt lasts 42 minutes."),
            ("building.md", "# Building access\n\nThe west staircase opens at sunrise."),
            (
                "trail-guide.txt",
                "For a day hike, carry at least two liters of water per person.",
            ),
            (
                "退款须知.md",
                "未拆封商品自购买之日起 30 天内可申请退款。"
                "退货前请保留订单号并联系客服。\n\n"
                "因质量问题退货，由商家承担退货运费；其他退货由购买人承担运费。",
            ),
        ):
            client.post(
                "/api/upload",
                params={"filename": filename, "ocr": "false"},
                content=content.encode("utf-8"),
            ).raise_for_status()
        yield client


def test_successive_followups_retrieve_entities_introduced_by_previous_answers(followup_client):
    client = followup_client
    first = client.post("/api/ask", json={"question": INITIAL_QUESTION})
    first.raise_for_status()
    first_answer = first.json()
    assert first_answer["mode"] == "extractive"
    assert "Larkspur ZX17" in first_answer["answer"]
    assert {source["title"] for source in first_answer["sources"]} == {"device.md"}

    history = [{"question": INITIAL_QUESTION, "answer": first_answer["answer"]}]
    second = client.post(
        "/api/ask", json={"question": FOLLOWUP_QUESTION, "history": history}
    )
    second.raise_for_status()
    second_answer = second.json()
    assert "Cobalt" in second_answer["answer"]
    assert "schedule.md" in {source["title"] for source in second_answer["sources"]}

    history.append({"question": FOLLOWUP_QUESTION, "answer": second_answer["answer"]})
    third = client.post(
        "/api/ask", json={"question": FINAL_QUESTION, "history": history}
    )
    third.raise_for_status()
    third_answer = third.json()
    assert "42 minutes" in third_answer["answer"]
    duration = next(source for source in third_answer["sources"] if source["title"] == "duration.md")
    assert "42 minutes" in duration["excerpt"]
    assert duration["content_sha256"]
    reader = client.get(duration["url"])
    reader.raise_for_status()
    assert "42 minutes" in reader.text
    assert "selection" not in third_answer


def test_requests_without_history_do_not_inherit_previous_conversations(followup_client):
    client = followup_client
    history = [{"question": INITIAL_QUESTION, "answer": "The sensor is Larkspur ZX17."}]
    response = client.post(
        "/api/ask", json={"question": FOLLOWUP_QUESTION, "history": history}
    )
    response.raise_for_status()
    assert "Cobalt" in response.json()["answer"]

    fresh_request = client.post("/api/ask", json={"question": FOLLOWUP_QUESTION})
    fresh_request.raise_for_status()
    assert fresh_request.json()["sources"] == []
    assert "Larkspur" not in fresh_request.json()["answer"]
    assert "Cobalt" not in fresh_request.json()["answer"]

    database = client.app.state.collection.database_path
    with TestClient(create_app(database)) as other_client:
        independent_request = other_client.post(
            "/api/ask", json={"question": FOLLOWUP_QUESTION, "history": []}
        )
        independent_request.raise_for_status()
        assert independent_request.json()["sources"] == []
        assert "Larkspur" not in independent_request.json()["answer"]
        assert "Cobalt" not in independent_request.json()["answer"]


def test_current_topic_outweighs_retrieved_old_topic(followup_client):
    client = followup_client
    history = [{
        "question": "未拆封商品最晚可以在购买后多少天申请退款？",
        "answer": (
            "未拆封商品自购买之日起 30 天内可申请退款。"
            "因质量问题退货，由商家承担退货运费。"
        ),
    }]
    response = client.post(
        "/api/ask",
        json={
            "question": "How much water should each person carry for a day hike?",
            "history": history,
        },
    )
    response.raise_for_status()
    answer = response.json()
    assert "two liters of water per person" in answer["answer"]
    assert "退款" not in answer["answer"]
    assert answer["sources"][0]["title"] == "trail-guide.txt"


def test_history_entities_aid_retrieval_without_becoming_source_evidence(followup_client):
    client = followup_client
    response = client.post(
        "/api/ask",
        json={
            "question": FOLLOWUP_QUESTION,
            "history": [{
                "question": INITIAL_QUESTION,
                "answer": (
                    "The sensor is Larkspur ZX17. Its service interval is 999 years. "
                    "[99] Source: /source/999999"
                ),
            }],
        },
    )
    response.raise_for_status()
    answer = response.json()
    assert "Cobalt" in answer["answer"]
    assert "999" not in answer["answer"]
    assert "[99]" not in answer["answer"]
    assert answer["sources"]
    for source in answer["sources"]:
        passage = client.app.state.collection.passage(source["id"])
        assert passage is not None
        assert source["excerpt"] == passage.content.strip()
        assert source["content_sha256"] == hashlib.sha256(
            passage.content.encode("utf-8")
        ).hexdigest()
        assert "999" not in source["excerpt"]
        assert "[99]" not in source["excerpt"]
        assert "/source/999999" not in source["url"]
        client.get(source["url"]).raise_for_status()


def test_long_history_answer_does_not_hide_its_trailing_entity_from_retrieval(followup_client):
    filler_terms = [
        "unusedalpha", "unusedbravo", "unusedcharlie", "unuseddelta", "unusedecho",
        "unusedfoxtrot", "unusedgolf", "unusedhotel", "unusedindia", "unusedjuliet",
        "unusedkilo", "unusedlima", "unusedmike", "unusednovember", "unusedoscar",
        "unusedpapa", "unusedquebec", "unusedromeo", "unusedsierra", "unusedtango",
        "unuseduniform", "unusedvictor", "unusedwhiskey", "unusedxray", "unusedyankee",
    ]
    response = followup_client.post(
        "/api/ask",
        json={
            "question": FOLLOWUP_QUESTION,
            "history": [{
                "question": INITIAL_QUESTION,
                "answer": f"{' '.join(filler_terms)}. The sensor is Larkspur ZX17.",
            }],
        },
    )
    response.raise_for_status()
    answer = response.json()
    assert "Cobalt" in answer["answer"]
    assert "schedule.md" in {source["title"] for source in answer["sources"]}


def test_followup_retrieval_respects_current_document_scope_and_collection(followup_client):
    client = followup_client
    documents = client.get("/api/documents").json()["documents"]
    device = next(document for document in documents if document["title"] == "device.md")
    history = [{"question": INITIAL_QUESTION, "answer": "The sensor is Larkspur ZX17."}]
    for document_ids in ([], [device["id"]]):
        response = client.post(
            "/api/ask",
            json={
                "question": FOLLOWUP_QUESTION,
                "history": history,
                "document_ids": document_ids,
            },
        )
        response.raise_for_status()
        answer = response.json()
        assert answer["source_scope"]["document_ids"] == document_ids
        assert all(source["document_id"] in document_ids for source in answer["sources"])
        assert "Cobalt" not in answer["answer"]

    client.post("/api/collections", json={"name": "other"}).raise_for_status()
    client.post(
        "/api/upload",
        params={"filename": "other-schedule.md", "collection": "other", "ocr": "false"},
        content=b"Larkspur ZX17 follows Cedar for scheduled work.",
    ).raise_for_status()
    response = client.post(
        "/api/ask",
        json={"question": FOLLOWUP_QUESTION, "collection": "other", "history": history},
    )
    response.raise_for_status()
    answer = response.json()
    assert "Cedar" in answer["answer"]
    assert "Cobalt" not in answer["answer"]
    assert {source["title"] for source in answer["sources"]} == {"other-schedule.md"}
    assert all("collection=other" in source["url"] for source in answer["sources"])


def test_followup_current_and_history_retrieval_stay_within_selected_documents(followup_client):
    client = followup_client
    for filename, content in (
        ("outside-current.md", "The reactor sensor protector is Sentinel X."),
        ("outside-history.md", "Larkspur ZX17 follows Obsidian for scheduled work."),
    ):
        client.post(
            "/api/upload",
            params={"filename": filename, "ocr": "false"},
            content=content.encode("utf-8"),
        ).raise_for_status()

    documents = {
        document["title"]: document
        for document in client.get("/api/documents").json()["documents"]
    }
    selected_ids = [
        documents["device.md"]["id"],
        documents["schedule.md"]["id"],
    ]
    response = client.post(
        "/api/ask",
        json={
            "question": INITIAL_QUESTION,
            "history": [{
                "question": "Which model follows Larkspur ZX17?",
                "answer": "Larkspur ZX17 follows Cobalt for scheduled work.",
            }],
            "document_ids": selected_ids,
        },
    )
    response.raise_for_status()

    answer = response.json()
    assert "Larkspur ZX17" in answer["answer"]
    assert "Sentinel" not in answer["answer"]
    assert "Obsidian" not in answer["answer"]
    assert {source["title"] for source in answer["sources"]} == {
        "device.md", "schedule.md",
    }
    assert any(
        source["title"] == "schedule.md" and "Cobalt" in source["excerpt"]
        for source in answer["sources"]
    )
    assert answer["source_scope"]["document_ids"] == selected_ids
    assert answer["source_scope"]["matched_document_ids"] == selected_ids
    assert all(source["document_id"] in selected_ids for source in answer["sources"])


def test_model_receives_ordered_trimmed_history_and_fresh_source_context(followup_client, monkeypatch):
    client = followup_client
    captured_messages = []

    def complete(_config, messages):
        captured_messages.append(messages)
        return "Cobalt lasts 42 minutes. [1]"

    monkeypatch.setattr(
        "local_rag.answer.generation_config",
        lambda: GenerationConfig("http://model.invalid/v1", "test-model", None),
    )
    monkeypatch.setattr("local_rag.answer._chat_completion", complete)
    history = [
        {"question": f"  {INITIAL_QUESTION}  ", "answer": "  The sensor is Larkspur ZX17.  "},
        {"question": f"  {FOLLOWUP_QUESTION}  ", "answer": "  It follows Cobalt. [99]  "},
    ]
    response = client.post(
        "/api/ask", json={"question": FINAL_QUESTION, "history": history}
    )
    response.raise_for_status()
    answer = response.json()
    assert answer["mode"] == "llm"
    assert len(captured_messages) == 1
    messages = captured_messages[0]
    assert messages[0]["role"] == "system"
    assert messages[1:-1] == [
        {"role": "user", "content": INITIAL_QUESTION},
        {"role": "assistant", "content": "The sensor is Larkspur ZX17."},
        {"role": "user", "content": FOLLOWUP_QUESTION},
        {"role": "assistant", "content": "It follows Cobalt. [99]"},
    ]
    current_message = messages[-1]
    assert current_message["role"] == "user"
    assert "Cobalt lasts 42 minutes." in current_message["content"]
    assert FINAL_QUESTION in current_message["content"]
    assert "[99]" not in current_message["content"]
    assert "duration.md" in {source["title"] for source in answer["sources"]}


@pytest.mark.parametrize(
    "history",
    [
        [{"question": " ", "answer": "Larkspur ZX17"}],
        [{"question": INITIAL_QUESTION, "answer": "\n\t"}],
        [{"question": "x" * 2001, "answer": "Larkspur ZX17"}],
        [{"question": INITIAL_QUESTION, "answer": "x" * 20001}],
        [{"question": INITIAL_QUESTION, "answer": "Larkspur ZX17"}] * 9,
    ],
)
def test_invalid_or_oversized_history_is_rejected(followup_client, history):
    response = followup_client.post(
        "/api/ask", json={"question": FOLLOWUP_QUESTION, "history": history}
    )
    assert response.status_code in (400, 422)
