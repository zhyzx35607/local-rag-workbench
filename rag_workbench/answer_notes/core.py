"""保存问答和引用快照，按可见内容搜索并导出 Markdown。"""

from __future__ import annotations

import html
import json
import re
import sqlite3
from collections.abc import Mapping
from datetime import datetime, timezone
from typing import Any
from urllib.parse import urljoin

from local_rag.storage import Collection


def _connection(collection: Collection) -> sqlite3.Connection:
    connection = collection._connect()
    connection.execute(
        """CREATE TABLE IF NOT EXISTS answer_notes (
            id INTEGER PRIMARY KEY,
            collection_id INTEGER NOT NULL REFERENCES collections(id) ON DELETE CASCADE,
            title TEXT NOT NULL,
            question TEXT NOT NULL,
            answer TEXT NOT NULL,
            mode TEXT NOT NULL DEFAULT '',
            sources_json TEXT NOT NULL,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )"""
    )
    connection.execute(
        "CREATE INDEX IF NOT EXISTS answer_notes_collection_updated "
        "ON answer_notes(collection_id, updated_at DESC)"
    )
    return connection


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def _note(row: sqlite3.Row, collection: Collection) -> dict[str, Any]:
    return {
        **{key: row[key] for key in (
            "id", "title", "question", "answer", "mode", "created_at", "updated_at"
        )},
        "collection": collection.collection_name,
        "sources": json.loads(row["sources_json"]),
    }


def create_note(
    collection: Collection,
    question: str,
    answer: str,
    sources: list[Mapping[str, Any]],
    *,
    title: str = "",
    mode: str = "",
) -> dict[str, Any]:
    """保存完整回答和所选出处，保留原文及用户选中的引用子串。"""
    question, answer = question.strip(), answer.strip()
    if not question or not answer:
        raise ValueError("请先完成提问，问题和回答不能为空。")
    if not isinstance(sources, list) or any(not isinstance(source, Mapping) for source in sources):
        raise ValueError("引用来源格式无效。")
    snapshots = []
    citation_indices: set[int] = set()
    for index, source in enumerate(sources, start=1):
        snapshot = dict(source)
        selected = snapshot.get("selected_excerpt")
        if selected is not None:
            if not isinstance(selected, str) or not selected.strip():
                raise ValueError("选中的引用片段不能为空。")
            selected = selected.strip()
            if selected not in str(snapshot.get("excerpt") or snapshot.get("content") or ""):
                raise ValueError("选中的引用片段不在原文中，请重新选择。")
            snapshot["selected_excerpt"] = selected
        citation_index = snapshot.get("citation_index", index)
        if isinstance(citation_index, bool) or not isinstance(citation_index, int) or citation_index < 1:
            raise ValueError("引用编号无效。")
        if citation_index in citation_indices:
            raise ValueError("引用编号不能重复。")
        citation_indices.add(citation_index)
        snapshot["citation_index"] = citation_index
        snapshots.append(snapshot)
    timestamp = _now()
    with _connection(collection) as connection:
        cursor = connection.execute(
            """INSERT INTO answer_notes
               (collection_id, title, question, answer, mode, sources_json, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                collection._collection_id(connection), title.strip() or question,
                question, answer, mode.strip(),
                json.dumps(snapshots, ensure_ascii=False), timestamp, timestamp,
            ),
        )
        row = connection.execute(
            "SELECT * FROM answer_notes WHERE id=?", (cursor.lastrowid,)
        ).fetchone()
    return _note(row, collection)


def list_notes(collection: Collection, query: str = "") -> list[dict[str, Any]]:
    """按标题、问题、答案与所选引用匹配所有搜索词，最近编辑的笔记优先。"""
    with _connection(collection) as connection:
        rows = connection.execute(
            """SELECT * FROM answer_notes WHERE collection_id=?
               ORDER BY updated_at DESC, id DESC""",
            (collection._collection_id(connection),),
        ).fetchall()
    notes = [_note(row, collection) for row in rows]
    terms = query.casefold().split()
    if not terms:
        return notes
    matches = []
    for note in notes:
        text = [str(note[field]) for field in ("title", "question", "answer")]
        for source in note["sources"]:
            text.extend(str(source.get(field) or "") for field in (
                "title", "document", "file", "location"
            ))
            text.append(str(source.get("selected_excerpt") or source.get("excerpt") or ""))
        searchable = "\n".join(text).casefold()
        if all(term in searchable for term in terms):
            matches.append(note)
    return matches


def get_note(collection: Collection, note_id: int) -> dict[str, Any] | None:
    """读取当前知识库中的一条笔记。"""
    with _connection(collection) as connection:
        row = connection.execute(
            "SELECT * FROM answer_notes WHERE id=? AND collection_id=?",
            (note_id, collection._collection_id(connection)),
        ).fetchone()
    return _note(row, collection) if row is not None else None


def update_note(collection: Collection, note_id: int, *, title: str) -> dict[str, Any] | None:
    """修改笔记标题，保留保存时的问题、答案和引用。"""
    if not title.strip():
        raise ValueError("笔记标题不能为空。")
    with _connection(collection) as connection:
        cursor = connection.execute(
            "UPDATE answer_notes SET title=?, updated_at=? WHERE id=? AND collection_id=?",
            (title.strip(), _now(), note_id, collection._collection_id(connection)),
        )
    return get_note(collection, note_id) if cursor.rowcount else None


def delete_note(collection: Collection, note_id: int) -> bool:
    """删除笔记，保留知识库原始资料。"""
    with _connection(collection) as connection:
        cursor = connection.execute(
            "DELETE FROM answer_notes WHERE id=? AND collection_id=?",
            (note_id, collection._collection_id(connection)),
        )
    return cursor.rowcount > 0


def _label(value: Any) -> str:
    return re.sub(r"([\\`*_{}\[\]])", r"\\\1", html.escape(str(value), quote=False))


def render_note_markdown(note: Mapping[str, Any], base_url: str = "") -> str:
    """导出问题、完整答案及所选引用，保留原编号和文档定位信息。"""
    sources = note.get("sources", [])
    answer = str(note.get("answer") or "")
    links = {
        source.get("citation_index", index): urljoin(base_url, str(source["url"]))
        for index, source in enumerate(sources, start=1) if source.get("url")
    }
    if note.get("mode") != "extractive":
        answer = re.sub(
            r"\[(\d+)\](?!\()",
            lambda match: f"[{match[1]}](<{links[int(match[1])]}>)"
            if int(match[1]) in links else match[0],
            answer,
        )
    lines = [
        f"# {_label(str(note.get('title') or note.get('question') or '知识笔记').replace(chr(10), ' '))}",
        "", f"**知识库：** {_label(note.get('collection') or 'default')}",
        "", f"**保存时间：** {note.get('created_at') or ''}",
        "", "## 问题", "", str(note.get("question") or ""),
        "", "## 答案", "", answer, "", "## 所选引用与来源", "",
    ]
    if not sources:
        lines.extend(("本条笔记未选择引用。", ""))
    for index, source in enumerate(sources, start=1):
        number = source.get("citation_index", index)
        title = _label(source.get("title") or source.get("document") or f"来源 {number}")
        heading = f"[{title}](<{links[number]}>)" if number in links else title
        lines.extend((f"### [{number}] {heading}", ""))
        for label, field in (("原始文档", "file"), ("位置", "location"), ("页码", "page")):
            if source.get(field) is not None and source[field] != "":
                lines.extend((f"**{label}：** {_label(source[field])}", ""))
        if source.get("id") is not None:
            lines.extend((f"**原文片段编号：** {source['id']}", ""))
        if source.get("region"):
            lines.extend((f"**页面区域：** {json.dumps(source['region'], ensure_ascii=False)}", ""))
        excerpt = str(source.get("selected_excerpt") or source.get("excerpt") or source.get("content") or "")
        lines.extend(f"> {line}" if line else ">" for line in excerpt.splitlines())
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"
