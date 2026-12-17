import json
from io import BytesIO
import zipfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import local_rag.web as web_module
from local_rag.storage import Collection
from local_rag.web import create_app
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


def test_selected_archive_export_api_includes_only_requested_documents(tmp_path):
    app = create_app(tmp_path / "collection.sqlite3")
    collection = app.state.collection
    first = tmp_path / "first.md"
    second = tmp_path / "second.md"
    first.write_text("选中的档案资料内容。", encoding="utf-8")
    second.write_text("不应导出的另一份资料。", encoding="utf-8")
    collection.add_document(str(first.resolve()), "选中资料", "md", [("选中的档案资料内容。", "")])
    collection.add_document(str(second.resolve()), "未选资料", "md", [("不应导出的另一份资料。", "")])
    selected_id = collection.document_record(first)["id"]

    with TestClient(app) as client:
        response = client.post(
            "/api/collections/default/archive/selected",
            json={"document_ids": [selected_id]},
        )
        response.raise_for_status()

        with zipfile.ZipFile(BytesIO(response.content)) as package:
            manifest = json.loads(package.read("manifest.json"))
        assert [document["title"] for document in manifest["documents"]] == ["选中资料"]
        assert manifest["tables"] == []

        invalid = client.post(
            "/api/collections/default/archive/selected",
            json={"document_ids": [selected_id + 100000]},
        )

    assert invalid.status_code == 400
    assert "不属于此知识库" in invalid.json()["detail"]


def test_archive_import_api_restores_provenance_and_indexes_documents(tmp_path):
    app = create_app(tmp_path / "collection.sqlite3")
    collection = app.state.collection
    source = tmp_path / "field-notes.md"
    content = "The archived field notes describe a cobalt lantern marker."
    source.write_text(content, encoding="utf-8")
    collection.add_document(
        str(source.resolve()),
        "Field notes from the coast",
        "md",
        [(content, "Heading: Field notes")],
        metadata={
            "source_path": "/archive/original/field-notes.md",
            "source_url": "https://example.com/field-notes",
        },
    )

    with TestClient(app) as client:
        exported = client.get("/api/collections/default/archive")
        exported.raise_for_status()
        client.post("/api/collections", json={"name": "restored"}).raise_for_status()
        imported = client.post(
            "/api/collections/restored/archive",
            content=exported.content,
            headers={"content-type": "application/zip"},
        )
        imported.raise_for_status()

        assert imported.json() == {
            "collection": "restored",
            "source_collection": "default",
            "document_count": 1,
            "table_count": 0,
            "documents": [
                {
                    "title": "Field notes from the coast",
                    "filename": "field-notes.md",
                    "source_path": "/archive/original/field-notes.md",
                    "source_url": "https://example.com/field-notes",
                }
            ],
        }
        documents = client.get("/api/documents", params={"collection": "restored"})
        documents.raise_for_status()
        restored_document = documents.json()["documents"][0]
        assert restored_document["metadata"]["source_path"] == "/archive/original/field-notes.md"
        assert restored_document["metadata"]["source_url"] == "https://example.com/field-notes"
        assert restored_document["metadata"]["original_filename"] == "field-notes.md"

        search = client.get(
            "/api/search",
            params={"q": "cobalt lantern", "collection": "restored"},
        )
        search.raise_for_status()

    assert len(search.json()["results"]) == 1
    assert search.json()["results"][0]["title"] == "Field notes from the coast"


def test_archive_import_rolls_back_after_collection_is_renamed(tmp_path, monkeypatch):
    app = create_app(tmp_path / "collection.sqlite3")
    collection = app.state.collection
    source = tmp_path / "field-notes.md"
    source.write_text("The archived field notes describe a cobalt lantern marker.", encoding="utf-8")
    collection.add_document(
        str(source.resolve()),
        "Field notes from the coast",
        "md",
        [(source.read_text(encoding="utf-8"), "Heading: Field notes")],
    )

    with TestClient(app) as client:
        exported = client.get("/api/collections/default/archive")
        exported.raise_for_status()
        client.post("/api/collections", json={"name": "restored"}).raise_for_status()
        original_import_path = web_module.import_path

        def import_then_rename(selected, path, *, ocr=False):
            original_import_path(selected, path, ocr=ocr)
            collection.rename_collection("restored", "renamed")
            raise RuntimeError("模拟资料集重命名后的导入中断")

        monkeypatch.setattr(web_module, "import_path", import_then_rename)
        imported = client.post(
            "/api/collections/restored/archive",
            content=exported.content,
            headers={"content-type": "application/zip"},
        )
        assert imported.status_code == 400, imported.text

    renamed = collection.for_collection("renamed")
    assert renamed.documents() == []
    assert renamed.search("cobalt lantern") == []
