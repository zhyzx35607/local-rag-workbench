import json
import zipfile
from pathlib import Path

import pytest

from local_rag.storage import Collection
from rag_workbench.knowledge_archive_export import (
    export_collection_archive,
    import_collection_archive,
)


def test_collection_archive_round_trips_original_file_and_provenance(tmp_path):
    source = tmp_path / "退货政策.md"
    content = "# 退款政策\n\n购买后十四天内可以申请退款。\n"
    source.write_text(content, encoding="utf-8")
    original = Collection(tmp_path / "original.sqlite3")
    original.add_document(
        str(source.resolve()),
        "退款政策（官网）",
        "md",
        [("购买后十四天内可以申请退款。", "Heading: 退款政策")],
        modified_at="2026-11-01T12:00:00+00:00",
        metadata={"source_url": "https://example.com/refunds", "source_type": "网页"},
    )
    record = original.document_record(source)
    archive = tmp_path / "档案.zip"

    exported = export_collection_archive(original, archive)
    with zipfile.ZipFile(archive) as package:
        manifest = json.loads(package.read("manifest.json"))
        document = manifest["documents"][0]
        assert package.read(document["file"]).decode("utf-8") == content

    restored = import_collection_archive(archive, tmp_path / "restored")
    restored_document = restored["documents"][0]

    assert exported["document_count"] == 1
    assert restored["collection"] == "default"
    assert document["title"] == "退款政策（官网）"
    assert document["source_url"] == "https://example.com/refunds"
    assert document["imported_at"] == record["imported_at"]
    assert restored_document["filename"] == "退货政策.md"
    assert restored_document["title"] == "退款政策（官网）"
    assert restored_document["source_url"] == "https://example.com/refunds"
    assert restored_document["imported_at"] == record["imported_at"]
    assert restored_document["metadata"] == {
        "source_url": "https://example.com/refunds",
        "source_type": "网页",
    }
    assert Path(restored_document["path"]).read_text(encoding="utf-8") == content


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
