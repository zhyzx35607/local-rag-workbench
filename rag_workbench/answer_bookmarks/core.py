"""收藏知识库回答，并保留可回看的原文出处。"""

from __future__ import annotations

import json
import sqlite3
import uuid
from collections.abc import Mapping, Sequence
from typing import Any
from urllib.parse import quote

from rag_workbench.answer_export import render_answer_markdown
from local_rag.storage import Collection


def _connect(collection: Collection) -> sqlite3.Connection:
    connection = sqlite3.connect(
        collection.database_path,
        timeout=30,
        uri=collection.database_path.startswith("file:"),
    )
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    connection.execute("PRAGMA busy_timeout = 30000")
    connection.executescript(
        """
        CREATE TABLE IF NOT EXISTS answer_bookmarks (
            id TEXT PRIMARY KEY,
            collection_id INTEGER NOT NULL REFERENCES collections(id) ON DELETE CASCADE,
            topic TEXT NOT NULL DEFAULT '未分类',
            question TEXT NOT NULL,
            answer TEXT NOT NULL,
            mode TEXT NOT NULL DEFAULT '',
            note TEXT NOT NULL DEFAULT '',
            sources_json TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        CREATE INDEX IF NOT EXISTS answer_bookmarks_collection
            ON answer_bookmarks(collection_id, updated_at DESC);
        """
    )
    columns = {
        row["name"] for row in connection.execute("PRAGMA table_info(answer_bookmarks)")
    }
    if "mode" not in columns:
        connection.execute("ALTER TABLE answer_bookmarks ADD COLUMN mode TEXT NOT NULL DEFAULT ''")
    return connection


def _collection_id(connection: sqlite3.Connection, collection: str) -> int:
    row = connection.execute(
        "SELECT id FROM collections WHERE name = ?", (collection,)
    ).fetchone()
    if row is None:
        raise ValueError(f"知识库空间“{collection}”不存在")
    return int(row["id"])


def _read_bookmark(row: sqlite3.Row, collection: str) -> dict[str, Any]:
    sources = json.loads(row["sources_json"])
    for source in sources:
        source_id = source.get("id")
        source_url = str(source.get("url") or "").strip()
        if not source_url and isinstance(source_id, int) and not isinstance(source_id, bool):
            file_type = str(source.get("file_type") or "").lower().lstrip(".")
            route = "audio" if file_type in {"wav", "mp3", "m4a", "flac", "ogg"} else "source"
            source_url = f"/{route}/{source_id}"
        if (
            source_url.startswith(("/source/", "/audio/"))
            and "collection=" not in source_url
        ):
            separator = "&" if "?" in source_url else "?"
            source_url += f"{separator}collection={quote(collection, safe='')}"
        if source_url:
            source["url"] = source_url
    return {
        "id": row["id"],
        "collection": collection,
        "topic": row["topic"],
        "question": row["question"],
        "answer": row["answer"],
        "mode": row["mode"],
        "note": row["note"],
        "sources": sources,
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def list_bookmarks(collection: Collection) -> list[dict[str, Any]]:
    with _connect(collection) as connection:
        collection_id = _collection_id(connection, collection.collection_name)
        rows = connection.execute(
            "SELECT * FROM answer_bookmarks WHERE collection_id=? "
            "ORDER BY updated_at DESC, created_at DESC, id",
            (collection_id,),
        ).fetchall()
    return [_read_bookmark(row, collection.collection_name) for row in rows]


def get_bookmark(collection: Collection, bookmark_id: str) -> dict[str, Any] | None:
    with _connect(collection) as connection:
        collection_id = _collection_id(connection, collection.collection_name)
        row = connection.execute(
            "SELECT * FROM answer_bookmarks WHERE id=? AND collection_id=?",
            (bookmark_id, collection_id),
        ).fetchone()
    return _read_bookmark(row, collection.collection_name) if row else None


def create_bookmark(
    collection: Collection,
    question: str,
    answer: str,
    sources: Sequence[Mapping[str, Any]],
    topic: str = "未分类",
    mode: str = "",
) -> dict[str, Any]:
    question = question.strip()
    answer = answer.strip()
    topic = topic.strip() or "未分类"
    if not answer:
        raise ValueError("回答为空，无法收藏。")

    bookmark_id = uuid.uuid4().hex
    source_data = [dict(source) for source in sources]
    with _connect(collection) as connection:
        collection_id = _collection_id(connection, collection.collection_name)
        connection.execute(
            "INSERT INTO answer_bookmarks "
            "(id, collection_id, topic, question, answer, mode, sources_json) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                bookmark_id,
                collection_id,
                topic,
                question,
                answer,
                mode,
                json.dumps(source_data, ensure_ascii=False),
            ),
        )
    result = get_bookmark(collection, bookmark_id)
    assert result is not None
    return result


def update_bookmark(
    collection: Collection,
    bookmark_id: str,
    topic: str,
    note: str,
) -> dict[str, Any] | None:
    topic = topic.strip() or "未分类"
    with _connect(collection) as connection:
        collection_id = _collection_id(connection, collection.collection_name)
        cursor = connection.execute(
            "UPDATE answer_bookmarks SET topic=?, note=?, updated_at=CURRENT_TIMESTAMP "
            "WHERE id=? AND collection_id=?",
            (topic, note.strip(), bookmark_id, collection_id),
        )
        if cursor.rowcount == 0:
            return None
    return get_bookmark(collection, bookmark_id)


def delete_bookmark(collection: Collection, bookmark_id: str) -> bool:
    with _connect(collection) as connection:
        collection_id = _collection_id(connection, collection.collection_name)
        cursor = connection.execute(
            "DELETE FROM answer_bookmarks WHERE id=? AND collection_id=?",
            (bookmark_id, collection_id),
        )
    return cursor.rowcount > 0


def export_bookmarks_markdown(
    collection: Collection,
    bookmark_ids: Sequence[str],
    base_url: str = "",
) -> str:
    if not bookmark_ids:
        raise ValueError("请至少选择一条笔记导出。")

    bookmarks: list[dict[str, Any]] = []
    for bookmark_id in dict.fromkeys(bookmark_ids):
        bookmark = get_bookmark(collection, bookmark_id)
        if bookmark is None:
            raise ValueError("所选笔记已不存在，请刷新后重试。")
        bookmarks.append(bookmark)

    sections = ["# 收藏的知识库笔记", ""]
    for bookmark in bookmarks:
        rendered = render_answer_markdown(bookmark, base_url=base_url)
        lines = rendered.splitlines()
        sections.extend((
            f"## {bookmark['topic']} · {bookmark['question'] or '未命名问题'}",
            "",
            *lines[2:],
            "",
        ))
        if bookmark["note"]:
            sections[-1:-1] = ["### 我的笔记", "", bookmark["note"], ""]
    return "\n".join(sections).rstrip() + "\n"
