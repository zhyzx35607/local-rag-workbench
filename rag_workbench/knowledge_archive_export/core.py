"""Create and safely read portable ZIP archives of a collection's source files."""

from __future__ import annotations

import json
import re
import shutil
import zipfile
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from typing import Any

from local_rag.storage import Collection

_FORMAT = "local-rag-knowledge-archive"
_VERSION = 1
_MANIFEST = "manifest.json"
_MAX_MANIFEST_SIZE = 8 * 1024 * 1024
_MAX_FILE_SIZE = 512 * 1024 * 1024
_MAX_ARCHIVE_SIZE = 2 * 1024 * 1024 * 1024


def _safe_filename(value: str) -> str:
    """Keep the source basename while removing path separators and unsafe characters."""
    basename = value.replace("\\", "/").rsplit("/", 1)[-1]
    safe = re.sub(r"[^\w.() -]+", "_", basename, flags=re.UNICODE).strip(" .")
    return safe or "文档"


def _member_path(value: object) -> str:
    if not isinstance(value, str) or "\\" in value:
        raise ValueError("资料档案包含无效的文件路径")
    path = PurePosixPath(value)
    if path.is_absolute() or any(part in {"", ".", ".."} for part in path.parts):
        raise ValueError("资料档案包含不安全的文件路径")
    normalized = path.as_posix()
    if normalized != value or not normalized.startswith("documents/"):
        raise ValueError("资料档案包含不安全的文件路径")
    return normalized


def export_collection_archive(collection: Collection, output: str | Path) -> dict[str, Any]:
    """Write a ZIP containing original files and a readable JSON manifest."""
    archive_path = Path(output).expanduser().resolve()
    archive_path.parent.mkdir(parents=True, exist_ok=True)

    with collection._connect() as connection:
        collection_id = collection._collection_id(connection)
        rows = connection.execute(
            """SELECT id, path, title, file_type, modified_at, imported_at, metadata_json
               FROM documents WHERE collection_id = ? ORDER BY title, id""",
            (collection_id,),
        ).fetchall()

    manifest: dict[str, Any] = {
        "format": _FORMAT,
        "version": _VERSION,
        "collection": collection.collection_name,
        "exported_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "documents": [],
    }
    payloads: list[tuple[str, Path]] = []
    for index, row in enumerate(rows, start=1):
        original = Path(row["path"]).expanduser()
        if not original.is_file():
            raise ValueError(f"无法导出，原始资料不存在：{original.name}")
        filename = _safe_filename(original.name)
        member = f"documents/{index:04d}__{filename}"
        metadata = json.loads(row["metadata_json"] or "{}")
        if not isinstance(metadata, dict):
            metadata = {}
        manifest["documents"].append({
            "file": member,
            "filename": original.name,
            "title": row["title"],
            "file_type": row["file_type"],
            "source_url": str(metadata.get("source_url") or ""),
            "imported_at": row["imported_at"],
            "modified_at": row["modified_at"],
            "metadata": metadata,
        })
        payloads.append((member, original))

    with zipfile.ZipFile(archive_path, "w", compression=zipfile.ZIP_DEFLATED) as package:
        package.writestr(_MANIFEST, json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")
        for member, original in payloads:
            package.write(original, member)

    return {
        "archive": str(archive_path),
        "collection": collection.collection_name,
        "document_count": len(payloads),
    }


def import_collection_archive(
    archive: str | Path, destination: str | Path
) -> dict[str, Any]:
    """Validate a portable archive and extract files beneath ``destination``.

    Returned document entries keep both the local extraction path and the original
    filename/title/provenance for the caller to index and restore in collection metadata.
    """
    archive_path = Path(archive).expanduser().resolve()
    destination_path = Path(destination).expanduser().resolve()
    destination_path.mkdir(parents=True, exist_ok=True)

    try:
        with zipfile.ZipFile(archive_path) as package:
            infos = package.infolist()
            names = [info.filename for info in infos]
            if len(names) != len(set(names)):
                raise ValueError("资料档案中存在重复文件")
            total_size = 0
            for info in infos:
                if info.is_dir():
                    raise ValueError("资料档案包含无效的目录项")
                if info.filename == _MANIFEST and info.file_size > _MAX_MANIFEST_SIZE:
                    raise ValueError("资料档案清单超过可导入大小限制")
                if info.filename != _MANIFEST:
                    _member_path(info.filename)
                total_size += info.file_size
                if info.file_size > _MAX_FILE_SIZE or total_size > _MAX_ARCHIVE_SIZE:
                    raise ValueError("资料档案超过可导入大小限制")
            if _MANIFEST not in names:
                raise ValueError("资料档案缺少清单文件")
            if package.testzip() is not None:
                raise ValueError("资料档案中的文件已损坏")
            manifest = json.loads(package.read(_MANIFEST))
            if (
                not isinstance(manifest, dict)
                or manifest.get("format") != _FORMAT
                or manifest.get("version") != _VERSION
                or not isinstance(manifest.get("documents"), list)
            ):
                raise ValueError("不支持此资料档案格式")

            by_name = {info.filename: info for info in infos}
            available_names = set(by_name) - {_MANIFEST}
            referenced_names: set[str] = set()
            validated: list[dict[str, Any]] = []
            for item in manifest["documents"]:
                if not isinstance(item, dict):
                    raise ValueError("资料档案中的文档清单无效")
                member = _member_path(item.get("file"))
                if member not in by_name:
                    raise ValueError("资料档案中的原始文件缺失")
                if member in referenced_names:
                    raise ValueError("资料档案中存在重复的原始文件")
                referenced_names.add(member)
                filename = _safe_filename(str(item.get("filename") or Path(member).name))
                metadata = item.get("metadata")
                if not isinstance(metadata, dict):
                    metadata = {}
                source_url = str(item.get("source_url") or metadata.get("source_url") or "")
                validated.append({**item, "file": member, "filename": filename,
                                  "metadata": metadata, "source_url": source_url})
            if referenced_names != available_names:
                raise ValueError("资料档案中包含清单之外的文件")
            extracted = []
            with zipfile.ZipFile(archive_path) as package:
                for index, item in enumerate(validated, start=1):
                    target = destination_path / f"{index:04d}__{item['filename']}"
                    target.parent.mkdir(parents=True, exist_ok=True)
                    with target.open("xb") as output_file:
                        with package.open(item["file"]) as source_file:
                            shutil.copyfileobj(source_file, output_file)
                    extracted.append({
                        "path": str(target),
                        "filename": str(item.get("filename") or target.name),
                        "title": str(item.get("title") or item["filename"]),
                        "file_type": str(item.get("file_type") or Path(item["filename"]).suffix.lstrip(".")),
                        "source_url": item["source_url"],
                        "imported_at": str(item.get("imported_at") or ""),
                        "modified_at": str(item.get("modified_at") or ""),
                        "metadata": item["metadata"],
                    })
    except (zipfile.BadZipFile, json.JSONDecodeError, KeyError, OSError) as error:
        raise ValueError("无法读取资料档案，请确认 ZIP 文件完整") from error

    return {
        "collection": str(manifest.get("collection") or ""),
        "documents": extracted,
        "document_count": len(extracted),
    }
