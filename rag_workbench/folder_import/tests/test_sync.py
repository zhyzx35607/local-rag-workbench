from pathlib import Path

import pytest

from local_rag.storage import Collection
from rag_workbench.folder_import import import_folder, preview_folder, sync_folder
from rag_workbench.folder_import import core as folder_import_core


def test_import_selected_paths_accepts_pathlike_values_and_deduplicates_normalized_paths(tmp_path):
    folder = tmp_path / "documents"
    folder.mkdir()
    source = folder / "guide.txt"
    source.write_text("The pathselectionmarker is imported once.", encoding="utf-8")
    collection = Collection(tmp_path / "knowledge.sqlite3")

    result = import_folder(
        collection,
        folder,
        files=[Path("guide.txt"), Path("./guide.txt"), "guide.txt"],
    )

    assert result["imported"] == 1
    assert result["results"] == [
        {
            "path": "guide.txt",
            "passages": 1,
            "status": "success",
            "reason": "已导入并建立索引",
        }
    ]
    with pytest.raises(ValueError, match="相对路径清单"):
        import_folder(collection, folder, files=Path("guide.txt"))


def test_nested_symlinks_are_not_imported_and_are_excluded_from_supported_count(tmp_path):
    folder = tmp_path / "documents"
    target_directory = folder / "real"
    target_directory.mkdir(parents=True)
    target = target_directory / "guide.txt"
    target.write_text("The symlinktargetmarker must not be imported through aliases.", encoding="utf-8")
    nested_link = folder / "alias"
    nested_link.symlink_to(target_directory, target_is_directory=True)
    file_link = folder / "alias.txt"
    file_link.symlink_to(target)
    collection = Collection(tmp_path / "knowledge.sqlite3")

    preview = preview_folder(folder, collection, sync=True)
    preview_rows = {row["path"]: row for row in preview["files"]}
    assert preview["supported"] == 1
    assert preview_rows["alias"]["status"] == "unsupported"
    assert preview_rows["alias.txt"]["status"] == "unsupported"

    result = import_folder(
        collection,
        folder,
        files=[Path("alias/guide.txt"), Path("alias.txt")],
    )

    assert result["imported"] == 0
    assert result["skipped"] == 2
    assert result["failed"] == 0
    assert [row["status"] for row in result["results"]] == ["skipped", "skipped"]
    assert collection.counts()["documents"] == 0


def test_sync_skips_symlink_loops_without_aborting_folder_preview(tmp_path):
    folder = tmp_path / "documents"
    folder.mkdir()
    first_link = folder / "first.txt"
    second_link = folder / "second.txt"
    first_link.symlink_to(second_link)
    second_link.symlink_to(first_link)
    collection = Collection(tmp_path / "knowledge.sqlite3")

    preview = preview_folder(folder, collection, sync=True)
    assert [(row["path"], row["status"]) for row in preview["files"]] == [
        ("first.txt", "unsupported"),
        ("second.txt", "unsupported"),
    ]
    assert all("无法解析符号链接" in row["reason"] for row in preview["files"])

    result = sync_folder(collection, folder)
    assert result["skipped"] == 2
    assert result["failed"] == 0
    assert [row["status"] for row in result["results"]] == ["skipped", "skipped"]
    assert collection.counts()["documents"] == 0


def test_sync_reports_changes_and_limits_deletion_to_folder_and_collection(tmp_path):
    database_path = tmp_path / "knowledge.sqlite3"
    folder = tmp_path / "library"
    sibling = tmp_path / "library-backup"
    (folder / "nested").mkdir(parents=True)
    sibling.mkdir()
    stable_path = folder / "stable.txt"
    revised_path = folder / "revised.txt"
    deleted_path = folder / "nested" / "deleted.txt"
    stable_path.write_text("The stablemarker remains unchanged.", encoding="utf-8")
    revised_path.write_text("The oldrevisionmarker describes the first edition.", encoding="utf-8")
    deleted_path.write_text("The deletedmarker describes a retired entry.", encoding="utf-8")
    (sibling / "backup.txt").write_text("The backupmarker is outside the library.", encoding="utf-8")

    database = Collection(database_path)
    database.create_collection("managed")
    database.create_collection("separate")
    managed = database.for_collection("managed")
    separate = database.for_collection("separate")
    import_folder(managed, folder)
    import_folder(managed, sibling)
    import_folder(separate, folder)
    stable_passage_id = managed.search("stablemarker")[0].id

    revised_path.write_text("The newrevisionmarker describes the second edition.", encoding="utf-8")
    deleted_path.unlink()
    (folder / "added.txt").write_text("The addedmarker is a new entry.", encoding="utf-8")

    preview = preview_folder(folder, managed, sync=True)
    preview_statuses = {row["path"]: row["status"] for row in preview["files"]}
    assert preview_statuses == {
        "added.txt": "new",
        "nested/deleted.txt": "deleted",
        "revised.txt": "update",
        "stable.txt": "unchanged",
    }
    assert (preview["added"], preview["updated"], preview["deleted"], preview["unchanged"]) == (
        1,
        1,
        1,
        1,
    )

    result = sync_folder(managed, folder)
    assert (result["added"], result["updated"], result["deleted"], result["unchanged"]) == (
        1,
        1,
        1,
        1,
    )
    assert (result["imported"], result["removed"], result["failed"]) == (2, 1, 0)
    result_statuses = {row["path"]: row["status"] for row in result["results"]}
    assert result_statuses == {
        "added.txt": "added",
        "nested/deleted.txt": "deleted",
        "revised.txt": "updated",
        "stable.txt": "unchanged",
    }
    assert managed.search("deletedmarker") == []
    assert managed.search("oldrevisionmarker") == []
    assert managed.search("newrevisionmarker")
    assert managed.search("addedmarker")
    assert managed.search("backupmarker")[0].path == str((sibling / "backup.txt").resolve())

    restarted_managed = Collection(database_path, "managed")
    restarted_separate = Collection(database_path, "separate")
    assert restarted_managed.search("deletedmarker") == []
    assert restarted_managed.search("oldrevisionmarker") == []
    assert restarted_managed.search("newrevisionmarker")
    assert restarted_managed.search("stablemarker")[0].id == stable_passage_id
    assert restarted_managed.search("backupmarker")
    assert restarted_separate.search("deletedmarker")


def test_sync_empty_directory_removes_old_index_without_changing_import_folder(tmp_path):
    database_path = tmp_path / "knowledge.sqlite3"
    folder = tmp_path / "emptying-library"
    source_directory = folder / "nested"
    source_directory.mkdir(parents=True)
    source = source_directory / "retired.txt"
    source.write_text("The legacyonlymarker belongs to this source.", encoding="utf-8")
    collection = Collection(database_path)

    imported = import_folder(collection, folder)
    assert imported["imported"] == 1
    source.unlink()
    source_directory.rmdir()

    ordinary_import = import_folder(collection, folder)
    assert ordinary_import["removed"] == 0
    assert ordinary_import["results"] == []
    assert collection.search("legacyonlymarker")

    result = sync_folder(collection, folder)
    assert (result["added"], result["updated"], result["deleted"]) == (0, 0, 1)
    assert (result["imported"], result["removed"], result["documents"], result["failed"]) == (
        0,
        1,
        0,
        0,
    )
    assert result["results"] == [
        {
            "path": "nested/retired.txt",
            "passages": 0,
            "status": "deleted",
            "reason": "源文件已删除，已移除索引",
        }
    ]
    assert collection.search("legacyonlymarker") == []

    repeated_sync = sync_folder(collection, folder)
    assert repeated_sync["results"] == []
    assert repeated_sync["removed"] == repeated_sync["deleted"] == 0


def test_sync_removes_replaced_file_index_without_following_external_symlink(tmp_path):
    database_path = tmp_path / "knowledge.sqlite3"
    folder = tmp_path / "library"
    external = tmp_path / "outside" / "external.txt"
    folder.mkdir()
    external.parent.mkdir()
    replaced_path = folder / "replaced.txt"
    replaced_path.write_text("The replacedmarker belongs to the old file.", encoding="utf-8")
    external.write_text("The externalmarker belongs outside the library.", encoding="utf-8")

    database = Collection(database_path)
    database.create_collection("managed")
    database.create_collection("separate")
    managed = database.for_collection("managed")
    separate = database.for_collection("separate")
    import_folder(managed, folder)
    import_folder(managed, external.parent)
    import_folder(separate, external.parent)
    replaced_path.unlink()
    replaced_path.symlink_to(external)

    preview = preview_folder(folder, managed, sync=True)
    assert [(row["path"], row["status"]) for row in preview["files"]] == [
        ("replaced.txt", "unsupported"),
        ("replaced.txt", "deleted"),
    ]
    assert preview["files"][0]["size"] == 0

    result = sync_folder(managed, folder)

    assert (result["deleted"], result["removed"], result["failed"]) == (1, 1, 0)
    assert managed.search("replacedmarker") == []
    managed_external_passages = managed.search("externalmarker")
    assert len(managed_external_passages) == 1
    assert managed_external_passages[0].path == str(external.resolve())
    external_passages = separate.search("externalmarker")
    assert len(external_passages) == 1
    assert external_passages[0].path == str(external.resolve())


def test_sync_does_not_remove_external_record_if_deleted_record_disappears_mid_sync(tmp_path):
    database_path = tmp_path / "knowledge.sqlite3"
    folder = tmp_path / "library"
    external = tmp_path / "outside" / "external.txt"
    folder.mkdir()
    external.parent.mkdir()
    replaced_path = folder / "replaced.txt"
    replaced_path.write_text("The replacedmarker belongs to the old file.", encoding="utf-8")
    external.write_text("The externalmarker belongs outside the library.", encoding="utf-8")

    database = Collection(database_path)
    database.create_collection("managed")
    managed = database.for_collection("managed")
    import_folder(managed, folder)
    import_folder(managed, external.parent)
    replaced_path.unlink()
    replaced_path.symlink_to(external)

    def remove_old_record_before_sync(current, completed, total):
        if completed == 0:
            managed.remove_document_by_stored_path(str(replaced_path))

    result = sync_folder(managed, folder, on_progress=remove_old_record_before_sync)

    assert (result["deleted"], result["removed"], result["failed"]) == (1, 0, 0)
    assert managed.search("replacedmarker") == []
    external_passages = managed.search("externalmarker")
    assert len(external_passages) == 1
    assert external_passages[0].path == str(external.resolve())


def test_sync_parse_failure_keeps_previous_index_and_continues(tmp_path):
    folder = tmp_path / "documents"
    folder.mkdir()
    damaged_path = folder / "recoverable.txt"
    steady_path = folder / "steady.txt"
    damaged_path.write_text("The preservedmarker remains available.", encoding="utf-8")
    steady_path.write_text("The steadymarker stays available.", encoding="utf-8")
    collection = Collection(tmp_path / "knowledge.sqlite3")
    initial = sync_folder(collection, folder)
    assert initial["added"] == 2
    old_passage = collection.search("preservedmarker")[0]
    old_record = collection.document_record(damaged_path)

    damaged_path.write_text("", encoding="utf-8")
    (folder / "new.txt").write_text("The independentnewmarker is indexed.", encoding="utf-8")

    result = sync_folder(collection, folder)
    assert (result["added"], result["updated"], result["deleted"], result["unchanged"]) == (
        1,
        0,
        0,
        1,
    )
    assert (result["failed"], result["documents"]) == (1, 3)
    rows = {row["path"]: row for row in result["results"]}
    assert rows["recoverable.txt"]["status"] == "failed"
    assert rows["recoverable.txt"]["reason"]
    assert rows["steady.txt"]["status"] == "unchanged"
    assert rows["new.txt"]["status"] == "added"
    assert [error["path"] for error in result["errors"]] == ["recoverable.txt"]
    assert collection.search("preservedmarker")[0].id == old_passage.id
    assert collection.document_record(damaged_path)["checksum"] == old_record["checksum"]
    assert collection.search("steadymarker")
    assert collection.search("independentnewmarker")


def test_sync_aborts_incomplete_scan_without_removing_existing_indexes(tmp_path, monkeypatch):
    folder = tmp_path / "documents"
    nested = folder / "restricted"
    nested.mkdir(parents=True)
    root_document = folder / "root.txt"
    nested_document = nested / "nested.txt"
    root_document.write_text("The rootretainedmarker stays indexed.", encoding="utf-8")
    nested_document.write_text("The nestedretainedmarker stays indexed.", encoding="utf-8")
    collection = Collection(tmp_path / "knowledge.sqlite3")
    initial = sync_folder(collection, folder)
    assert initial["added"] == 2

    original_scandir = folder_import_core.os.scandir

    def restricted_scandir(path):
        if Path(path) == nested:
            raise PermissionError("permission denied")
        return original_scandir(path)

    monkeypatch.setattr(folder_import_core.os, "scandir", restricted_scandir)

    with pytest.raises(ValueError, match="无法完整扫描文件夹"):
        sync_folder(collection, folder)

    assert collection.search("rootretainedmarker")
    assert collection.search("nestedretainedmarker")
