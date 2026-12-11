"""扫描本地文件夹，并逐文件复用现有文档解析与索引链路。"""

from __future__ import annotations

import hashlib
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
    return sorted(path for path in folder.rglob("*") if path.is_file())


def preview_folder(
    root: str | Path,
    collection: Collection | None = None,
    *,
    ocr: bool = False,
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
            item["size"] = path.stat().st_size
            if suffix not in SUPPORTED_SUFFIXES:
                item.update(status="unsupported", reason="不支持的文件格式")
            elif collection is not None:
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

    return {
        "path": str(folder),
        "folder_name": folder.name,
        "files": files,
        "total": len(files),
        "supported": sum(item["suffix"] in SUPPORTED_SUFFIXES for item in files),
        "skipped": sum(item["status"] in {"unchanged", "unsupported"} for item in files),
        "failed": sum(item["status"] == "failed" for item in files),
        "pending": sum(item["status"] in {"new", "update"} for item in files),
    }


def import_folder(
    collection: Collection,
    root: str | Path,
    on_progress: Callable[[str, int, int], None] | None = None,
    *,
    ocr: bool = False,
    files: Sequence[str] | None = None,
    on_page_progress: Callable[[str, int, int, int, int], None] | None = None,
) -> dict[str, Any]:
    """导入预览中的相对路径清单，返回每份资料的成功、跳过或失败结果。"""
    folder = _folder_path(root)
    if files is None:
        selected = _folder_files(folder)
    else:
        selected = []
        for relative in dict.fromkeys(files):
            path = Path(relative)
            if path.is_absolute() or ".." in path.parts or path == Path("."):
                raise ValueError("导入文件必须使用文件夹内的相对路径")
            selected.append(folder / path)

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
