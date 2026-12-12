"""Persist conversations and their original source snapshots in SQLite."""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Mapping
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any, Iterator

from local_rag.storage import Collection


@contextmanager
def _connection(collection: Collection) -> Iterator[sqlite3.Connection]:
    connection = collection._connect()
    try:
        connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS conversation_sessions (
                id INTEGER PRIMARY KEY,
                collection_id INTEGER NOT NULL REFERENCES collections(id) ON DELETE CASCADE,
                title TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS conversation_turns (
                id INTEGER PRIMARY KEY,
                session_id INTEGER NOT NULL REFERENCES conversation_sessions(id) ON DELETE CASCADE,
                position INTEGER NOT NULL,
                question TEXT NOT NULL,
                answer TEXT NOT NULL,
                mode TEXT NOT NULL DEFAULT '',
                sources_json TEXT NOT NULL,
                created_at TEXT NOT NULL,
                UNIQUE(session_id, position)
            );
            CREATE INDEX IF NOT EXISTS conversation_sessions_collection_updated
                ON conversation_sessions(collection_id, updated_at DESC);
            CREATE INDEX IF NOT EXISTS conversation_turns_session_order
                ON conversation_turns(session_id, position);
            """
        )
        yield connection
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def _session_row(
    connection: sqlite3.Connection, session_id: int, collection_id: int
) -> sqlite3.Row | None:
    return connection.execute(
        """SELECT s.*, c.name AS collection
           FROM conversation_sessions s
           JOIN collections c ON c.id=s.collection_id
           WHERE s.id=? AND s.collection_id=?""",
        (session_id, collection_id),
    ).fetchone()


def _session(
    connection: sqlite3.Connection, row: sqlite3.Row
) -> dict[str, Any]:
    turns = connection.execute(
        """SELECT id, question, answer, mode, sources_json, created_at
           FROM conversation_turns WHERE session_id=? ORDER BY position""",
        (row["id"],),
    ).fetchall()
    return {
        "id": row["id"],
        "collection": row["collection"],
        "title": row["title"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
        "turns": [
            {
                "id": turn["id"],
                "question": turn["question"],
                "answer": turn["answer"],
                "mode": turn["mode"],
                "sources": json.loads(turn["sources_json"]),
                "created_at": turn["created_at"],
            }
            for turn in turns
        ],
    }


def create_session(collection: Collection, title: str = "") -> dict[str, Any]:
    """Create an empty conversation in the selected knowledge base."""
    timestamp = _now()
    with _connection(collection) as connection:
        collection_id = collection._collection_id(connection)
        cursor = connection.execute(
            """INSERT INTO conversation_sessions
               (collection_id, title, created_at, updated_at) VALUES (?, ?, ?, ?)""",
            (collection_id, title.strip(), timestamp, timestamp),
        )
        row = _session_row(connection, int(cursor.lastrowid), collection_id)
        return _session(connection, row)


def list_sessions(
    collection: Collection, collection_name: str | None = None
) -> list[dict[str, Any]]:
    """List conversations, optionally filtered to one knowledge-base name."""
    with _connection(collection) as connection:
        if collection_name is None:
            rows = connection.execute(
                """SELECT s.id, c.name AS collection, s.title, s.created_at,
                          s.updated_at,
                          (SELECT t.question FROM conversation_turns t
                           WHERE t.session_id=s.id ORDER BY t.position DESC LIMIT 1)
                              AS recent_question
                   FROM conversation_sessions s
                   JOIN collections c ON c.id=s.collection_id
                   ORDER BY s.updated_at DESC, s.id DESC"""
            ).fetchall()
        else:
            rows = connection.execute(
                """SELECT s.id, c.name AS collection, s.title, s.created_at,
                          s.updated_at,
                          (SELECT t.question FROM conversation_turns t
                           WHERE t.session_id=s.id ORDER BY t.position DESC LIMIT 1)
                              AS recent_question
                   FROM conversation_sessions s
                   JOIN collections c ON c.id=s.collection_id
                   WHERE c.name=?
                   ORDER BY s.updated_at DESC, s.id DESC""",
                (collection_name,),
            ).fetchall()
    return [dict(row) for row in rows]


def get_session(collection: Collection, session_id: int) -> dict[str, Any] | None:
    """Read one complete conversation from the selected knowledge base."""
    with _connection(collection) as connection:
        row = _session_row(
            connection, session_id, collection._collection_id(connection)
        )
        return _session(connection, row) if row is not None else None


def rename_session(
    collection: Collection, session_id: int, title: str
) -> dict[str, Any] | None:
    """Rename a conversation without changing its turns or source snapshots."""
    with _connection(collection) as connection:
        collection_id = collection._collection_id(connection)
        cursor = connection.execute(
            """UPDATE conversation_sessions SET title=?, updated_at=?
               WHERE id=? AND collection_id=?""",
            (title.strip(), _now(), session_id, collection_id),
        )
        if not cursor.rowcount:
            return None
        row = _session_row(connection, session_id, collection_id)
        return _session(connection, row)


def append_turn(
    collection: Collection,
    session_id: int,
    question: str,
    answer: str,
    sources: list[Mapping[str, Any]],
    mode: str = "",
) -> dict[str, Any] | None:
    """Append a complete Q&A turn and retain its source data as a snapshot."""
    if not isinstance(sources, list) or any(
        not isinstance(source, Mapping) for source in sources
    ):
        raise ValueError("回答出处格式无效")
    sources_json = json.dumps(
        [dict(source) for source in sources], ensure_ascii=False, separators=(",", ":")
    )
    timestamp = _now()
    with _connection(collection) as connection:
        collection_id = collection._collection_id(connection)
        cursor = connection.execute(
            """UPDATE conversation_sessions SET updated_at=?
               WHERE id=? AND collection_id=?""",
            (timestamp, session_id, collection_id),
        )
        if not cursor.rowcount:
            return None
        position = connection.execute(
            "SELECT COALESCE(MAX(position) + 1, 0) FROM conversation_turns WHERE session_id=?",
            (session_id,),
        ).fetchone()[0]
        connection.execute(
            """INSERT INTO conversation_turns
               (session_id, position, question, answer, mode, sources_json, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (session_id, position, question, answer, mode, sources_json, timestamp),
        )
        row = _session_row(connection, session_id, collection_id)
        return _session(connection, row)


def delete_session(collection: Collection, session_id: int) -> bool:
    """Delete a conversation and its turns from the selected knowledge base."""
    with _connection(collection) as connection:
        cursor = connection.execute(
            "DELETE FROM conversation_sessions WHERE id=? AND collection_id=?",
            (session_id, collection._collection_id(connection)),
        )
        return cursor.rowcount > 0
