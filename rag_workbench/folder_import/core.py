"""扫描本地文件夹，并逐文件复用现有文档解析与索引链路。"""

from __future__ import annotations

import hashlib
import os
import stat
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

from local_rag.ingest import SUPPORTED_SUFFIXES, import_path
from local_rag.storage import Collection


def _folder_path(root: str | Path) -> Path:
    folder = Path(root).expanduser().resolve()
    if not folder.is_dir():
        raise ValueError("请选择存在的本地资料文件夹")
    return folder


def _folder_files(folder: Path) -> list[Path]:
    files: list[Path] = []
    directories = [folder]
    try:
        while directories:
            with os.scandir(directories.pop()) as entries:
                for entry in entries:
                    if entry.is_dir(follow_symlinks=False):
                        directories.append(Path(entry.path))
                    elif entry.is_file(follow_symlinks=False) or entry.is_symlink():
                        files.append(Path(entry.path))
    except OSError as error:
        raise ValueError(f"无法完整扫描文件夹，请检查目录读取权限：{error}") from error
    return sorted(files)


def _path_contains_symlink(folder: Path, path: Path) -> bool:
    try:
        relative = path.relative_to(folder)
    except ValueError:
        return False

    current = folder
    for part in relative.parts:
        current /= part
        try:
            mode = current.lstat().st_mode
        except (FileNotFoundError, NotADirectoryError):
            return False
        if stat.S_ISLNK(mode):
            return True
    return False


def _selected_relative_paths(
    files: Sequence[str | os.PathLike[str]],
) -> list[Path]:
    if isinstance(files, (str, bytes, os.PathLike)):
        raise ValueError("导入文件必须使用文件夹内的相对路径清单")
    try:
        entries = iter(files)
    except TypeError as error:
        raise ValueError("导入文件必须使用文件夹内的相对路径清单") from error

    selected: list[Path] = []
    seen: set[str] = set()
    for relative in entries:
        if isinstance(relative, bytes) or not isinstance(relative, (str, os.PathLike)):
            raise ValueError("导入文件必须使用文件夹内的相对路径")
        try:
            value = os.fspath(relative)
        except TypeError as error:
            raise ValueError("导入文件必须使用文件夹内的相对路径") from error
        if not isinstance(value, str):
            raise ValueError("导入文件必须使用文件夹内的相对路径")

        path = Path(value)
        if not value or path.is_absolute() or ".." in path.parts or path == Path("."):
            raise ValueError("导入文件必须使用文件夹内的相对路径")
        normalized = path.as_posix()
        if normalized not in seen:
            seen.add(normalized)
            selected.append(path)
    return selected


def _deleted_files(folder: Path, collection: Collection) -> list[dict[str, Any]]:
    files: list[dict[str, Any]] = []
    for document in collection.documents():
        path = Path(document["path"])
        if not path.is_relative_to(folder):
            continue
        relative = path.relative_to(folder).as_posix()
        suffix = path.suffix.lower()
        item = {
            "path": relative,
            "relative_path": relative,
            "suffix": suffix,
            "file_type": suffix.lstrip("."),
            "size": 0,
            "status": "deleted",
            "reason": "源文件已删除，将移除索引",
        }
        try:
            current = folder
            parts = path.relative_to(folder).parts
            missing = False
            for index, part in enumerate(parts):
                current /= part
                try:
                    mode = current.lstat().st_mode
                except (FileNotFoundError, NotADirectoryError):
                    missing = True
                    break
                if stat.S_ISLNK(mode):
                    missing = True
                    break
                if index < len(parts) - 1 and not stat.S_ISDIR(mode):
                    missing = True
                    break
                if index == len(parts) - 1:
                    if stat.S_ISDIR(mode):
                        item.update(status="failed", reason="原文件路径现为目录，请检查后重新同步")
                    elif stat.S_ISREG(mode):
                        missing = False
                    else:
                        missing = True
            if not missing and item["status"] != "failed":
                continue
        except FileNotFoundError:
            pass
        except OSError as error:
            item.update(status="failed", reason=f"无法确认源文件状态：{error}")
        files.append(item)
    return files


def preview_folder(
    root: str | Path,
    collection: Collection | None = None,
    *,
    ocr: bool = False,
    sync: bool = False,
) -> dict[str, Any]:
    """递归列出文件及导入状态，预览期间不修改知识库。"""
    folder = _folder_path(root)
    files: list[dict[str, Any]] = []
    for path in _folder_files(folder):
        relative = path.relative_to(folder).as_posix()
        suffix = path.suffix.lower()
        item: dict[str, Any] = {
            "path": relative,
            "relative_path": relative,
            "suffix": suffix,
            "file_type": suffix.lstrip("."),
            "size": 0,
            "status": "new",
            "reason": "待导入",
        }
        try:
            if path.is_symlink():
                try:
                    outside = sync and not path.resolve().is_relative_to(folder)
                except (OSError, RuntimeError):
                    item.update(status="unsupported", reason="无法解析符号链接，已跳过")
                else:
                    reason = "跳过指向文件夹外的符号链接" if outside else "不支持符号链接，已跳过"
                    item.update(status="unsupported", reason=reason)
            elif sync and not path.resolve().is_relative_to(folder):
                item.update(status="unsupported", reason="跳过指向文件夹外的符号链接")
            elif suffix not in SUPPORTED_SUFFIXES:
                item.update(status="unsupported", reason="不支持的文件格式")
            else:
                item["size"] = path.stat().st_size
                if collection is not None:
                    existing = collection.document_record(path.resolve())
                    if existing:
                        checksum = hashlib.sha256(path.read_bytes())
                        if ocr and suffix == ".pdf":
                            checksum.update(b"\0local-rag-tesseract-ocr-v1")
                        incomplete_ocr = (
                            ocr
                            and suffix == ".pdf"
                            and existing.get("page_count") is not None
                            and existing["searchable_pages"] < existing["page_count"]
                        )
                        if existing["checksum"] == checksum.hexdigest() and not incomplete_ocr:
                            item.update(status="unchanged", reason="已索引且内容未变，将跳过")
                        else:
                            item.update(status="update", reason="资料已变化，将更新索引")
        except OSError as error:
            item.update(status="failed", reason=f"无法读取文件：{error}")
        files.append(item)

    if sync and collection is not None:
        files.extend(_deleted_files(folder, collection))
        files.sort(key=lambda item: item["path"])

    result = {
        "path": str(folder),
        "folder_name": folder.name,
        "files": files,
        "total": len(files),
        "supported": sum(
            item["suffix"] in SUPPORTED_SUFFIXES and item["status"] != "unsupported"
            for item in files
        ),
        "skipped": sum(item["status"] in {"unchanged", "unsupported"} for item in files),
        "failed": sum(item["status"] == "failed" for item in files),
        "pending": sum(item["status"] in {"new", "update", "deleted"} for item in files),
    }
    if sync:
        result.update(
            sync=True,
            added=sum(item["status"] == "new" for item in files),
            updated=sum(item["status"] == "update" for item in files),
            deleted=sum(item["status"] == "deleted" for item in files),
            unchanged=sum(item["status"] == "unchanged" for item in files),
        )
        result["removed"] = result["deleted"]
    return result


def import_folder(
    collection: Collection,
    root: str | Path,
    on_progress: Callable[[str, int, int], None] | None = None,
    *,
    ocr: bool = False,
    files: Sequence[str | os.PathLike[str]] | None = None,
    on_page_progress: Callable[[str, int, int, int, int], None] | None = None,
) -> dict[str, Any]:
    """导入预览中的相对路径清单，返回每份资料的成功、跳过或失败结果。"""
    folder = _folder_path(root)
    if files is None:
        selected = _folder_files(folder)
    else:
        selected = [folder / path for path in _selected_relative_paths(files)]

    imported = unchanged = skipped = failed = passage_count = 0
    errors: list[dict[str, str]] = []
    results: list[dict[str, Any]] = []
    if on_progress:
        on_progress("", 0, len(selected))

    for completed, path in enumerate(selected, start=1):
        relative = path.relative_to(folder).as_posix()
        item: dict[str, Any] = {"path": relative, "passages": 0}
        try:
            if path.suffix.lower() not in SUPPORTED_SUFFIXES:
                skipped += 1
                item.update(status="skipped", reason="不支持的文件格式")
            elif _path_contains_symlink(folder, path) or not path.resolve().is_relative_to(folder):
                skipped += 1
                item.update(status="skipped", reason="不支持文件夹内的符号链接")
            elif not path.is_file():
                raise ValueError("文件已移走或无法读取，请重新扫描")
            else:
                result = import_path(
                    collection,
                    path,
                    ocr=ocr,
                    on_page_progress=on_page_progress,
                )
                if result["errors"]:
                    raise ValueError(result["errors"][0]["error"])
                if result["unchanged"]:
                    unchanged += 1
                    skipped += 1
                    item.update(status="skipped", reason="已索引且内容未变")
                else:
                    imported += int(result["imported"])
                    item["passages"] = int(result["passages"])
                    passage_count += item["passages"]
                    item.update(status="success", reason="已导入并建立索引")
        except (OSError, ValueError, RuntimeError) as error:
            failed += 1
            item.update(status="failed", reason=f"导入失败：{error}")
            errors.append({"path": relative, "error": str(error)})
        results.append(item)
        if on_progress:
            on_progress(relative, completed, len(selected))

    return {
        "imported": imported,
        "unchanged": unchanged,
        "skipped": skipped,
        "failed": failed,
        "removed": 0,
        "documents": collection.counts()["documents"],
        "passages": passage_count,
        "errors": errors,
        "results": results,
    }


def sync_folder(
    collection: Collection,
    root: str | Path,
    on_progress: Callable[[str, int, int], None] | None = None,
    *,
    ocr: bool = False,
    on_page_progress: Callable[[str, int, int, int, int], None] | None = None,
) -> dict[str, Any]:
    """完整同步本地目录，仅清理当前知识库中该目录下已删除的资料。"""
    folder = _folder_path(root)
    preview = preview_folder(folder, collection, ocr=ocr, sync=True)
    added = updated = unchanged = skipped = failed = removed = deleted = passage_count = 0
    errors: list[dict[str, str]] = []
    results: list[dict[str, Any]] = []
    total = len(preview["files"])
    if on_progress:
        on_progress("", 0, total)

    for completed, source in enumerate(preview["files"], start=1):
        relative = source["path"]
        path = folder / relative
        item: dict[str, Any] = {"path": relative, "passages": 0}
        try:
            if source["status"] == "unsupported":
                skipped += 1
                item.update(status="skipped", reason=source["reason"])
            elif source["status"] == "failed":
                raise ValueError(source["reason"])
            elif source["status"] == "deleted":
                current = folder
                parts = path.relative_to(folder).parts
                missing = False
                for index, part in enumerate(parts):
                    current /= part
                    try:
                        mode = current.lstat().st_mode
                    except (FileNotFoundError, NotADirectoryError):
                        missing = True
                        break
                    if stat.S_ISLNK(mode):
                        missing = True
                        break
                    if index < len(parts) - 1 and not stat.S_ISDIR(mode):
                        missing = True
                        break
                    if index == len(parts) - 1 and not missing:
                        if stat.S_ISDIR(mode):
                            raise ValueError("源文件已变为目录，请检查后重新同步")
                        if stat.S_ISREG(mode):
                            raise ValueError("源文件状态已变化，请重新同步")
                removed += int(collection.remove_document_by_stored_path(str(path))["removed"])
                deleted += 1
                item.update(status="deleted", reason="源文件已删除，已移除索引")
            else:
                if (
                    _path_contains_symlink(folder, path)
                    or not path.resolve().is_relative_to(folder)
                    or not path.is_file()
                ):
                    raise ValueError("源文件已移走或超出同步目录，请重新扫描")
                existing = collection.document_record(path)
                result = import_path(collection, path, ocr=ocr, on_page_progress=on_page_progress)
                if result["errors"]:
                    raise ValueError(result["errors"][0]["error"])
                if result["unchanged"]:
                    unchanged += 1
                    skipped += 1
                    item.update(status="unchanged", reason="已索引且内容未变")
                else:
                    if existing is None:
                        added += int(result["imported"])
                        item.update(status="added", reason="新增资料已建立索引")
                    else:
                        updated += int(result["imported"])
                        item.update(status="updated", reason="已更新资料并替换旧索引")
                    item["passages"] = int(result["passages"])
                    passage_count += item["passages"]
        except (OSError, ValueError, RuntimeError) as error:
            failed += 1
            item.update(status="failed", reason=f"同步失败：{error}")
            errors.append({"path": relative, "error": str(error)})
        results.append(item)
        if on_progress:
            on_progress(relative, completed, total)

    return {
        "sync": True,
        "added": added,
        "updated": updated,
        "deleted": deleted,
        "imported": added + updated,
        "unchanged": unchanged,
        "skipped": skipped,
        "failed": failed,
        "removed": removed,
        "documents": collection.counts()["documents"],
        "passages": passage_count,
        "errors": errors,
        "results": results,
    }
