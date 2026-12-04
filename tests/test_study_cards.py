import csv
import io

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
        status="kept",
    )

    reopened = study_cards.get_deck(Collection(database_path, "biology"), deck["id"])
    assert reopened is not None
    assert reopened["cards"][0]["question"] == "What powers photosynthesis in plants?"
    assert reopened["cards"][0]["sources"][0]["location"]
    assert reopened["cards"][0]["sources"][0]["url"].startswith("/source/")


def test_anki_tsv_quotes_tabs_newlines_and_keeps_source_references():
    deck = {
        "id": "deck-12345678",
        "topic": "Plant care",
        "cards": [
            {
                "question": 'What did the guide call "deep watering"?\tExplain.',
                "answer": "Water slowly.\nKeep soil moist.",
                "status": "kept",
                "sources": [{
                    "title": 'Gardener\'s "Field Notes"',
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
    assert "Water slowly.<br>Keep soil moist." in records[0][1]
    assert "Gardener&#x27;s &quot;Field Notes&quot;" in records[0][1]
    assert "/source/42?collection=plants" in records[0][1]
