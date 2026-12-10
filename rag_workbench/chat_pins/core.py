"""保存完整回答与来源快照，供知识库工作台快速回看。"""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Mapping
from datetime import datetime, timezone
from typing import Any

from local_rag.storage import Collection


def _connection(collection: Collection) -> sqlite3.Connection:
    connection = collection._connect()
    connection.execute(
        """CREATE TABLE IF NOT EXISTS chat_pins (
               id INTEGER PRIMARY KEY,
               collection_id INTEGER NOT NULL REFERENCES collections(id) ON DELETE CASCADE,
               question TEXT NOT NULL,
               answer TEXT NOT NULL,
               mode TEXT NOT NULL DEFAULT '',
               sources_json TEXT NOT NULL,
               created_at TEXT NOT NULL
           )"""
    )
    connection.execute(
        "CREATE INDEX IF NOT EXISTS chat_pins_collection_created "
        "ON chat_pins(collection_id, created_at DESC)"
    )
    return connection


def _pin(row: sqlite3.Row, collection: Collection) -> dict[str, Any]:
    return {
        "id": row["id"],
        "collection": collection.collection_name,
        "question": row["question"],
        "answer": row["answer"],
        "mode": row["mode"],
        "sources": json.loads(row["sources_json"]),
        "created_at": row["created_at"],
    }


def create_pin(
    collection: Collection,
    question: str,
    answer: str,
    sources: list[Mapping[str, Any]],
    *,
    mode: str = "",
) -> dict[str, Any]:
    """保存一条问答快照，不修改问答或知识库原文。"""
    question = question.strip()
    answer = answer.strip()
    if not question:
        raise ValueError("请先填写问题")
    if not answer:
        raise ValueError("回答为空，无法收藏")
    if not isinstance(sources, list) or any(not isinstance(source, Mapping) for source in sources):
        raise ValueError("回答出处格式无效")

    sources_json = json.dumps(
        [dict(source) for source in sources], ensure_ascii=False, separators=(",", ":")
    )
    created_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    with _connection(collection) as connection:
        collection_id = collection._collection_id(connection)
        cursor = connection.execute(
            """INSERT INTO chat_pins
               (collection_id, question, answer, mode, sources_json, created_at)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (collection_id, question, answer, mode.strip(), sources_json, created_at),
        )
        row = connection.execute(
            "SELECT * FROM chat_pins WHERE id=? AND collection_id=?",
            (int(cursor.lastrowid), collection_id),
        ).fetchone()
    return _pin(row, collection)


def list_pins(collection: Collection) -> list[dict[str, Any]]:
    """列出当前知识库中的问答收藏，最近收藏排在前面。"""
    with _connection(collection) as connection:
        collection_id = collection._collection_id(connection)
        rows = connection.execute(
            """SELECT * FROM chat_pins WHERE collection_id=?
               ORDER BY created_at DESC, id DESC""",
            (collection_id,),
        ).fetchall()
    return [_pin(row, collection) for row in rows]


def delete_pin(collection: Collection, pin_id: int) -> bool:
    """取消收藏，只删除收藏快照。"""
    with _connection(collection) as connection:
        cursor = connection.execute(
            "DELETE FROM chat_pins WHERE id=? AND collection_id=?",
            (pin_id, collection._collection_id(connection)),
        )
    return cursor.rowcount > 0
