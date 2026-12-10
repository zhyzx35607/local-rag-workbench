"""扫描、预览并导入 Obsidian Markdown 知识库。"""

from __future__ import annotations

import hashlib
import re
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import yaml

from local_rag.ingest import _markdown_passages
from local_rag.storage import Collection

_MARKDOWN_SUFFIXES = {".md", ".markdown"}
_SKIPPED_VAULT_DIRS = {".obsidian", ".trash"}
_TAG_RE = re.compile(r"(?<![\w/#])#([\w-]+(?:/[\w-]+)*)", re.UNICODE)
_FENCE_RE = re.compile(r"^\s*(```+|~~~+)")


def _vault_path(root: str | Path) -> Path:
    selected = Path(root).expanduser().resolve()
    if not selected.exists():
        raise ValueError(f"找不到笔记库：{selected}")
    if not selected.is_dir():
        raise ValueError("请选择 Obsidian 笔记库文件夹")
    return selected


def _note_files(vault: Path) -> list[Path]:
    return sorted(
        path
        for path in vault.rglob("*")
        if path.is_file()
        and path.suffix.lower() in _MARKDOWN_SUFFIXES
        and not (_SKIPPED_VAULT_DIRS & set(path.relative_to(vault).parts))
    )


def _frontmatter(text: str) -> tuple[dict[str, Any], str]:
    lines = text.splitlines(keepends=True)
    if not lines or lines[0].strip() != "---":
        return {}, text
    closing = next(
        (index for index in range(1, len(lines)) if lines[index].strip() in {"---", "..."}),
        None,
    )
    if closing is None:
        return {}, text
    try:
        value = yaml.safe_load("".join(lines[1:closing])) or {}
    except yaml.YAMLError:
        value = {}
    body = "".join(lines[closing + 1 :])
    return (value if isinstance(value, dict) else {}), body


def _tag_values(value: Any) -> list[str]:
    if isinstance(value, str):
        values = re.split(r"[\s,]+", value.strip())
    elif isinstance(value, (list, tuple, set)):
        values = [str(item) for item in value if isinstance(item, (str, int, float))]
    else:
        values = []
    return [tag.strip().lstrip("#").strip("/") for tag in values if tag.strip(" #/")]


def _note_details(path: Path, vault: Path) -> dict[str, Any]:
    relative = path.relative_to(vault)
    text = path.read_text(encoding="utf-8", errors="replace")
    frontmatter, body = _frontmatter(text)
    tags = _tag_values(frontmatter.get("tags"))
    in_code_fence = False
    fence = ""
    for line in body.splitlines():
        fence_match = _FENCE_RE.match(line)
        if fence_match:
            marker = fence_match.group(1)
            if not in_code_fence:
                in_code_fence = True
                fence = marker[:3]
            elif marker.startswith(fence):
                in_code_fence = False
            continue
        if not in_code_fence:
            tags.extend(_TAG_RE.findall(line))

    unique_tags: list[str] = []
    seen: set[str] = set()
    for tag in tags:
        normalized = tag.strip().lstrip("#").strip("/")
        key = normalized.casefold()
        if normalized and key not in seen:
            unique_tags.append(normalized)
            seen.add(key)

    folders = list(relative.parent.parts) if relative.parent != Path(".") else []
    configured_title = frontmatter.get("title")
    title = configured_title.strip() if isinstance(configured_title, str) else ""
    return {
        "path": relative.as_posix(),
        "source_path": str(path.resolve()),
        "title": title or path.stem,
        "folder": "/".join(folders),
        "folders": folders,
        "tags": unique_tags,
        "body": body,
        "checksum": hashlib.sha256(path.read_bytes()).hexdigest(),
    }


def preview_vault(
    root: str | Path, collection: Collection | None = None
) -> dict[str, Any]:
    """预览笔记库的目录与标签映射，可选标记其在目标知识库中的状态。"""
    vault = _vault_path(root)
    files: list[dict[str, Any]] = []
    all_tags: set[str] = set()
    all_folders: set[str] = set()
    for path in _note_files(vault):
        note = _note_details(path, vault)
        existing = collection.document_record(note["source_path"]) if collection else None
        if existing is None:
            status = "new"
        elif existing.get("checksum") == note["checksum"]:
            status = "unchanged"
        else:
            status = "update"
        files.append({
            "path": note["path"],
            "title": note["title"],
            "folder": note["folder"],
            "folders": note["folders"],
            "tags": note["tags"],
            "status": status,
        })
        all_tags.update(note["tags"])
        all_folders.update(
            "/".join(note["folders"][:index])
            for index in range(1, len(note["folders"]) + 1)
        )
    return {
        "vault": str(vault),
        "vault_name": vault.name,
        "files": files,
        "counts": {
            "files": len(files),
            "folders": len(all_folders),
            "tags": len(all_tags),
        },
    }


def import_vault(
    collection: Collection,
    root: str | Path,
    on_progress: Callable[[str, int, int], None] | None = None,
) -> dict[str, Any]:
    """将笔记库 Markdown 导入当前知识库，并在文档元数据中保存文件夹与标签。"""
    vault = _vault_path(root)
    files = _note_files(vault)
    imported = unchanged = passage_count = 0
    errors: list[dict[str, str]] = []
    if on_progress:
        on_progress("", 0, len(files))

    for completed, path in enumerate(files, start=1):
        relative_path = path.relative_to(vault).as_posix()
        try:
            note = _note_details(path, vault)
            stat = path.stat()
            modified_at = datetime.fromtimestamp(
                stat.st_mtime, timezone.utc
            ).isoformat(timespec="seconds")
            metadata = {
                "obsidian": True,
                "vault": vault.name,
                "folder": note["folder"],
                "folders": note["folders"],
                "tags": note["tags"],
            }
            existing = collection.document_record(note["source_path"])
            if existing and existing["checksum"] == note["checksum"]:
                collection.update_document_metadata(
                    note["source_path"],
                    modified_at,
                    stat.st_mtime_ns,
                    stat.st_size,
                    metadata=metadata,
                )
                unchanged += 1
            else:
                passages = _markdown_passages(note["body"])
                if not passages:
                    raise ValueError("笔记没有可检索的正文")
                collection.add_document(
                    note["source_path"],
                    note["title"],
                    path.suffix.lower().lstrip("."),
                    passages,
                    modified_at=modified_at,
                    mtime_ns=stat.st_mtime_ns,
                    size=stat.st_size,
                    checksum=note["checksum"],
                    metadata=metadata,
                )
                imported += 1
                passage_count += len(passages)
        except (OSError, ValueError, yaml.YAMLError) as error:
            errors.append({"path": relative_path, "error": str(error)})
        if on_progress:
            on_progress(relative_path, completed, len(files))

    return {
        "imported": imported,
        "unchanged": unchanged,
        "removed": 0,
        "documents": collection.counts()["documents"],
        "passages": passage_count,
        "errors": errors,
    }
