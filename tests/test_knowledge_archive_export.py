import json
import zipfile
from pathlib import Path

import pytest

from local_rag.storage import Collection
from rag_workbench.audio_ingest import TranscriptSegment, persist_audio_segments
import rag_workbench.knowledge_archive_export.core as archive_core
from rag_workbench.knowledge_archive_export import (
    export_collection_archive,
    import_collection_archive,
)
from rag_workbench.table_answers import inspect_table


@pytest.mark.parametrize(
    ("table_example", "table_filenames"),
    [
        ("table_explorer/expenses.xlsx", ["expenses.xlsx"]),
        ("table_answers/orders.csv", ["Straße.csv", "STRASSE.csv"]),
    ],
)
def test_collection_archive_round_trips_documents_tables_and_provenance(
    tmp_path, table_example, table_filenames
):
    source = tmp_path / "退货政策.md"
    content = "# 退款政策\n\n购买后十四天内可以申请退款。\n"
    source.write_text(content, encoding="utf-8")
    table_source = tmp_path / Path(table_example).name
    table_source.write_bytes(
        (Path(__file__).resolve().parents[1] / "examples" / table_example).read_bytes()
    )
    original = Collection(tmp_path / "original.sqlite3")
    original.add_document(
        str(source.resolve()),
        "退款政策（官网）",
        "md",
        [("购买后十四天内可以申请退款。", "Heading: 退款政策")],
        modified_at="2026-11-01T12:00:00+00:00",
        metadata={"source_url": "https://example.com/refunds", "source_type": "网页"},
    )
    table_metadata = inspect_table(table_source)
    table_metadata["source_path"] = str(table_source.resolve())
    file_format = table_source.suffix.lstrip(".")
    for index, filename in enumerate(table_filenames):
        original.add_table(
            f"example-table-{index}",
            table_source,
            filename,
            file_format,
            table_metadata,
            imported_at="2026-11-02T12:00:00+00:00",
        )
    record = original.document_record(source)
    archive = tmp_path / "档案.zip"

    exported = export_collection_archive(original, archive)
    with zipfile.ZipFile(archive) as package:
        manifest = json.loads(package.read("manifest.json"))
        document = manifest["documents"][0]
        assert package.read(document["file"]).decode("utf-8") == content
        for table in manifest["tables"]:
            assert package.read(table["file"]) == table_source.read_bytes()

    restored = import_collection_archive(archive, tmp_path / "restored")
    restored_document = restored["documents"][0]

    assert exported["document_count"] == 1
    assert exported["table_count"] == len(table_filenames)
    assert restored["collection"] == "default"
    assert restored["table_count"] == len(table_filenames)
    assert document["title"] == "退款政策（官网）"
    assert document["source_url"] == "https://example.com/refunds"
    assert document["source_path"] == str(source.resolve())
    assert document["imported_at"] == record["imported_at"]
    assert restored_document["filename"] == "退货政策.md"
    assert restored_document["title"] == "退款政策（官网）"
    assert restored_document["source_url"] == "https://example.com/refunds"
    assert restored_document["source_path"] == str(source.resolve())
    assert restored_document["imported_at"] == record["imported_at"]
    assert restored_document["metadata"] == {
        "source_url": "https://example.com/refunds",
        "source_type": "网页",
    }
    assert Path(restored_document["path"]).read_text(encoding="utf-8") == content
    assert {table["filename"] for table in manifest["tables"]} == set(table_filenames)
    assert {table["filename"] for table in restored["tables"]} == set(table_filenames)
    for table in manifest["tables"] + restored["tables"]:
        assert table["format"] == file_format
        assert table["source_path"] == str(table_source.resolve())
        assert table["imported_at"] == "2026-11-02T12:00:00+00:00"
        assert table["metadata"] == table_metadata
    for table in restored["tables"]:
        assert Path(table["path"]).read_bytes() == table_source.read_bytes()

    if len(table_filenames) == 2:
        manifest["tables"][0]["filename"] = "STRASSE.csv"
        manifest["tables"][1]["filename"] = "strasse.CSV"
        duplicate_archive = tmp_path / "同名表格.zip"
        with zipfile.ZipFile(archive) as original_package:
            with zipfile.ZipFile(duplicate_archive, "w") as package:
                package.writestr("manifest.json", json.dumps(manifest))
                for entry in manifest["documents"] + manifest["tables"]:
                    package.writestr(entry["file"], original_package.read(entry["file"]))
        with pytest.raises(ValueError, match="同名表格"):
            import_collection_archive(duplicate_archive, tmp_path / "duplicates")


@pytest.mark.parametrize(
    ("member_name", "referenced_file", "version"),
    [
        ("../outside.txt", None, 1),
        ("documents/source.txt", "documents/../../outside.txt", 1),
        ("documents/source.txt", "documents/source.txt", 99),
    ],
)
def test_archive_import_rejects_traversal_and_invalid_manifest(
    tmp_path, member_name, referenced_file, version
):
    archive = tmp_path / "bad.zip"
    manifest = {
        "format": "local-rag-knowledge-archive",
        "version": version,
        "documents": (
            [{"file": referenced_file, "filename": "outside.txt"}]
            if referenced_file
            else []
        ),
    }
    with zipfile.ZipFile(archive, "w") as package:
        package.writestr("manifest.json", json.dumps(manifest))
        package.writestr(member_name, "source")

    destination = tmp_path / "destination"
    with pytest.raises(ValueError):
        import_collection_archive(archive, destination)

    assert list(destination.iterdir()) == []
    assert not (tmp_path / "outside.txt").exists()


def test_archive_import_rejects_oversized_manifest_before_parsing(tmp_path):
    archive = tmp_path / "large-manifest.zip"
    with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_STORED) as package:
        package.writestr("manifest.json", b" " * (8 * 1024 * 1024 + 1))

    destination = tmp_path / "destination"
    with pytest.raises(ValueError, match="清单超过"):
        import_collection_archive(archive, destination)

    assert list(destination.iterdir()) == []


def test_archive_export_rejects_files_larger_than_import_limit(tmp_path, monkeypatch):
    source = tmp_path / "source.md"
    source.write_text("资料内容", encoding="utf-8")
    collection = Collection(tmp_path / "collection.sqlite3")
    collection.add_document(
        str(source.resolve()), "示例资料", "md", [("资料内容", "")]
    )
    archive = tmp_path / "archive.zip"
    monkeypatch.setattr(archive_core, "_MAX_FILE_SIZE", 1)

    with pytest.raises(ValueError, match="单文件大小限制"):
        export_collection_archive(collection, archive)

    assert not archive.exists()


def test_archive_export_includes_only_selected_documents_and_no_tables(tmp_path):
    collection = Collection(tmp_path / "collection.sqlite3")
    document_paths = []
    for filename, title, content in (
        ("first.wav", "第一份资料", "第一份音频内容"),
        ("second.wav", "第二份资料", "第二份音频内容"),
    ):
        source = tmp_path / filename
        source.write_bytes(content.encode("utf-8"))
        collection.add_document(
            str(source.resolve()), title, "wav", [(content, "00:00:01.000–00:00:02.000")]
        )
        persist_audio_segments(
            collection,
            source,
            [TranscriptSegment(text=content, start=1.0, end=2.0, index=0)],
        )
        document_paths.append(source)
    table_source = tmp_path / "table.csv"
    table_source.write_text("name,value\nexample,1\n", encoding="utf-8")
    collection.add_table(
        "table-id", table_source, "table.csv", "csv", {"source_type": "表格"}
    )
    selected_id = collection.document_record(document_paths[0])["id"]
    archive = tmp_path / "selected.zip"

    exported = export_collection_archive(collection, archive, [selected_id])

    with zipfile.ZipFile(archive) as package:
        manifest = json.loads(package.read("manifest.json"))
        members = set(package.namelist())
        assert len(manifest["documents"]) == 1
        assert manifest["documents"][0]["title"] == "第一份资料"
        assert manifest["tables"] == []
        assert manifest["documents"][0]["audio_segments"] == [
            {
                "text": "第一份音频内容",
                "location": "00:00:01.000–00:00:02.000",
                "start": 1.0,
                "end": 2.0,
                "index": 0,
            }
        ]
        assert package.read(manifest["documents"][0]["file"]).decode("utf-8") == "第一份音频内容"
        assert members == {"manifest.json", manifest["documents"][0]["file"]}

    assert exported["document_count"] == 1
    assert exported["table_count"] == 0


@pytest.mark.parametrize(
    "document_ids",
    ([1, 1], [0], [-1], [True], ["1"]),
)
def test_archive_export_rejects_duplicate_or_invalid_selected_ids(tmp_path, document_ids):
    source = tmp_path / "source.md"
    source.write_text("资料内容", encoding="utf-8")
    collection = Collection(tmp_path / "collection.sqlite3")
    collection.add_document(
        str(source.resolve()), "示例资料", "md", [("资料内容", "")]
    )
    archive = tmp_path / "selected.zip"

    with pytest.raises(ValueError):
        export_collection_archive(collection, archive, document_ids)

    assert not archive.exists()


def test_archive_export_rejects_document_ids_from_another_collection(tmp_path):
    database = tmp_path / "collection.sqlite3"
    collection = Collection(database)
    collection.create_collection("other")
    other_collection = Collection(database, "other")
    source = tmp_path / "other.md"
    source.write_text("其他知识库资料", encoding="utf-8")
    other_collection.add_document(
        str(source.resolve()), "其他知识库资料", "md", [("其他知识库资料", "")]
    )
    other_id = other_collection.document_record(source)["id"]
    archive = tmp_path / "selected.zip"

    with pytest.raises(ValueError, match="不属于此知识库"):
        export_collection_archive(collection, archive, [other_id])

    assert not archive.exists()
