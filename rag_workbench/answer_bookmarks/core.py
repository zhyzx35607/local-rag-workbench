"""保存回答、原文出处和个人主题笔记。"""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Mapping
from datetime import datetime, timezone
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from local_rag.storage import Collection
from rag_workbench.answer_export import render_answer_markdown


def _connection(collection: Collection) -> sqlite3.Connection:
    connection = collection._connect()
    connection.execute(
        """CREATE TABLE IF NOT EXISTS answer_bookmarks (
               id INTEGER PRIMARY KEY,
               collection_id INTEGER NOT NULL REFERENCES collections(id) ON DELETE CASCADE,
               question TEXT NOT NULL,
               answer TEXT NOT NULL,
               mode TEXT NOT NULL DEFAULT '',
               sources_json TEXT NOT NULL,
               topic TEXT NOT NULL DEFAULT '',
               note TEXT NOT NULL DEFAULT '',
               created_at TEXT NOT NULL,
               updated_at TEXT NOT NULL
           )"""
    )
    connection.execute(
        "CREATE INDEX IF NOT EXISTS answer_bookmarks_collection_updated "
        "ON answer_bookmarks(collection_id, updated_at DESC)"
    )
    return connection


def _collection_id(collection: Collection, connection: sqlite3.Connection) -> int:
    return collection._collection_id(connection)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _bookmark(row: sqlite3.Row, collection: Collection) -> dict[str, Any]:
    return {
        "id": row["id"],
        "collection": collection.collection_name,
        "question": row["question"],
        "answer": row["answer"],
        "mode": row["mode"],
        "sources": json.loads(row["sources_json"]),
        "topic": row["topic"],
        "note": row["note"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def _get_row(
    connection: sqlite3.Connection, collection_id: int, bookmark_id: int
) -> sqlite3.Row | None:
    return connection.execute(
        "SELECT * FROM answer_bookmarks WHERE id=? AND collection_id=?",
        (bookmark_id, collection_id),
    ).fetchone()


def create_bookmark(
    collection: Collection,
    question: str,
    answer: str,
    sources: list[Mapping[str, Any]],
    *,
    mode: str = "",
    topic: str = "",
    note: str = "",
) -> dict[str, Any]:
    """收藏一条回答及其原始出处，并附上可编辑的主题和个人笔记。"""
    question = question.strip()
    answer = answer.strip()
    topic = topic.strip()
    note = note.strip()
    if not question:
        raise ValueError("请先填写问题")
    if not answer:
        raise ValueError("回答为空，无法收藏")
    if not isinstance(sources, list) or any(not isinstance(source, Mapping) for source in sources):
        raise ValueError("回答出处格式无效")
    # JSON round-tripping both validates the saved data and gives the bookmark
    # its own snapshot, independent of later mutations to the answer object.
    sources_json = json.dumps(
        [dict(source) for source in sources], ensure_ascii=False, separators=(",", ":")
    )
    timestamp = _now()
    with _connection(collection) as connection:
        collection_id = _collection_id(collection, connection)
        cursor = connection.execute(
            """INSERT INTO answer_bookmarks
               (collection_id, question, answer, mode, sources_json, topic, note,
                created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                collection_id,
                question,
                answer,
                mode.strip(),
                sources_json,
                topic,
                note,
                timestamp,
                timestamp,
            ),
        )
        row = _get_row(connection, collection_id, int(cursor.lastrowid))
    return _bookmark(row, collection)


def list_bookmarks(
    collection: Collection, topic: str | None = None
) -> list[dict[str, Any]]:
    """列出当前知识库的收藏，可按主题筛选。"""
    with _connection(collection) as connection:
        collection_id = _collection_id(collection, connection)
        if topic is None:
            rows = connection.execute(
                """SELECT * FROM answer_bookmarks WHERE collection_id=?
                   ORDER BY updated_at DESC, id DESC""",
                (collection_id,),
            ).fetchall()
        else:
            rows = connection.execute(
                """SELECT * FROM answer_bookmarks WHERE collection_id=? AND topic=?
                   ORDER BY updated_at DESC, id DESC""",
                (collection_id, topic.strip()),
            ).fetchall()
    return [_bookmark(row, collection) for row in rows]


def get_bookmark(collection: Collection, bookmark_id: int) -> dict[str, Any] | None:
    """按知识库空间读取一条收藏。"""
    with _connection(collection) as connection:
        row = _get_row(connection, _collection_id(collection, connection), bookmark_id)
    return _bookmark(row, collection) if row is not None else None


def update_bookmark(
    collection: Collection, bookmark_id: int, *, topic: str, note: str
) -> dict[str, Any] | None:
    """编辑收藏的主题和个人笔记，原回答及出处保持收藏时的快照。"""
    with _connection(collection) as connection:
        collection_id = _collection_id(collection, connection)
        cursor = connection.execute(
            """UPDATE answer_bookmarks SET topic=?, note=?, updated_at=?
               WHERE id=? AND collection_id=?""",
            (topic.strip(), note.strip(), _now(), bookmark_id, collection_id),
        )
        if not cursor.rowcount:
            return None
        row = _get_row(connection, collection_id, bookmark_id)
    return _bookmark(row, collection)


def delete_bookmark(collection: Collection, bookmark_id: int) -> bool:
    """删除当前知识库中的收藏。"""
    with _connection(collection) as connection:
        cursor = connection.execute(
            "DELETE FROM answer_bookmarks WHERE id=? AND collection_id=?",
            (bookmark_id, _collection_id(collection, connection)),
        )
    return cursor.rowcount > 0


def render_bookmark_markdown(
    bookmark: Mapping[str, Any], base_url: str = ""
) -> str:
    """将收藏笔记及回答引用渲染为 Markdown。"""
    collection = str(bookmark.get("collection") or "default")
    sources = []
    for source in bookmark.get("sources", []):
        if not isinstance(source, Mapping):
            continue
        current_source = dict(source)
        url = str(current_source.get("url") or "")
        parts = urlsplit(url)
        if parts.path.startswith(("/source/", "/audio/")):
            query = [
                (key, value)
                for key, value in parse_qsl(parts.query, keep_blank_values=True)
                if key != "collection"
            ]
            if collection != "default":
                query.append(("collection", collection))
            current_source["url"] = urlunsplit(
                (parts.scheme, parts.netloc, parts.path, urlencode(query), parts.fragment)
            )
        sources.append(current_source)
    rendered = render_answer_markdown(
        {
            "question": bookmark.get("question"),
            "collection": collection,
            "answer": bookmark.get("answer"),
            "mode": bookmark.get("mode"),
            "sources": sources,
        },
        base_url=base_url,
    )
    lines = rendered.splitlines()
    note_lines = [
        "# 知识笔记",
        "",
        f"**主题：** {bookmark.get('topic') or '未分类'}",
    ]
    note = str(bookmark.get("note") or "").strip()
    if note:
        note_lines.extend(("", "## 我的笔记", "", note))
    note_lines.extend(("", *lines[2:]))
    return "\n".join(note_lines).rstrip() + "\n"
