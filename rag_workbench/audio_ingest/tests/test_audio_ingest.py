from local_rag.storage import Collection

from rag_workbench.audio_ingest import (
    TranscriptSegment,
    audio_segment,
    persist_audio_segments,
)


def test_audio_segment_times_persist_with_searchable_passage(tmp_path):
    recording = tmp_path / "meeting.wav"
    recording.write_bytes(b"fixture")
    database = Collection(tmp_path / "collection.sqlite3")
    database.create_collection("recordings")
    collection = database.for_collection("recordings")
    segment = TranscriptSegment("The launch window is April fifth.", 12.375, 15.8, 0)
    collection.add_document(
        str(recording),
        recording.name,
        "wav",
        [(segment.text, "00:00:12.375–00:00:15.800")],
    )
    passage = collection.search("launch window")[0]

    persist_audio_segments(collection, recording, [segment])

    stored = audio_segment(collection, passage.id)
    assert stored["start_seconds"] == 12.375
    assert stored["end_seconds"] == 15.8
    assert stored["path"] == str(recording)
    assert passage.location == "00:00:12.375–00:00:15.800"
