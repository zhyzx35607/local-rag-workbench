"""SQLite storage and full-text retrieval for the local collection."""

from __future__ import annotations

import re
import sqlite3
from dataclasses import dataclass
from pathlib import Path
from typing import Any

_QUERY_STOP_WORDS = frozenset(
    "a an and are as at be been but by can could did do does for from had has have he her "
    "him how i if in into is it its me my of on or our should that the their them then there "
    "these they this those to was we were what when where which who will with would you your".split()
)


@dataclass(frozen=True)
class Passage:
    id: int
    document: str
    title: str
    content: str
    location: str
    score: float = 0.0


class Collection:
    def __init__(self, database_path: str | Path) -> None:
        self._use_uri = str(database_path) == ":memory:"
        self.database_path = (
            f"file:local-rag-{id(self)}?mode=memory&cache=shared"
            if self._use_uri
            else str(Path(database_path).expanduser())
        )
        self._memory_anchor = (
            sqlite3.connect(self.database_path, uri=True, check_same_thread=False)
            if self._use_uri
            else None
        )
        if not self._use_uri:
            Path(self.database_path).parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.database_path, timeout=30, uri=self._use_uri)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA busy_timeout = 30000")
        return connection

    def _initialize(self) -> None:
        with self._connect() as connection:
            connection.execute("PRAGMA journal_mode = WAL")
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS documents (
                    id INTEGER PRIMARY KEY,
                    path TEXT NOT NULL UNIQUE,
                    title TEXT NOT NULL,
                    file_type TEXT NOT NULL,
                    imported_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                );
                CREATE TABLE IF NOT EXISTS passages (
                    id INTEGER PRIMARY KEY,
                    document_id INTEGER NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
                    content TEXT NOT NULL,
                    location TEXT NOT NULL
                );
                CREATE VIRTUAL TABLE IF NOT EXISTS passages_fts USING fts5(content, tokenize='unicode61');
                """
            )

    def add_document(
        self,
        path: str,
        title: str,
        file_type: str,
        passages: list[tuple[str, str]],
    ) -> None:
        with self._connect() as connection:
            existing = connection.execute("SELECT id FROM documents WHERE path = ?", (path,)).fetchone()
            if existing:
                old_ids = connection.execute(
                    "SELECT id FROM passages WHERE document_id = ?", (existing["id"],)
                ).fetchall()
                connection.executemany(
                    "DELETE FROM passages_fts WHERE rowid = ?", [(row["id"],) for row in old_ids]
                )
                document_id = existing["id"]
                connection.execute(
                    "UPDATE documents SET title = ?, file_type = ?, imported_at = CURRENT_TIMESTAMP WHERE id = ?",
                    (title, file_type, document_id),
                )
                connection.execute("DELETE FROM passages WHERE document_id = ?", (document_id,))
            else:
                cursor = connection.execute(
                    "INSERT INTO documents(path, title, file_type) VALUES (?, ?, ?)", (path, title, file_type)
                )
                document_id = cursor.lastrowid

            for content, location in passages:
                cursor = connection.execute(
                    "INSERT INTO passages(document_id, content, location) VALUES (?, ?, ?)",
                    (document_id, content, location),
                )
                connection.execute(
                    "INSERT INTO passages_fts(rowid, content) VALUES (?, ?)", (cursor.lastrowid, content)
                )

    def counts(self) -> dict[str, int]:
        with self._connect() as connection:
            documents = connection.execute("SELECT COUNT(*) FROM documents").fetchone()[0]
            passages = connection.execute("SELECT COUNT(*) FROM passages").fetchone()[0]
        return {"documents": documents, "passages": passages}

    def documents(self) -> list[dict[str, object]]:
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT id, path, title, file_type FROM documents ORDER BY title, id"
            ).fetchall()
        return [dict(row) for row in rows]

    def document(self, document_id: int) -> dict[str, object] | None:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT id, path, title, file_type FROM documents WHERE id = ?",
                (document_id,),
            ).fetchone()
        return dict(row) if row is not None else None

    def search(self, query: str, limit: int = 8) -> list[Passage]:
        return self._search(query, limit)

    def search_document(self, document_id: int, query: str, limit: int = 8) -> list[Passage]:
        return self._search(query, limit, document_id)

    def _search(self, query: str, limit: int, document_id: int | None = None) -> list[Passage]:
        terms = [
            term for term in re.findall(r"[^\W_]+", query, flags=re.UNICODE)
            if term.lower() not in _QUERY_STOP_WORDS
        ]
        if not terms:
            return []
        match = " OR ".join(f'"{term}"' for term in terms[:20])
        document_filter = ""
        parameters: list[object] = [match]
        if document_id is not None:
            document_filter = "AND p.document_id = ?"
            parameters.append(document_id)
        parameters.append(max(1, min(limit, 50)))
        with self._connect() as connection:
            rows = connection.execute(
                f"""
                SELECT p.id, d.title, p.content, p.location, bm25(passages_fts) AS rank
                FROM passages_fts
                JOIN passages p ON p.id = passages_fts.rowid
                JOIN documents d ON d.id = p.document_id
                WHERE passages_fts MATCH ?
                {document_filter}
                ORDER BY rank
                LIMIT ?
                """,
                parameters,
            ).fetchall()
        return [
            Passage(
                id=row["id"],
                document=row["title"],
                title=row["title"],
                content=row["content"],
                location=row["location"],
                score=-float(row["rank"]),
            )
            for row in rows
        ]

    def passage(self, passage_id: int) -> Passage | None:
        with self._connect() as connection:
            row = connection.execute(
                """
                SELECT p.id, d.title, p.content, p.location
                FROM passages p JOIN documents d ON d.id = p.document_id
                WHERE p.id = ?
                """,
                (passage_id,),
            ).fetchone()
        if row is None:
            return None
        return Passage(
            id=row["id"], document=row["title"], title=row["title"],
            content=row["content"], location=row["location"],
        )


def passage_json(passage: Passage, excerpt_limit: int = 480) -> dict[str, Any]:
    excerpt = passage.content.strip()
    if len(excerpt) > excerpt_limit:
        excerpt = excerpt[:excerpt_limit].rsplit(" ", 1)[0].rstrip() + "…"
    return {
        "id": passage.id,
        "document": passage.document,
        "title": passage.title,
        "excerpt": excerpt,
        "location": passage.location,
        "url": f"/source/{passage.id}",
        "score": passage.score,
    }
