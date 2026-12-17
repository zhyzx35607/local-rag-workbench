"""Create and safely read portable ZIP archives of a collection's source files."""

from __future__ import annotations

from collections.abc import Sequence
import json
import math
import re
import shutil
import tempfile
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


def _validated_document_ids(document_ids: Sequence[int] | None) -> set[int] | None:
    if document_ids is None:
        return None
    if not isinstance(document_ids, Sequence) or isinstance(document_ids, (str, bytes)):
        raise ValueError("所选资料 ID 列表无效")
    selected: set[int] = set()
    for document_id in document_ids:
        if isinstance(document_id, bool) or not isinstance(document_id, int) or document_id <= 0:
            raise ValueError("资料 ID 无效")
        if document_id in selected:
            raise ValueError("所选资料 ID 重复")
        selected.add(document_id)
    return selected


def export_collection_archive(
    collection: Collection,
    output: str | Path,
    document_ids: Sequence[int] | None = None,
) -> dict[str, Any]:
    """Write a ZIP of all collection files or selected documents."""
    selected_document_ids = _validated_document_ids(document_ids)
    archive_path = Path(output).expanduser().resolve()

    with collection._connect() as connection:
        collection_id = collection._collection_id(connection)
        rows = connection.execute(
            """SELECT id, path, title, file_type, modified_at, imported_at, metadata_json,
                      ocr_pages
               FROM documents WHERE collection_id = ? ORDER BY title, id""",
            (collection_id,),
        ).fetchall()
        if selected_document_ids is None:
            table_rows = connection.execute(
                """SELECT filename, format, path, metadata_json, imported_at
                   FROM collection_tables WHERE collection_id = ? ORDER BY filename COLLATE NOCASE""",
                (collection_id,),
            ).fetchall()
        else:
            available_document_ids = {row["id"] for row in rows}
            if not selected_document_ids.issubset(available_document_ids):
                raise ValueError("所选资料不属于此知识库")
            rows = [row for row in rows if row["id"] in selected_document_ids]
            table_rows = []
        audio_segments_by_document: dict[int, list[dict[str, Any]]] = {}
        table_exists = connection.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='audio_segments'"
        ).fetchone()
        if table_exists:
            audio_rows = connection.execute(
                """SELECT p.document_id, p.content, p.location,
                          a.start_seconds, a.end_seconds, a.segment_index
                   FROM audio_segments a JOIN passages p ON p.id = a.passage_id
                   JOIN documents d ON d.id = p.document_id
                   WHERE d.collection_id = ? ORDER BY p.document_id, a.segment_index""",
                (collection_id,),
            ).fetchall()
            for audio_row in audio_rows:
                if (
                    selected_document_ids is not None
                    and audio_row["document_id"] not in selected_document_ids
                ):
                    continue
                audio_segments_by_document.setdefault(audio_row["document_id"], []).append({
                    "text": audio_row["content"],
                    "location": audio_row["location"],
                    "start": audio_row["start_seconds"],
                    "end": audio_row["end_seconds"],
                    "index": audio_row["segment_index"],
                })

    archive_path.parent.mkdir(parents=True, exist_ok=True)
    manifest: dict[str, Any] = {
        "format": _FORMAT,
        "version": _VERSION,
        "collection": collection.collection_name,
        "exported_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "documents": [],
        "tables": [],
    }
    payloads: list[tuple[str, Path]] = []
    payload_size = 0
    for group, records in (("documents", rows), ("tables", table_rows)):
        for row in records:
            original = Path(row["path"]).expanduser()
            if not original.is_file():
                raise ValueError(f"无法导出，原始资料不存在：{original.name}")
            if original.resolve() == archive_path:
                raise ValueError("资料档案的保存位置不能覆盖原始资料")
            file_size = original.stat().st_size
            if file_size > _MAX_FILE_SIZE:
                raise ValueError("原始资料超过资料档案的单文件大小限制")
            payload_size += file_size
            if payload_size > _MAX_ARCHIVE_SIZE:
                raise ValueError("原始资料总量超过资料档案的大小限制")
            metadata = json.loads(row["metadata_json"] or "{}")
            if not isinstance(metadata, dict):
                metadata = {}
            filename = (
                str(row["filename"]) if group == "tables"
                else str(metadata.get("original_filename") or original.name)
            )
            member = f"documents/{len(payloads) + 1:04d}/{_safe_filename(filename)}"
            entry = {
                "file": member,
                "filename": filename,
                "source_path": str(metadata.get("source_path") or original),
                "imported_at": row["imported_at"],
                "metadata": metadata,
            }
            if group == "documents":
                entry.update({
                    "title": row["title"],
                    "file_type": row["file_type"],
                    "source_url": str(metadata.get("source_url") or ""),
                    "modified_at": row["modified_at"],
                    "ocr_pages": row["ocr_pages"],
                })
                if audio_segments_by_document.get(row["id"]):
                    entry["audio_segments"] = audio_segments_by_document[row["id"]]
            else:
                entry["format"] = row["format"]
            manifest[group].append(entry)
            payloads.append((member, original))
    manifest["document_count"] = len(manifest["documents"])
    manifest["table_count"] = len(manifest["tables"])
    manifest_text = json.dumps(manifest, ensure_ascii=False, indent=2) + "\n"
    manifest_size = len(manifest_text.encode("utf-8"))
    if manifest_size > _MAX_MANIFEST_SIZE:
        raise ValueError("资料档案清单超过可导出大小限制")
    if payload_size + manifest_size > _MAX_ARCHIVE_SIZE:
        raise ValueError("原始资料总量超过资料档案的大小限制")

    temporary_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(dir=archive_path.parent, suffix=".zip", delete=False) as temporary:
            temporary_path = Path(temporary.name)
            with zipfile.ZipFile(temporary, "w", compression=zipfile.ZIP_DEFLATED) as package:
                package.writestr(_MANIFEST, manifest_text)
                for member, original in payloads:
                    package.write(original, member)
        temporary_path.replace(archive_path)
    finally:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)

    return {
        "archive": str(archive_path),
        "collection": collection.collection_name,
        "document_count": manifest["document_count"],
        "table_count": manifest["table_count"],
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
    created_files: list[Path] = []
    created_directories: list[Path] = []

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
                or not isinstance(manifest.get("tables", []), list)
            ):
                raise ValueError("不支持此资料档案格式")

            by_name = {info.filename: info for info in infos}
            available_names = set(by_name) - {_MANIFEST}
            referenced_names: set[str] = set()
            table_filenames: set[str] = set()
            validated: list[tuple[str, dict[str, Any]]] = []
            for group in ("documents", "tables"):
                for item in manifest.get(group, []):
                    if not isinstance(item, dict):
                        raise ValueError("资料档案中的资料清单无效")
                    member = _member_path(item.get("file"))
                    if member not in by_name:
                        raise ValueError("资料档案中的原始文件缺失")
                    if member in referenced_names:
                        raise ValueError("资料档案中存在重复的原始文件")
                    referenced_names.add(member)
                    filename = str(item.get("filename") or Path(member).name)
                    metadata = item.get("metadata", {})
                    if not isinstance(metadata, dict):
                        if group == "tables":
                            raise ValueError("资料档案中的表格元数据无效")
                        metadata = {}
                    entry = {**item, "file": member, "filename": filename, "metadata": metadata}
                    if group == "tables":
                        if not isinstance(item.get("filename"), str) or not item["filename"].strip():
                            raise ValueError("资料档案中的表格文件名无效")
                        file_format = str(item.get("format") or "").casefold()
                        if file_format not in {"csv", "xlsx"} or Path(filename).suffix.casefold() != f".{file_format}":
                            raise ValueError("资料档案中的表格格式无效")
                        # SQLite NOCASE only folds ASCII letters in collection_tables.
                        normalized_filename = filename.translate(
                            str.maketrans("ABCDEFGHIJKLMNOPQRSTUVWXYZ", "abcdefghijklmnopqrstuvwxyz")
                        )
                        if normalized_filename in table_filenames:
                            raise ValueError("资料档案中存在同名表格")
                        table_filenames.add(normalized_filename)
                        entry["format"] = file_format
                        validated.append((group, entry))
                        continue
                    entry["source_url"] = str(item.get("source_url") or metadata.get("source_url") or "")
                    ocr_pages = item.get("ocr_pages", 0)
                    if not isinstance(ocr_pages, int) or ocr_pages < 0:
                        raise ValueError("资料档案中的 OCR 页数无效")
                    audio_segments = item.get("audio_segments", [])
                    if not isinstance(audio_segments, list):
                        raise ValueError("资料档案中的音频转录片段无效")
                    validated_segments: list[dict[str, Any]] = []
                    for segment in audio_segments:
                        if not isinstance(segment, dict):
                            raise ValueError("资料档案中的音频转录片段无效")
                        text = str(segment.get("text") or "").strip()
                        if not text:
                            raise ValueError("资料档案中的音频转录片段缺少文本")
                        try:
                            start = float(segment["start"])
                            end = float(segment["end"])
                            segment_index = int(segment["index"])
                        except (KeyError, TypeError, ValueError, OverflowError) as error:
                            raise ValueError("资料档案中的音频时间戳无效") from error
                        if (
                            not math.isfinite(start)
                            or not math.isfinite(end)
                            or start < 0
                            or end < start
                            or segment_index < 0
                        ):
                            raise ValueError("资料档案中的音频时间戳无效")
                        validated_segments.append({
                            "text": text,
                            "location": str(segment.get("location") or ""),
                            "start": start,
                            "end": end,
                            "index": segment_index,
                        })
                    entry["ocr_pages"] = ocr_pages
                    entry["audio_segments"] = validated_segments
                    validated.append((group, entry))
            if referenced_names != available_names:
                raise ValueError("资料档案中包含清单之外的文件")
            extracted: dict[str, list[dict[str, Any]]] = {"documents": [], "tables": []}
            for index, (group, item) in enumerate(validated, start=1):
                target = destination_path / f"{index:04d}" / _safe_filename(item["filename"])
                if not target.parent.exists():
                    target.parent.mkdir()
                    created_directories.append(target.parent)
                if not target.parent.resolve().is_relative_to(destination_path):
                    raise ValueError("资料档案的目标目录包含不安全的路径")
                with target.open("xb") as output_file:
                    created_files.append(target)
                    with package.open(item["file"]) as source_file:
                        shutil.copyfileobj(source_file, output_file)
                entry = {
                    "path": str(target),
                    "filename": item["filename"],
                    "source_path": str(item.get("source_path") or ""),
                    "imported_at": str(item.get("imported_at") or ""),
                    "metadata": item["metadata"],
                }
                if group == "documents":
                    entry.update({
                        "title": str(item.get("title") or item["filename"]),
                        "file_type": str(item.get("file_type") or Path(item["filename"]).suffix.lstrip(".")),
                        "source_url": item["source_url"],
                        "modified_at": str(item.get("modified_at") or ""),
                        "ocr_pages": item["ocr_pages"],
                        "audio_segments": item["audio_segments"],
                    })
                else:
                    entry["format"] = item["format"]
                extracted[group].append(entry)
    except (ValueError, zipfile.BadZipFile, KeyError, OSError, RuntimeError, NotImplementedError) as error:
        for path in reversed(created_files):
            path.unlink(missing_ok=True)
        for path in reversed(created_directories):
            path.rmdir()
        if isinstance(error, ValueError):
            raise
        raise ValueError("无法读取资料档案，请确认 ZIP 文件完整") from error

    return {
        "collection": str(manifest.get("collection") or ""),
        "documents": extracted["documents"],
        "document_count": len(extracted["documents"]),
        "tables": extracted["tables"],
        "table_count": len(extracted["tables"]),
    }
