import csv
import io
import sqlite3

import pytest

from local_rag.ingest import import_path
from local_rag.storage import Collection
from rag_workbench import study_cards


def test_deck_and_card_edits_survive_reopening_the_database(tmp_path, monkeypatch):
    source = tmp_path / "plants.md"
    source.write_text("Plants use sunlight to make sugars through photosynthesis.", encoding="utf-8")
    database_path = tmp_path / "collection.sqlite3"
    database = Collection(database_path)
    database.create_collection("biology")
    collection = database.for_collection("biology")
    import_path(collection, source)

    def generated(_topic, passages, _count):
        return [{"question": "What powers photosynthesis?", "answer": "Sunlight.", "passages": [passages[0]]}]

    monkeypatch.setattr(study_cards, "_model_cards", generated)
    deck = study_cards.create_deck(collection, "photosynthesis", [collection.documents()[0]["id"]], count=2)
    card = deck["cards"][0]
    study_cards.update_card(
        collection,
        deck["id"],
        card["id"],
        question="What powers photosynthesis in plants?",
        answer="Sunlight provides the energy.",
        status="known",
    )

    reopened = study_cards.get_deck(Collection(database_path, "biology"), deck["id"])
    assert reopened is not None
    assert reopened["cards"][0]["question"] == "What powers photosynthesis in plants?"
    assert reopened["cards"][0]["status"] == "known"
    source = reopened["cards"][0]["sources"][0]
    passage = collection.passage(source["id"])
    assert passage is not None
    assert passage.title == source["title"]
    assert passage.location == source["location"]
    assert source["url"] == f"/source/{source['id']}?collection=biology"

    deleted = study_cards.delete_card(collection, deck["id"], card["id"])
    assert deleted is not None
    assert deleted["cards"] == []
    reopened_after_delete = study_cards.get_deck(collection, deck["id"])
    assert reopened_after_delete is not None
    assert reopened_after_delete["cards"] == []


def test_selected_passage_creates_a_deck_with_a_persistent_source_link(tmp_path, monkeypatch):
    source_path = tmp_path / "plants.md"
    source_path.write_text("Plants use sunlight to make sugars through photosynthesis.", encoding="utf-8")
    database = Collection(tmp_path / "collection.sqlite3")
    database.create_collection("biology")
    collection = database.for_collection("biology")
    import_path(collection, source_path)
    passage = collection.document_passages(collection.documents()[0]["id"])[0]
    received = {}

    def generated(topic, passages, count):
        received.update(topic=topic, passages=passages, count=count)
        return [{"question": "What powers photosynthesis?", "answer": "Sunlight.", "passages": passages}]

    monkeypatch.setattr(study_cards, "_model_cards", generated)
    deck = study_cards.create_deck_from_passages(
        collection, "  photosynthesis  ", [passage.id, passage.id], count=1
    )

    assert received == {"topic": "photosynthesis", "passages": [passage], "count": 1}
    source = deck["cards"][0]["sources"][0]
    assert source["id"] == passage.id
    assert source["url"] == f"/source/{passage.id}?collection=biology"
    assert study_cards.get_deck(collection, deck["id"])["cards"][0]["sources"][0]["id"] == passage.id

    database.create_collection("other")
    other = database.for_collection("other")
    import_path(other, source_path)
    foreign_passage = other.document_passages(other.documents()[0]["id"])[0]
    with pytest.raises(ValueError, match="not found in collection 'biology'"):
        study_cards.create_deck_from_passages(collection, "photosynthesis", [foreign_passage.id])


def test_legacy_deck_database_migrates_for_practice_statuses(tmp_path):
    database_path = tmp_path / "legacy.sqlite3"
    database = Collection(database_path)
    database.create_collection("biology")
    with sqlite3.connect(database_path) as connection:
        connection.executescript(
            """CREATE TABLE study_decks (
                   id TEXT PRIMARY KEY,
                   collection_id INTEGER NOT NULL REFERENCES collections(id) ON DELETE CASCADE,
                   topic TEXT NOT NULL,
                   created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                   updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
               );
               CREATE TABLE study_cards (
                   id TEXT PRIMARY KEY,
                   deck_id TEXT NOT NULL REFERENCES study_decks(id) ON DELETE CASCADE,
                   position INTEGER NOT NULL,
                   question TEXT NOT NULL,
                   answer TEXT NOT NULL,
                   status TEXT NOT NULL DEFAULT 'kept' CHECK(status IN ('kept', 'discarded')),
                   sources_json TEXT NOT NULL
               );"""
        )
        connection.execute(
            """INSERT INTO study_decks(id, collection_id, topic)
               SELECT 'legacy', id, 'plants' FROM collections WHERE name='biology'"""
        )
        connection.execute(
            "INSERT INTO study_cards(id, deck_id, position, question, answer, sources_json) "
            "VALUES ('card', 'legacy', 0, 'What powers photosynthesis?', 'Sunlight.', '[]')"
        )

    reopened_collection = Collection(database_path, "biology")
    deck = study_cards.update_card(
        reopened_collection, "legacy", "card", question="What powers photosynthesis?",
        answer="Sunlight.", status="again",
    )
    assert deck is not None
    assert deck["cards"][0]["status"] == "again"


def test_anki_tsv_quotes_tabs_newlines_and_keeps_source_references():
    deck = {
        "id": "deck-12345678",
        "topic": "Plant care",
        "cards": [
            {
                "question": '¿Qué llamó el guía "deep watering"?\tExplain.',
                "answer": "Riega lentamente.\nKeep soil moist.",
                "status": "known",
                "sources": [{
                    "title": 'Jardín\'s "Field Notes"',
                    "location": "Heading: Soil\tWater",
                    "url": "/source/42?collection=plants",
                }],
            },
            {"question": "Discarded card", "answer": "No export", "status": "discarded", "sources": []},
        ],
    }

    rendered = study_cards.deck_tsv(deck)
    records = list(csv.reader(io.StringIO(rendered, newline=""), delimiter="\t", quotechar='"'))

    assert len(records) == 1
    assert len(records[0]) == 2
    assert records[0][0] == deck["cards"][0]["question"]
    assert "Riega lentamente.<br>Keep soil moist." in records[0][1]
    assert "Jardín&#x27;s &quot;Field Notes&quot;" in records[0][1]
    assert "/source/42?collection=plants" in records[0][1]

    markdown, _, content_type = study_cards.export_deck(deck, "markdown")
    assert content_type == "text/markdown;charset=utf-8"
    assert "¿Qué llamó el guía" in markdown
    assert "Riega lentamente." in markdown
    assert "Jardín's \"Field Notes\"" in markdown
    assert " · Heading: Soil\tWater" in markdown
    assert "/source/42?collection=plants" in markdown
