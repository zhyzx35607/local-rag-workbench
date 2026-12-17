import json
import zipfile
from pathlib import Path

import pytest

from local_rag.storage import Collection
from rag_workbench.audio_ingest import TranscriptSegment, persist_audio_segments
from rag_workbench.knowledge_archive_export import (
    export_collection_archive,
    import_collection_archive,
)


def test_collection_archive_preserves_audio_transcript_timing(tmp_path):
    recording = tmp_path / "访谈.wav"
    recording.write_bytes(b"audio bytes")
    collection = Collection(tmp_path / "collection.sqlite3")
    collection.add_document(
        str(recording.resolve()),
        recording.name,
        "wav",
        [("大家好", "00:00:01.250–00:00:02.500")],
    )
    segments = [
        TranscriptSegment(text="大家好", start=1.25, end=2.5, index=0),
    ]
    persist_audio_segments(collection, recording, segments)

    archive = tmp_path / "archive.zip"
    export_collection_archive(collection, archive)
    with zipfile.ZipFile(archive) as package:
        manifest = json.loads(package.read("manifest.json"))
    expected_segments = [
        {
            "text": "大家好",
            "location": "00:00:01.250–00:00:02.500",
            "start": 1.25,
            "end": 2.5,
            "index": 0,
        }
    ]

    restored = import_collection_archive(archive, tmp_path / "restored")

    assert manifest["documents"][0]["audio_segments"] == expected_segments
    assert restored["documents"][0]["audio_segments"] == expected_segments
    assert Path(restored["documents"][0]["path"]).read_bytes() == recording.read_bytes()


def test_archive_import_keeps_manifest_filename_inside_destination(tmp_path):
    archive = tmp_path / "unsafe-filename.zip"
    manifest = {
        "format": "local-rag-knowledge-archive",
        "version": 1,
        "documents": [
            {"file": "documents/0001/content.md", "filename": "../../outside.md"}
        ],
    }
    with zipfile.ZipFile(archive, "w") as package:
        package.writestr("manifest.json", json.dumps(manifest))
        package.writestr("documents/0001/content.md", "safe content")

    destination = tmp_path / "restored"
    restored = import_collection_archive(archive, destination)
    extracted = Path(restored["documents"][0]["path"])

    assert extracted.name == "outside.md"
    assert extracted.resolve().is_relative_to(destination.resolve())
    assert extracted.read_text(encoding="utf-8") == "safe content"
    assert not (tmp_path / "outside.md").exists()


def test_archive_import_rejects_unreferenced_files(tmp_path):
    archive = tmp_path / "unreferenced-file.zip"
    manifest = {
        "format": "local-rag-knowledge-archive",
        "version": 1,
        "documents": [],
        "tables": [],
    }
    with zipfile.ZipFile(archive, "w") as package:
        package.writestr("manifest.json", json.dumps(manifest))
        package.writestr("documents/0001/unlisted.md", "not in manifest")

    destination = tmp_path / "restored"
    with pytest.raises(ValueError, match="清单之外的文件"):
        import_collection_archive(archive, destination)

    assert list(destination.iterdir()) == []
