from fastapi import FastAPI
from fastapi.testclient import TestClient

from local_rag.audio_web import create_audio_router
from local_rag.storage import Collection


def test_audio_citation_opens_saved_segment_and_seeks(tmp_path):
    recording = tmp_path / "sample.wav"
    recording.write_bytes(bytes(range(64)))
    base = Collection(tmp_path / "collection.sqlite3")
    base.create_collection("recordings")
    collection = base.for_collection("recordings")
    collection.add_document(
        str(recording),
        recording.name,
        "wav",
        [
            ("The station opens at nine.", "00:00:02.500–00:00:03.400"),
            ("The gate is beside the river.", "00:00:03.400–00:00:05.200"),
        ],
    )
    with collection._connect() as connection:
        passage_ids = [row[0] for row in connection.execute("SELECT id FROM passages ORDER BY id")]

    app = FastAPI()
    app.include_router(create_audio_router(lambda name: base.for_collection(name)))
    client = TestClient(app)

    missing_table = client.get(f"/api/audio/{passage_ids[0]}?collection=recordings")
    assert missing_table.status_code == 404

    with collection._connect() as connection:
        connection.execute(
            """CREATE TABLE audio_segments (
                   passage_id INTEGER PRIMARY KEY REFERENCES passages(id) ON DELETE CASCADE,
                   start_seconds REAL NOT NULL,
                   end_seconds REAL NOT NULL,
                   segment_index INTEGER NOT NULL
               )"""
        )
        connection.executemany(
            "INSERT INTO audio_segments(passage_id,start_seconds,end_seconds,segment_index) VALUES (?,?,?,?)",
            [(passage_ids[0], 2.5, 3.4, 0), (passage_ids[1], 3.4, 5.2, 1)],
        )

    reader = client.get(f"/audio/{passage_ids[0]}?collection=recordings")
    assert reader.status_code == 200
    assert "audio-reader.js" in reader.text

    cited = client.get(f"/api/audio/{passage_ids[0]}?collection=recordings")
    assert cited.status_code == 200
    assert cited.json()["seek_seconds"] == 2.5
    assert cited.json()["current_segment"]["text"] == "The station opens at nine."
    assert cited.json()["audio_url"].endswith("/file?collection=recordings")

    override = client.get(f"/api/audio/{passage_ids[0]}?collection=recordings&t=4.5")
    assert override.status_code == 200
    assert override.json()["seek_seconds"] == 4.5
    assert override.json()["current_segment"]["text"] == "The gate is beside the river."

    audio = client.get(
        f"/audio/{passage_ids[0]}/file?collection=recordings",
        headers={"Range": "bytes=4-8"},
    )
    assert audio.status_code == 206
    assert audio.content == bytes(range(4, 9))
    assert audio.headers["content-range"] == "bytes 4-8/64"
