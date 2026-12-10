from fastapi.testclient import TestClient

from local_rag.ingest import import_path
from local_rag.web import create_app
from rag_workbench import study_cards


def test_study_card_api_accepts_documents_and_selected_passages(tmp_path, monkeypatch):
    source_path = tmp_path / "photosynthesis.md"
    source_path.write_text(
        "Plants use sunlight to make sugars through photosynthesis.", encoding="utf-8"
    )
    app = create_app(tmp_path / "collection.sqlite3")
    app.state.collection.create_collection("biology")
    collection = app.state.collection.for_collection("biology")
    import_path(collection, source_path)
    document = collection.documents()[0]
    passage = collection.document_passages(document["id"])[0]

    def generated(_topic, passages, _count):
        return [{
            "question": "What powers photosynthesis?",
            "answer": "Sunlight.",
            "passages": [passages[0]],
        }]

    monkeypatch.setattr(study_cards, "_model_cards", generated)

    with TestClient(app) as client:
        # The original document-selection request shape remains supported.
        response = client.post("/api/study-cards", json={
            "collection": "biology",
            "topic": "photosynthesis",
            "documents": [document["id"]],
            "count": 1,
        })
        assert response.status_code == 200
        document_deck = response.json()
        assert document_deck["cards"][0]["question"] == "What powers photosynthesis?"

        # A selected citation can be used directly and its original source link opens.
        response = client.post("/api/study-cards", json={
            "collection": "biology",
            "topic": "photosynthesis",
            "passages": [passage.id],
            "count": 1,
        })
        assert response.status_code == 200
        deck = response.json()
        card = deck["cards"][0]
        source = card["sources"][0]
        assert source["id"] == passage.id
        assert source["url"] == f"/source/{passage.id}?collection=biology"
        source_page = client.get(source["url"])
        assert source_page.status_code == 200
        assert "Plants use sunlight" in source_page.text

        edited = client.put(
            f"/api/study-cards/{deck['id']}/cards/{card['id']}?collection=biology",
            json={
                "question": "What energy source drives photosynthesis?",
                "answer": "Sunlight provides the energy.",
                "status": "known",
            },
        )
        assert edited.status_code == 200
        saved_card = edited.json()["cards"][0]
        assert saved_card["question"] == "What energy source drives photosynthesis?"
        assert saved_card["status"] == "known"
        reopened = client.get(
            f"/api/study-cards/{deck['id']}?collection=biology"
        )
        assert reopened.status_code == 200
        assert reopened.json()["cards"][0]["answer"] == "Sunlight provides the energy."


def test_study_card_api_requires_one_source_kind(tmp_path):
    client = TestClient(create_app(tmp_path / "collection.sqlite3"))
    missing = client.post("/api/study-cards", json={"topic": "photosynthesis"})
    assert missing.status_code == 400

    conflicting = client.post("/api/study-cards", json={
        "topic": "photosynthesis",
        "documents": [1],
        "passages": [1],
    })
    assert conflicting.status_code == 400
