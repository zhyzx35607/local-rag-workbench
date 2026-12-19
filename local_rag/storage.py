"""SQLite storage and full-text retrieval for named local collections."""

from __future__ import annotations

import json
import re
import sqlite3
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import quote

_QUERY_STOP_WORDS = frozenset({
    "a", "an", "and", "are", "as", "at", "be", "been", "but", "by", "can", "could",
    "did", "do", "does", "for", "from", "had", "has", "have", "he", "her", "him", "how",
    "i", "if", "in", "into", "is", "it", "its", "me", "my", "of", "on", "or", "our",
    "should", "that", "the", "their", "them", "then", "there", "these", "they", "this",
    "those", "to", "was", "we", "were", "what", "when", "where", "which", "who", "will",
    "with", "would", "you", "your",
})
_CJK_RE = re.compile(r"[\u3400-\u9fff]+")
_SEARCH_TOKEN_RE = re.compile(r"[\u3400-\u9fff]+|[^\W_]+", re.UNICODE)
_FTS_TOKEN_VERSION = "cjk-bigram-1"


def _fts_content(content: str) -> str:
    """Index adjacent Han-character pairs so Chinese words remain searchable."""
    tokens: list[str] = []
    for token in _SEARCH_TOKEN_RE.findall(content):
        if _CJK_RE.fullmatch(token):
            tokens.extend(token[i : i + 2] for i in range(len(token) - 1))
            if len(token) == 1:
                tokens.append(token)
        else:
            tokens.append(token)
    return " ".join(tokens)


def _query_terms(query: str) -> list[str]:
    terms: list[str] = []
    for token in _SEARCH_TOKEN_RE.findall(query):
        if _CJK_RE.fullmatch(token):
            terms.extend(token[i : i + 2] for i in range(len(token) - 1))
            if len(token) == 1:
                terms.append(token)
        elif token.lower() not in _QUERY_STOP_WORDS:
            terms.append(token)
    return list(dict.fromkeys(terms))


@dataclass(frozen=True)
class Passage:
    id: int
    document: str
    title: str
    content: str
    location: str
    score: float = 0.0
    path: str = ""
    file_type: str = ""
    modified_at: str = ""
    collection: str = "default"
    page: int | None = None
    region: dict[str, float] | None = None
    metadata: dict[str, Any] | None = None
    document_id: int | None = None


class Collection:
    """A view over one named collection in a SQLite database."""

    def __init__(self, database_path: str | Path, collection_name: str = "default") -> None:
        self._use_uri = str(database_path) == ":memory:" or str(database_path).startswith("file:local-rag-")
        self.database_path = (
            f"file:local-rag-{id(self)}?mode=memory&cache=shared"
            if str(database_path) == ":memory:"
            else str(Path(database_path).expanduser())
        )
        self.collection_name = collection_name
        self._bound_collection_id: int | None = None
        self._memory_anchor = (
            sqlite3.connect(self.database_path, uri=True, check_same_thread=False)
            if self._use_uri
            else None
        )
        if not self._use_uri:
            Path(self.database_path).parent.mkdir(parents=True, exist_ok=True)
        self._initialize()
        if collection_name == "default":
            with self._connect() as connection:
                connection.execute("INSERT OR IGNORE INTO collections(name) VALUES ('default')")
        elif not self._collection_exists(collection_name):
            raise ValueError(f"Collection '{collection_name}' does not exist")

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.database_path, timeout=30, uri=self._use_uri)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA busy_timeout = 30000")
        return connection

    def _initialize(self) -> None:
        with self._connect() as connection:
            connection.execute("PRAGMA journal_mode = WAL")
            tables = {
                row[0]
                for row in connection.execute(
                    "SELECT name FROM sqlite_master WHERE type='table'"
                )
            }
            if "documents" in tables:
                columns = {
                    row["name"] for row in connection.execute("PRAGMA table_info(documents)")
                }
                if "collection_id" not in columns:
                    self._migrate_legacy_schema(connection)
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS collections (
                    id INTEGER PRIMARY KEY,
                    name TEXT NOT NULL UNIQUE
                );
                CREATE TABLE IF NOT EXISTS documents (
                    id INTEGER PRIMARY KEY,
                    collection_id INTEGER NOT NULL REFERENCES collections(id) ON DELETE CASCADE,
                    path TEXT NOT NULL,
                    title TEXT NOT NULL,
                    file_type TEXT NOT NULL,
                    modified_at TEXT NOT NULL,
                    mtime_ns INTEGER NOT NULL,
                    size INTEGER NOT NULL,
                    checksum TEXT NOT NULL,
                    metadata_json TEXT NOT NULL DEFAULT '{}',
                    page_count INTEGER,
                    searchable_pages INTEGER NOT NULL DEFAULT 0,
                    ocr_pages INTEGER NOT NULL DEFAULT 0,
                    imported_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    UNIQUE(collection_id, path)
                );
                CREATE TABLE IF NOT EXISTS passages (
                    id INTEGER PRIMARY KEY,
                    document_id INTEGER NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
                    content TEXT NOT NULL,
                    location TEXT NOT NULL,
                    page_number INTEGER,
                    region_json TEXT
                );
                CREATE TABLE IF NOT EXISTS collection_tables (
                    table_id TEXT PRIMARY KEY,
                    collection_id INTEGER NOT NULL REFERENCES collections(id) ON DELETE CASCADE,
                    filename TEXT NOT NULL,
                    format TEXT NOT NULL,
                    path TEXT NOT NULL,
                    metadata_json TEXT NOT NULL DEFAULT '{}',
                    imported_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    UNIQUE(collection_id, filename COLLATE NOCASE)
                );
                CREATE TABLE IF NOT EXISTS document_tags (
                    document_id INTEGER NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
                    tag TEXT NOT NULL COLLATE NOCASE,
                    PRIMARY KEY(document_id, tag)
                );
                CREATE VIRTUAL TABLE IF NOT EXISTS passages_fts USING fts5(content, tokenize='unicode61');
                CREATE TABLE IF NOT EXISTS search_metadata (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );
                """
            )
            passage_columns = {
                row["name"] for row in connection.execute("PRAGMA table_info(passages)")
            }
            if "page_number" not in passage_columns:
                connection.execute("ALTER TABLE passages ADD COLUMN page_number INTEGER")
            if "region_json" not in passage_columns:
                connection.execute("ALTER TABLE passages ADD COLUMN region_json TEXT")
            document_columns = {
                row["name"] for row in connection.execute("PRAGMA table_info(documents)")
            }
            if "page_count" not in document_columns:
                connection.execute("ALTER TABLE documents ADD COLUMN page_count INTEGER")
            if "searchable_pages" not in document_columns:
                connection.execute("ALTER TABLE documents ADD COLUMN searchable_pages INTEGER NOT NULL DEFAULT 0")
            if "ocr_pages" not in document_columns:
                connection.execute("ALTER TABLE documents ADD COLUMN ocr_pages INTEGER NOT NULL DEFAULT 0")
            if "metadata_json" not in document_columns:
                connection.execute("ALTER TABLE documents ADD COLUMN metadata_json TEXT NOT NULL DEFAULT '{}'")
            token_version = connection.execute(
                "SELECT value FROM search_metadata WHERE key='fts_tokens'"
            ).fetchone()
            if token_version is None or token_version["value"] != _FTS_TOKEN_VERSION:
                connection.execute("DELETE FROM passages_fts")
                connection.executemany(
                    "INSERT INTO passages_fts(rowid,content) VALUES (?,?)",
                    [(row["id"], _fts_content(row["content"])) for row in connection.execute(
                        "SELECT id,content FROM passages"
                    ).fetchall()],
                )
                connection.execute(
                    "INSERT INTO search_metadata(key,value) VALUES ('fts_tokens',?) "
                    "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                    (_FTS_TOKEN_VERSION,),
                )
            connection.execute("INSERT OR IGNORE INTO collections(name) VALUES ('default')")

    @staticmethod
    def _migrate_legacy_schema(connection: sqlite3.Connection) -> None:
        """Move the original single-collection schema into the named default collection."""
        connection.commit()
        connection.execute("PRAGMA foreign_keys = OFF")
        connection.execute("BEGIN")
        connection.execute("ALTER TABLE documents RENAME TO documents_legacy")
        if connection.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='passages'"
        ).fetchone():
            connection.execute("ALTER TABLE passages RENAME TO passages_legacy")
        connection.execute("DROP TABLE IF EXISTS passages_fts")
        connection.executescript(
            """
            CREATE TABLE collections (id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE);
            INSERT INTO collections(name) VALUES ('default');
            CREATE TABLE documents (
                id INTEGER PRIMARY KEY,
                collection_id INTEGER NOT NULL REFERENCES collections(id) ON DELETE CASCADE,
                path TEXT NOT NULL,
                title TEXT NOT NULL,
                file_type TEXT NOT NULL,
                modified_at TEXT NOT NULL DEFAULT '',
                mtime_ns INTEGER NOT NULL DEFAULT 0,
                size INTEGER NOT NULL DEFAULT 0,
                checksum TEXT NOT NULL DEFAULT '',
                imported_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(collection_id, path)
            );
            CREATE TABLE passages (
                id INTEGER PRIMARY KEY,
                document_id INTEGER NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
                content TEXT NOT NULL,
                location TEXT NOT NULL,
                page_number INTEGER,
                region_json TEXT
            );
            CREATE VIRTUAL TABLE passages_fts USING fts5(content, tokenize='unicode61');
            """
        )
        connection.execute(
            """INSERT INTO documents(id,collection_id,path,title,file_type,imported_at)
               SELECT id,1,path,title,file_type,imported_at FROM documents_legacy"""
        )
        connection.execute(
            """INSERT INTO passages(id,document_id,content,location)
               SELECT id,document_id,content,location FROM passages_legacy"""
        )
        connection.execute("INSERT INTO passages_fts(rowid,content) SELECT id,content FROM passages")
        connection.execute("DROP TABLE passages_legacy")
        connection.execute("DROP TABLE documents_legacy")
        connection.commit()
        connection.execute("PRAGMA foreign_keys = ON")

    def _collection_exists(self, name: str) -> bool:
        with self._connect() as connection:
            return connection.execute("SELECT 1 FROM collections WHERE name = ?", (name,)).fetchone() is not None

    def _collection_id(self, connection: sqlite3.Connection) -> int:
        if self._bound_collection_id is not None:
            row = connection.execute(
                "SELECT id FROM collections WHERE id = ?", (self._bound_collection_id,)
            ).fetchone()
            if row is None:
                raise ValueError(f"Collection '{self.collection_name}' no longer exists")
            return int(row["id"])
        row = connection.execute(
            "SELECT id FROM collections WHERE name = ?", (self.collection_name,)
        ).fetchone()
        if row is None:
            raise ValueError(f"Collection '{self.collection_name}' does not exist")
        return int(row["id"])

    def pin_collection_identity(self) -> None:
        """Keep this view attached to the same collection if it is renamed."""
        with self._connect() as connection:
            self._bound_collection_id = self._collection_id(connection)

    def list_collections(self) -> list[dict[str, Any]]:
        with self._connect() as connection:
            rows = connection.execute(
                """SELECT c.name, COUNT(DISTINCT d.id) AS documents, COUNT(p.id) AS passages
                   FROM collections c
                   LEFT JOIN documents d ON d.collection_id = c.id
                   LEFT JOIN passages p ON p.document_id = d.id
                   GROUP BY c.id ORDER BY c.name COLLATE NOCASE"""
            ).fetchall()
        return [dict(row) for row in rows]

    def create_collection(self, name: str) -> dict[str, Any]:
        name = name.strip()
        if not name:
            raise ValueError("Collection name cannot be empty")
        if "/" in name or "\\" in name:
            raise ValueError("Collection names cannot contain slashes")
        try:
            with self._connect() as connection:
                cursor = connection.execute("INSERT INTO collections(name) VALUES (?)", (name,))
        except sqlite3.IntegrityError as error:
            raise ValueError(f"Collection '{name}' already exists") from error
        return {"id": int(cursor.lastrowid), "name": name, "documents": 0, "passages": 0}

    def rename_collection(self, old_name: str, new_name: str) -> dict[str, Any]:
        new_name = new_name.strip()
        if not new_name:
            raise ValueError("Collection name cannot be empty")
        if "/" in new_name or "\\" in new_name:
            raise ValueError("Collection names cannot contain slashes")
        if old_name == "default":
            raise ValueError("The default collection cannot be renamed")
        with self._connect() as connection:
            try:
                cursor = connection.execute(
                    "UPDATE collections SET name = ? WHERE name = ?", (new_name, old_name)
                )
            except sqlite3.IntegrityError as error:
                raise ValueError(f"Collection '{new_name}' already exists") from error
            if not cursor.rowcount:
                raise ValueError(f"Collection '{old_name}' does not exist")
            row = connection.execute(
                """SELECT COUNT(DISTINCT d.id) AS documents, COUNT(p.id) AS passages
                   FROM collections c LEFT JOIN documents d ON d.collection_id=c.id
                   LEFT JOIN passages p ON p.document_id=d.id WHERE c.name=?""",
                (new_name,),
            ).fetchone()
        return {"name": new_name, **dict(row)}

    def delete_collection(self, name: str) -> None:
        if name == "default":
            raise ValueError("The default collection cannot be deleted")
        table_paths: list[str] = []
        with self._connect() as connection:
            row = connection.execute("SELECT id FROM collections WHERE name = ?", (name,)).fetchone()
            if row is None:
                raise ValueError(f"Collection '{name}' does not exist")
            table_paths = [
                item["path"]
                for item in connection.execute(
                    "SELECT path FROM collection_tables WHERE collection_id = ?", (row["id"],)
                )
            ]
            passage_ids = [
                item["id"]
                for item in connection.execute(
                    "SELECT id FROM passages WHERE document_id IN "
                    "(SELECT id FROM documents WHERE collection_id = ?)",
                    (row["id"],),
                )
            ]
            connection.executemany(
                "DELETE FROM passages_fts WHERE rowid = ?", [(item,) for item in passage_ids]
            )
            connection.execute("DELETE FROM collections WHERE id = ?", (row["id"],))
        for path in table_paths:
            Path(path).unlink(missing_ok=True)

    def for_collection(self, name: str) -> Collection:
        return Collection(self.database_path, name)

    def counts(self) -> dict[str, int]:
        with self._connect() as connection:
            collection_id = self._collection_id(connection)
            documents = connection.execute(
                "SELECT COUNT(*) FROM documents WHERE collection_id = ?", (collection_id,)
            ).fetchone()[0]
            passages = connection.execute(
                "SELECT COUNT(*) FROM passages p JOIN documents d ON d.id=p.document_id "
                "WHERE d.collection_id = ?",
                (collection_id,),
            ).fetchone()[0]
        return {"documents": documents, "passages": passages}

    def document_record(self, path: str | Path) -> dict[str, Any] | None:
        canonical = str(Path(path).expanduser().resolve())
        with self._connect() as connection:
            collection_id = self._collection_id(connection)
            row = connection.execute(
                "SELECT * FROM documents WHERE collection_id = ? AND path = ?",
                (collection_id, canonical),
            ).fetchone()
        return {**dict(row), "metadata": json.loads(row["metadata_json"])} if row else None

    def update_document_metadata(
        self,
        path: str,
        modified_at: str,
        mtime_ns: int,
        size: int,
        *,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        with self._connect() as connection:
            collection_id = self._collection_id(connection)
            if metadata is None:
                connection.execute(
                    """UPDATE documents SET modified_at=?,mtime_ns=?,size=?
                       WHERE collection_id=? AND path=?""",
                    (modified_at, mtime_ns, size, collection_id, path),
                )
            else:
                connection.execute(
                    """UPDATE documents SET modified_at=?,mtime_ns=?,size=?,metadata_json=?
                       WHERE collection_id=? AND path=?""",
                    (modified_at, mtime_ns, size, json.dumps(metadata, ensure_ascii=False), collection_id, path),
                )

    def restore_archived_document_metadata(
        self,
        path: str | Path,
        *,
        title: str,
        file_type: str,
        imported_at: str,
        modified_at: str,
        metadata: dict[str, Any],
    ) -> None:
        """Restore portable document details after the source file is indexed."""
        canonical = str(Path(path).expanduser().resolve())
        with self._connect() as connection:
            collection_id = self._collection_id(connection)
            cursor = connection.execute(
                """UPDATE documents SET title=?,file_type=?,
                   imported_at=COALESCE(NULLIF(?, ''), imported_at),
                   modified_at=COALESCE(NULLIF(?, ''), modified_at),metadata_json=?
                   WHERE collection_id=? AND path=?""",
                (
                    title,
                    file_type,
                    imported_at,
                    modified_at,
                    json.dumps(metadata, ensure_ascii=False),
                    collection_id,
                    canonical,
                ),
            )
            if not cursor.rowcount:
                raise ValueError(f"Document '{canonical}' does not exist in collection '{self.collection_name}'")

    def add_document(
        self,
        path: str,
        title: str,
        file_type: str,
        passages: list[
            tuple[str, str] | tuple[str, str, int | None, dict[str, float] | None]
        ],
        *,
        modified_at: str = "",
        mtime_ns: int = 0,
        size: int = 0,
        checksum: str = "",
        page_count: int | None = None,
        searchable_pages: int = 0,
        ocr_pages: int = 0,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        metadata_json = json.dumps(metadata, ensure_ascii=False) if metadata is not None else None
        with self._connect() as connection:
            collection_id = self._collection_id(connection)
            existing = connection.execute(
                "SELECT id FROM documents WHERE collection_id = ? AND path = ?",
                (collection_id, path),
            ).fetchone()
            if existing:
                old_ids = connection.execute(
                    "SELECT id FROM passages WHERE document_id = ?", (existing["id"],)
                ).fetchall()
                connection.executemany(
                    "DELETE FROM passages_fts WHERE rowid = ?", [(row["id"],) for row in old_ids]
                )
                document_id = existing["id"]
                connection.execute(
                    """UPDATE documents SET title=?,file_type=?,modified_at=?,mtime_ns=?,size=?,
                       checksum=?,page_count=?,searchable_pages=?,ocr_pages=?,
                       imported_at=CURRENT_TIMESTAMP WHERE id=?""",
                    (title, file_type, modified_at, mtime_ns, size, checksum, page_count,
                     searchable_pages, ocr_pages, document_id),
                )
                if metadata_json is not None:
                    connection.execute(
                        "UPDATE documents SET metadata_json=? WHERE id=?",
                        (metadata_json, document_id),
                    )
                connection.execute("DELETE FROM passages WHERE document_id = ?", (document_id,))
            else:
                cursor = connection.execute(
                    """INSERT INTO documents(collection_id,path,title,file_type,modified_at,mtime_ns,size,checksum,
                       metadata_json,page_count,searchable_pages,ocr_pages) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (collection_id, path, title, file_type, modified_at, mtime_ns, size, checksum,
                     metadata_json or "{}", page_count, searchable_pages, ocr_pages),
                )
                document_id = cursor.lastrowid

            for passage in passages:
                content, location = passage[:2]
                page_number = passage[2] if len(passage) > 2 else None
                region = passage[3] if len(passage) > 3 else None
                cursor = connection.execute(
                    """INSERT INTO passages(document_id,content,location,page_number,region_json)
                       VALUES (?,?,?,?,?)""",
                    (
                        document_id,
                        content,
                        location,
                        page_number,
                        json.dumps(region, separators=(",", ":")) if region else None,
                    ),
                )
                connection.execute(
                    "INSERT INTO passages_fts(rowid,content) VALUES (?,?)",
                    (cursor.lastrowid, _fts_content(content)),
                )

    def remove_document(self, path: str) -> dict[str, Any]:
        with self._connect() as connection:
            collection_id = self._collection_id(connection)
            document = self._find_document(connection, collection_id, path)
            return self._remove_document_record(connection, document)

    def remove_document_by_stored_path(self, path: str) -> dict[str, Any]:
        with self._connect() as connection:
            collection_id = self._collection_id(connection)
            document = connection.execute(
                "SELECT id,path,title FROM documents WHERE collection_id = ? AND path = ?",
                (collection_id, path),
            ).fetchone()
            if document is None:
                return {"removed": 0, "path": path, "title": ""}
            return self._remove_document_record(connection, document)

    @staticmethod
    def _remove_document_record(
        connection: sqlite3.Connection, document: sqlite3.Row
    ) -> dict[str, Any]:
        passage_ids = connection.execute(
            "SELECT id FROM passages WHERE document_id = ?", (document["id"],)
        ).fetchall()
        connection.executemany(
            "DELETE FROM passages_fts WHERE rowid = ?", [(row["id"],) for row in passage_ids]
        )
        connection.execute("DELETE FROM documents WHERE id = ?", (document["id"],))
        return {"removed": 1, "path": document["path"], "title": document["title"]}

    def _find_document(
        self, connection: sqlite3.Connection, collection_id: int, path: str
    ) -> sqlite3.Row:
        candidates = connection.execute(
            "SELECT id,path,title FROM documents WHERE collection_id = ?",
            (collection_id,),
        ).fetchall()
        canonical = str(Path(path).expanduser().resolve())
        matches = [row for row in candidates if row["path"] == canonical or row["path"] == path]
        if not matches:
            matches = [row for row in candidates if row["title"] == path or Path(row["path"]).name == path]
        if len(matches) > 1:
            raise ValueError(f"'{path}' matches multiple documents; use a full path")
        if not matches:
            raise ValueError(f"Document '{path}' does not exist in collection '{self.collection_name}'")
        return matches[0]

    def documents(self) -> list[dict[str, object]]:
        with self._connect() as connection:
            collection_id = self._collection_id(connection)
            rows = connection.execute(
                """SELECT d.id, d.path, d.title, d.file_type, d.imported_at, d.modified_at,
                          d.page_count, d.searchable_pages, d.ocr_pages, d.metadata_json,
                          COALESCE((SELECT json_group_array(tag) FROM (
                              SELECT tag FROM document_tags WHERE document_id=d.id ORDER BY tag COLLATE NOCASE
                          )), '[]') AS tags_json
                   FROM documents d WHERE d.collection_id = ? ORDER BY d.title, d.id""",
                (collection_id,),
            ).fetchall()
        return [self._document_row(row) for row in rows]

    def document_catalog(self) -> list[dict[str, object]]:
        """Return documents with one indexed passage for catalog summaries and links."""
        with self._connect() as connection:
            collection_id = self._collection_id(connection)
            rows = connection.execute(
                """SELECT d.id, d.path, d.title, d.file_type, d.imported_at, d.modified_at,
                          d.page_count, d.metadata_json,
                          d.searchable_pages, d.ocr_pages, p.id AS source_id,
                          (SELECT COUNT(*) FROM passages WHERE document_id=d.id) AS passages,
                          p.content AS summary, p.location AS source_location,
                          COALESCE((SELECT json_group_array(tag) FROM (
                              SELECT tag FROM document_tags WHERE document_id=d.id ORDER BY tag COLLATE NOCASE
                          )), '[]') AS tags_json
                   FROM documents d
                   LEFT JOIN passages p ON p.id = (
                       SELECT id FROM passages WHERE document_id = d.id ORDER BY id LIMIT 1
                   )
                   WHERE d.collection_id = ? ORDER BY d.title, d.id""",
                (collection_id,),
            ).fetchall()
        return [self._document_row(row) for row in rows]

    @staticmethod
    def _document_row(row: sqlite3.Row) -> dict[str, Any]:
        document = {**dict(row), "metadata": json.loads(row["metadata_json"])}
        document["tags"] = json.loads(row["tags_json"]) if "tags_json" in row.keys() else []
        return document

    @staticmethod
    def _normalize_tags(tags: list[str]) -> list[str]:
        if len(tags) > 50:
            raise ValueError("每份资料最多设置 50 个标签")
        normalized: list[str] = []
        seen: set[str] = set()
        for value in tags:
            if not isinstance(value, str):
                raise ValueError("标签必须是文字")
            tag = value.strip()
            if not tag:
                continue
            if len(tag) > 40:
                raise ValueError("标签不能超过 40 个字符")
            key = tag.casefold()
            if key not in seen:
                seen.add(key)
                normalized.append(tag)
        return normalized

    def set_document_tags(self, document_id: int, tags: list[str]) -> dict[str, Any]:
        """Replace a document's custom tags and return the updated document."""
        normalized = self._normalize_tags(tags)
        with self._connect() as connection:
            collection_id = self._collection_id(connection)
            row = connection.execute(
                "SELECT id FROM documents WHERE id=? AND collection_id=?",
                (document_id, collection_id),
            ).fetchone()
            if row is None:
                raise ValueError("找不到此知识库中的文档")
            connection.execute("DELETE FROM document_tags WHERE document_id=?", (document_id,))
            connection.executemany(
                "INSERT INTO document_tags(document_id, tag) VALUES (?, ?)",
                [(document_id, tag) for tag in normalized],
            )
        return self.document(document_id)  # type: ignore[return-value]

    def set_documents_tags(self, document_ids: list[int], tags: list[str]) -> dict[str, Any]:
        """Replace tags on a selected set of documents as one transaction."""
        normalized = self._normalize_tags(tags)
        unique_ids = list(dict.fromkeys(document_ids))
        if not unique_ids:
            raise ValueError("请至少选择一份文档")
        with self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            collection_id = self._collection_id(connection)
            placeholders = ",".join("?" for _ in unique_ids)
            rows = connection.execute(
                f"SELECT id FROM documents WHERE collection_id=? AND id IN ({placeholders})",
                [collection_id, *unique_ids],
            ).fetchall()
            if len(rows) != len(unique_ids):
                raise ValueError("所选文档中有文档不属于当前知识库")
            connection.execute(
                f"DELETE FROM document_tags WHERE document_id IN ({placeholders})", unique_ids
            )
            if normalized:
                connection.executemany(
                    "INSERT INTO document_tags(document_id, tag) VALUES (?, ?)",
                    [(document_id, tag) for document_id in unique_ids for tag in normalized],
                )
        return {"updated": len(unique_ids), "document_ids": unique_ids, "tags": normalized}

    def document_tags(self) -> list[str]:
        """Return all distinct tags currently used in this collection."""
        with self._connect() as connection:
            collection_id = self._collection_id(connection)
            rows = connection.execute(
                """SELECT DISTINCT t.tag FROM document_tags t
                   JOIN documents d ON d.id=t.document_id
                   WHERE d.collection_id=? ORDER BY t.tag COLLATE NOCASE""",
                (collection_id,),
            ).fetchall()
        return [row["tag"] for row in rows]

    def document_tags_for(self, document_id: int) -> list[str]:
        """Return tags for one document in this collection, or an empty list."""
        with self._connect() as connection:
            collection_id = self._collection_id(connection)
            rows = connection.execute(
                """SELECT t.tag FROM document_tags t JOIN documents d ON d.id=t.document_id
                   WHERE d.collection_id=? AND d.id=? ORDER BY t.tag COLLATE NOCASE""",
                (collection_id, document_id),
            ).fetchall()
        return [row["tag"] for row in rows]

    def passage_tags(self, passage_id: int) -> list[str]:
        """Return tags on the document containing a passage in this collection."""
        with self._connect() as connection:
            collection_id = self._collection_id(connection)
            rows = connection.execute(
                """SELECT t.tag FROM document_tags t
                   JOIN documents d ON d.id=t.document_id
                   JOIN passages p ON p.document_id=d.id
                   WHERE d.collection_id=? AND p.id=? ORDER BY t.tag COLLATE NOCASE""",
                (collection_id, passage_id),
            ).fetchall()
        return [row["tag"] for row in rows]

    def add_table(
        self,
        table_id: str,
        path: str | Path,
        filename: str,
        file_format: str,
        metadata: dict[str, Any],
        *,
        imported_at: str | None = None,
        replace_existing: bool = True,
    ) -> dict[str, Any]:
        """Register an uploaded table in this collection, replacing the same filename."""
        canonical_path = str(Path(path).expanduser().resolve())
        with self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            collection_id = self._collection_id(connection)
            existing = connection.execute(
                """SELECT table_id, path FROM collection_tables
                   WHERE collection_id = ? AND filename = ? COLLATE NOCASE""",
                (collection_id, filename),
            ).fetchone()
            if existing and not replace_existing:
                raise ValueError(f"知识库「{self.collection_name}」中已存在同名表格「{filename}」。")
            previous_path = existing["path"] if existing else None
            selected_id = existing["table_id"] if existing else table_id
            if existing:
                connection.execute(
                    """UPDATE collection_tables SET path = ?, format = ?, metadata_json = ?,
                       imported_at = COALESCE(NULLIF(?, ''), CURRENT_TIMESTAMP)
                       WHERE table_id = ?""",
                    (canonical_path, file_format, json.dumps(metadata), imported_at, selected_id),
                )
            else:
                connection.execute(
                    """INSERT INTO collection_tables
                       (table_id, collection_id, filename, format, path, metadata_json, imported_at)
                       VALUES (?, ?, ?, ?, ?, ?, COALESCE(NULLIF(?, ''), CURRENT_TIMESTAMP))""",
                    (
                        selected_id, collection_id, filename, file_format,
                        canonical_path, json.dumps(metadata), imported_at,
                    ),
                )
        return {"table_id": selected_id, "previous_path": previous_path, "path": canonical_path}

    def tables(self) -> list[dict[str, Any]]:
        with self._connect() as connection:
            collection_id = self._collection_id(connection)
            rows = connection.execute(
                """SELECT table_id, filename, format, path, metadata_json, imported_at
                   FROM collection_tables WHERE collection_id = ?
                   ORDER BY filename COLLATE NOCASE""",
                (collection_id,),
            ).fetchall()
        tables = []
        for row in rows:
            metadata = json.loads(row["metadata_json"])
            tables.append({
                "table_id": row["table_id"],
                "filename": row["filename"],
                "format": row["format"],
                "path": row["path"],
                "imported_at": row["imported_at"],
                **metadata,
                "metadata": metadata,
            })
        return tables

    def table_record(self, table_id: str) -> dict[str, Any] | None:
        with self._connect() as connection:
            collection_id = self._collection_id(connection)
            row = connection.execute(
                """SELECT table_id, collection_id, filename, format, path, metadata_json, imported_at
                   FROM collection_tables WHERE collection_id = ? AND table_id = ?""",
                (collection_id, table_id),
            ).fetchone()
        return self._table_row(row) if row else None

    def table_record_by_id(self, table_id: str) -> dict[str, Any] | None:
        with self._connect() as connection:
            row = connection.execute(
                """SELECT t.table_id, t.collection_id, c.name AS collection, t.filename,
                          t.format, t.path, t.metadata_json, t.imported_at
                   FROM collection_tables t JOIN collections c ON c.id = t.collection_id
                   WHERE t.table_id = ?""",
                (table_id,),
            ).fetchone()
        return self._table_row(row) if row else None

    @staticmethod
    def _table_row(row: sqlite3.Row) -> dict[str, Any]:
        return {**dict(row), "metadata": json.loads(row["metadata_json"])}

    def remove_table(self, table_id: str) -> dict[str, Any]:
        with self._connect() as connection:
            collection_id = self._collection_id(connection)
            row = connection.execute(
                """SELECT table_id, filename, path FROM collection_tables
                   WHERE collection_id = ? AND table_id = ?""",
                (collection_id, table_id),
            ).fetchone()
            if row is None:
                raise ValueError(f"Table '{table_id}' does not exist in collection '{self.collection_name}'")
            connection.execute("DELETE FROM collection_tables WHERE table_id = ?", (table_id,))
        return dict(row)

    def document(self, document_id: int) -> dict[str, object] | None:
        with self._connect() as connection:
            collection_id = self._collection_id(connection)
            row = connection.execute(
                """SELECT d.id, d.path, d.title, d.file_type, d.imported_at, d.modified_at,
                          d.page_count, d.searchable_pages, d.ocr_pages, d.metadata_json,
                          (SELECT COUNT(*) FROM passages WHERE document_id=d.id) AS passages,
                          COALESCE((SELECT json_group_array(tag) FROM (
                              SELECT tag FROM document_tags WHERE document_id=d.id ORDER BY tag COLLATE NOCASE
                          )), '[]') AS tags_json
                   FROM documents d """
                "WHERE id = ? AND collection_id = ?",
                (document_id, collection_id),
            ).fetchone()
        return self._document_row(row) if row is not None else None

    def document_passages(self, document_id: int) -> list[Passage]:
        """Return all extracted passages for one document in their original order."""
        with self._connect() as connection:
            collection_id = self._collection_id(connection)
            rows = connection.execute(
                """SELECT p.id,d.id AS document_id,d.title,p.content,p.location,p.page_number,p.region_json,d.metadata_json,
                          d.path,d.file_type,d.modified_at,c.name
                   FROM passages p JOIN documents d ON d.id=p.document_id
                   JOIN collections c ON c.id=d.collection_id
                   WHERE d.id=? AND d.collection_id=? ORDER BY p.id""",
                (document_id, collection_id),
            ).fetchall()
        return [
            Passage(
                id=row["id"], document=row["title"], title=row["title"], content=row["content"],
                location=row["location"], path=row["path"], file_type=row["file_type"],
                modified_at=row["modified_at"], collection=row["name"],
                page=row["page_number"], region=json.loads(row["region_json"]) if row["region_json"] else None,
                metadata=json.loads(row["metadata_json"]), document_id=row["document_id"],
            )
            for row in rows
        ]

    def search(
        self,
        query: str,
        limit: int = 8,
        *,
        file: str | None = None,
        file_type: str | None = None,
        modified_after: str | None = None,
        modified_before: str | None = None,
        tags: list[str] | None = None,
        document_ids: list[int] | None = None,
    ) -> list[Passage]:
        return self._search(
            query,
            limit,
            file=file,
            file_type=file_type,
            modified_after=modified_after,
            modified_before=modified_before,
            tags=tags,
            document_ids=document_ids,
        )

    def search_document(self, document_id: int, query: str, limit: int = 8) -> list[Passage]:
        return self._search(query, limit, document_id=document_id)

    def document_matches_filters(
        self,
        document_id: int,
        *,
        file: str | None = None,
        file_type: str | None = None,
        modified_after: str | None = None,
        modified_before: str | None = None,
        tags: list[str] | None = None,
        document_ids: list[int] | None = None,
    ) -> bool:
        """Return whether a document belongs to the supplied search scope."""
        if document_ids is not None and document_id not in document_ids:
            return False
        where = ["d.id = ?", "d.collection_id = ?"]
        parameters: list[object] = [document_id]
        with self._connect() as connection:
            parameters.append(self._collection_id(connection))
            if file:
                file_path = Path(file).expanduser()
                file_value = file_path.as_posix()
                canonical_path = (
                    str(file_path.resolve())
                    if file_path.is_absolute() or len(file_path.parts) > 1
                    else file
                )
                escaped_file = file_value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
                where.append("(d.path = ? OR d.title = ? OR d.path LIKE ? ESCAPE '\\')")
                parameters.extend([canonical_path, file, f"%/{escaped_file}"])
            if file_type:
                where.append("d.file_type = ?")
                parameters.append(file_type.lower().lstrip("."))
            if modified_after:
                where.append("date(d.modified_at) >= date(?)")
                parameters.append(modified_after)
            if modified_before:
                where.append("date(d.modified_at) <= date(?)")
                parameters.append(modified_before)
            normalized_tags = self._normalize_tags(tags or [])
            if normalized_tags:
                placeholders = ",".join("?" for _ in normalized_tags)
                where.append(
                    f"EXISTS (SELECT 1 FROM document_tags dt WHERE dt.document_id=d.id "
                    f"AND dt.tag IN ({placeholders}))"
                )
                parameters.extend(normalized_tags)
            return connection.execute(
                f"SELECT 1 FROM documents d WHERE {' AND '.join(where)} LIMIT 1",
                parameters,
            ).fetchone() is not None

    def _search(
        self,
        query: str,
        limit: int,
        document_id: int | None = None,
        *,
        file: str | None = None,
        file_type: str | None = None,
        modified_after: str | None = None,
        modified_before: str | None = None,
        tags: list[str] | None = None,
        document_ids: list[int] | None = None,
    ) -> list[Passage]:
        if document_ids is not None and not document_ids:
            return []
        terms = _query_terms(query)
        if not terms:
            return []
        match = " OR ".join(f'"{term}"' for term in terms[:80])
        parameters: list[object] = [match]
        where = ["passages_fts MATCH ?", "d.collection_id = ?"]
        with self._connect() as connection:
            collection_id = self._collection_id(connection)
            parameters.append(collection_id)
            if document_id is not None:
                where.append("p.document_id = ?")
                parameters.append(document_id)
            if document_ids is not None:
                placeholders = ",".join("?" for _ in document_ids)
                where.append(f"p.document_id IN ({placeholders})")
                parameters.extend(document_ids)
            if file:
                where.append("(d.path = ? OR d.title = ? OR d.path LIKE ? ESCAPE '\\')")
                file_path = Path(file).expanduser()
                file_value = file_path.as_posix()
                canonical_path = (
                    str(file_path.resolve())
                    if file_path.is_absolute() or len(file_path.parts) > 1
                    else file
                )
                escaped_file = file_value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
                parameters.extend([canonical_path, file, f"%/{escaped_file}"])
            if file_type:
                where.append("d.file_type = ?")
                parameters.append(file_type.lower().lstrip("."))
            if modified_after:
                where.append("date(d.modified_at) >= date(?)")
                parameters.append(modified_after)
            if modified_before:
                where.append("date(d.modified_at) <= date(?)")
                parameters.append(modified_before)
            normalized_tags = self._normalize_tags(tags or [])
            if normalized_tags:
                tag_placeholders = ",".join("?" for _ in normalized_tags)
                where.append(
                    f"EXISTS (SELECT 1 FROM document_tags dt WHERE dt.document_id=d.id "
                    f"AND dt.tag IN ({tag_placeholders}))"
                )
                parameters.extend(normalized_tags)
            parameters.append(max(1, min(limit, 50)))
            rows = connection.execute(
                f"""
                SELECT p.id, d.id AS document_id, d.title, d.path, d.file_type, d.modified_at, c.name AS collection,
                       p.content, p.location, p.page_number, p.region_json, d.metadata_json,
                       bm25(passages_fts) AS rank
                FROM passages_fts
                JOIN passages p ON p.id = passages_fts.rowid
                JOIN documents d ON d.id = p.document_id
                JOIN collections c ON c.id=d.collection_id
                WHERE {' AND '.join(where)}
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
                path=row["path"],
                file_type=row["file_type"],
                modified_at=row["modified_at"],
                collection=row["collection"],
                page=row["page_number"],
                region=json.loads(row["region_json"]) if row["region_json"] else None,
                metadata=json.loads(row["metadata_json"]),
                document_id=row["document_id"],
            )
            for row in rows
        ]

    def passage(self, passage_id: int) -> Passage | None:
        with self._connect() as connection:
            collection_id = self._collection_id(connection)
            row = connection.execute(
                """SELECT p.id,d.id AS document_id,d.title,p.content,p.location,p.page_number,p.region_json,d.metadata_json,
                          d.path,d.file_type,d.modified_at,c.name
                   FROM passages p JOIN documents d ON d.id=p.document_id
                   JOIN collections c ON c.id=d.collection_id
                   WHERE p.id=? AND d.collection_id=?""",
                (passage_id, collection_id),
            ).fetchone()
        if row is None:
            return None
        return Passage(
            id=row["id"], document=row["title"], title=row["title"], content=row["content"],
            location=row["location"], path=row["path"], file_type=row["file_type"],
            modified_at=row["modified_at"], collection=row["name"],
            page=row["page_number"],
            region=json.loads(row["region_json"]) if row["region_json"] else None,
            metadata=json.loads(row["metadata_json"]),
            document_id=row["document_id"],
        )

    def page_passages(self, path: str | Path, page: int) -> list[Passage]:
        """Return indexed passages for one original PDF page, in document order."""
        canonical = str(Path(path).expanduser().resolve())
        with self._connect() as connection:
            collection_id = self._collection_id(connection)
            rows = connection.execute(
                """SELECT p.id,d.id AS document_id,d.title,p.content,p.location,p.page_number,p.region_json,d.metadata_json,
                          d.path,d.file_type,d.modified_at,c.name
                   FROM passages p JOIN documents d ON d.id=p.document_id
                   JOIN collections c ON c.id=d.collection_id
                   WHERE d.collection_id=? AND d.path=? AND p.page_number=?
                   ORDER BY p.id""",
                (collection_id, canonical, page),
            ).fetchall()
        return [
            Passage(
                id=row["id"], document=row["title"], title=row["title"], content=row["content"],
                location=row["location"], path=row["path"], file_type=row["file_type"],
                modified_at=row["modified_at"], collection=row["name"],
                page=row["page_number"], region=json.loads(row["region_json"]) if row["region_json"] else None,
                metadata=json.loads(row["metadata_json"]),
                document_id=row["document_id"],
            )
            for row in rows
        ]


def passage_json(passage: Passage, excerpt_limit: int = 480) -> dict[str, Any]:
    excerpt = passage.content.strip()
    if len(excerpt) > excerpt_limit:
        excerpt = excerpt[:excerpt_limit].rsplit(" ", 1)[0].rstrip() + "…"
    is_audio = passage.file_type.lower().lstrip(".") in {"wav", "mp3", "m4a", "flac", "ogg"}
    url = f"/audio/{passage.id}" if is_audio else f"/source/{passage.id}"
    if passage.collection != "default":
        url += f"?collection={quote(passage.collection)}"
    return {
        "id": passage.id,
        "document_id": passage.document_id,
        "document": passage.document,
        "title": passage.title,
        "file": passage.path,
        "file_type": passage.file_type,
        "modified_at": passage.modified_at,
        "collection": passage.collection,
        "excerpt": excerpt,
        "location": passage.location,
        "page": passage.page,
        "region": passage.region,
        "url": url,
        "score": passage.score,
    }
