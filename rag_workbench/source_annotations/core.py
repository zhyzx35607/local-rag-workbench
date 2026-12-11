"""按知识库空间保存并重新定位原文批注。"""

from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from typing import Any
from urllib.parse import quote

from local_rag.storage import Collection


def _connection(collection: Collection) -> sqlite3.Connection:
    connection = collection._connect()
    connection.execute(
        """CREATE TABLE IF NOT EXISTS source_annotations (
               id INTEGER PRIMARY KEY,
               collection_id INTEGER NOT NULL REFERENCES collections(id) ON DELETE CASCADE,
               document_id INTEGER NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
               passage_id INTEGER,
               quote TEXT NOT NULL,
               note TEXT NOT NULL,
               start_offset INTEGER NOT NULL,
               end_offset INTEGER NOT NULL,
               anchor_content TEXT NOT NULL,
               location TEXT NOT NULL,
               created_at TEXT NOT NULL,
               updated_at TEXT NOT NULL
           )"""
    )
    connection.execute(
        "CREATE INDEX IF NOT EXISTS source_annotations_collection_document "
        "ON source_annotations(collection_id, document_id, updated_at DESC)"
    )
    return connection


def _collection_id(collection: Collection, connection: sqlite3.Connection) -> int:
    return collection._collection_id(connection)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _shared_edge(left: str, right: str, *, reversed_text: bool = False) -> int:
    if reversed_text:
        left, right = left[::-1], right[::-1]
    shared = 0
    for first, second in zip(left, right):
        if first != second:
            break
        shared += 1
    return shared


def _context_score(
    content: str,
    start: int,
    end: int,
    anchor: str,
    anchor_start: int,
    anchor_end: int,
) -> int:
    """比较摘录前后的原文，帮助区分文档中相同的重复摘录。"""
    prefix = anchor[max(0, anchor_start - 80):anchor_start]
    suffix = anchor[anchor_end:anchor_end + 80]
    current_prefix = content[max(0, start - len(prefix)):start]
    current_suffix = content[end:end + len(suffix)]
    return (
        _shared_edge(prefix, current_prefix, reversed_text=True)
        + _shared_edge(suffix, current_suffix)
    )


def _row(collection: Collection, row: sqlite3.Row) -> dict[str, Any]:
    """返回批注，并尽可能在当前索引中恢复其原文位置。"""
    passage = collection.passage(row["passage_id"]) if row["passage_id"] is not None else None
    if passage is not None and passage.path != row["source"]:
        passage = None

    if (
        passage is not None
        and passage.content == row["anchor_content"]
        and passage.location == row["location"]
    ):
        start = row["start_offset"]
        end = row["end_offset"]
        if passage.content[start:end] != row["quote"]:
            passage = None
    else:
        passage = None

    if passage is None:
        candidates = collection.document_passages(row["document_id"])
        matches: list[tuple[Any, int]] = []
        for candidate in candidates:
            search_from = 0
            while True:
                start = candidate.content.find(row["quote"], search_from)
                if start < 0:
                    break
                matches.append((candidate, start))
                search_from = start + 1
        if matches:
            same_anchor = [
                item for item in matches
                if item[0].content == row["anchor_content"]
                and item[1] == row["start_offset"]
            ]
            same_location_and_offset = [
                item for item in matches
                if item[0].location == row["location"]
                and item[1] == row["start_offset"]
            ]
            exact_passage = [item for item in matches if item[0].content == row["anchor_content"]]
            same_location = [item for item in matches if item[0].location == row["location"]]
            context_scores = [
                (
                    _context_score(
                        candidate.content,
                        start,
                        start + len(row["quote"]),
                        row["anchor_content"],
                        row["start_offset"],
                        row["end_offset"],
                    ),
                    candidate,
                    start,
                )
                for candidate, start in matches
            ]
            best_context_score = max(score for score, _, _ in context_scores)
            best_context_matches = [
                (candidate, start)
                for score, candidate, start in context_scores
                if score == best_context_score
            ]
            if len(same_anchor) == 1:
                passage, start = same_anchor[0]
            elif len(exact_passage) == 1:
                passage, start = exact_passage[0]
            elif best_context_score >= 8 and len(best_context_matches) == 1:
                passage, start = best_context_matches[0]
            elif len(same_location_and_offset) == 1:
                passage, start = same_location_and_offset[0]
            elif len(same_location) == 1:
                passage, start = same_location[0]
            elif len(matches) == 1:
                passage, start = matches[0]
            else:
                passage = None
        if passage is not None:
            end = start + len(row["quote"])
        else:
            start = row["start_offset"]
            end = row["end_offset"]

    result = {
        "id": row["id"],
        "quote": row["quote"],
        "note": row["note"],
        "document_id": row["document_id"],
        "passage_id": passage.id if passage is not None else None,
        "start_offset": start,
        "end_offset": end,
        "title": row["title"],
        "location": passage.location if passage is not None else row["location"],
        "source": row["source"],
        "href": (
            f"/source/{passage.id}?collection={quote(collection.collection_name, safe='')}"
            f"&annotation={row['id']}#annotation-{row['id']}"
            if passage is not None
            else None
        ),
        "anchored": passage is not None,
        "collection": collection.collection_name,
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }
    return result


def create_annotation(
    collection: Collection,
    passage_id: int,
    quote: str,
    start_offset: int,
    end_offset: int,
    note: str,
) -> dict[str, Any]:
    """将所选片段及个人批注保存到当前知识库空间。偏移按 Unicode 码点计算。"""
    note = note.strip()
    if not quote:
        raise ValueError("请先选择一段原文")
    if not note:
        raise ValueError("请填写批注内容")
    timestamp = _now()
    with _connection(collection) as connection:
        connection.execute("BEGIN IMMEDIATE")
        passage = collection.passage(passage_id)
        if passage is None:
            raise ValueError("找不到这段原文，请刷新资料后重试")
        if (
            isinstance(start_offset, bool)
            or isinstance(end_offset, bool)
            or not isinstance(start_offset, int)
            or not isinstance(end_offset, int)
            or start_offset < 0
            or end_offset <= start_offset
            or end_offset > len(passage.content)
            or passage.content[start_offset:end_offset] != quote
        ):
            raise ValueError("选中内容已变化，请重新选择原文")
        document_id = _document_id(collection, passage.id)
        collection_id = _collection_id(collection, connection)
        cursor = connection.execute(
            """INSERT INTO source_annotations
               (collection_id, document_id, passage_id, quote, note, start_offset,
                end_offset, anchor_content, location, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                collection_id,
                document_id,
                passage.id,
                quote,
                note,
                start_offset,
                end_offset,
                passage.content,
                passage.location,
                timestamp,
                timestamp,
            ),
        )
        annotation_id = int(cursor.lastrowid)
        row = connection.execute(
            """SELECT a.*, d.path AS source, d.title
               FROM source_annotations a JOIN documents d ON d.id=a.document_id
               WHERE a.id=? AND a.collection_id=?""",
            (annotation_id, collection_id),
        ).fetchone()
    return _row(collection, row)


def _document_id(collection: Collection, passage_id: int) -> int:
    with collection._connect() as connection:
        row = connection.execute(
            """SELECT d.id FROM passages p JOIN documents d ON d.id=p.document_id
               WHERE p.id=? AND d.collection_id=?""",
            (passage_id, _collection_id(collection, connection)),
        ).fetchone()
    if row is None:
        raise ValueError("找不到这段原文，请刷新资料后重试")
    return int(row["id"])


def get_annotation(collection: Collection, annotation_id: int) -> dict[str, Any] | None:
    with _connection(collection) as connection:
        row = connection.execute(
            """SELECT a.*, d.path AS source, d.title
               FROM source_annotations a JOIN documents d ON d.id=a.document_id
               WHERE a.id=? AND a.collection_id=?""",
            (annotation_id, _collection_id(collection, connection)),
        ).fetchone()
    return _row(collection, row) if row is not None else None


def update_annotation(collection: Collection, annotation_id: int, note: str) -> dict[str, Any] | None:
    note = note.strip()
    if not note:
        raise ValueError("请填写批注内容")
    with _connection(collection) as connection:
        collection_id = _collection_id(collection, connection)
        cursor = connection.execute(
            """UPDATE source_annotations SET note=?, updated_at=?
               WHERE id=? AND collection_id=?""",
            (note, _now(), annotation_id, collection_id),
        )
        if not cursor.rowcount:
            return None
        row = connection.execute(
            """SELECT a.*, d.path AS source, d.title
               FROM source_annotations a JOIN documents d ON d.id=a.document_id
               WHERE a.id=? AND a.collection_id=?""",
            (annotation_id, collection_id),
        ).fetchone()
    return _row(collection, row)


def delete_annotation(collection: Collection, annotation_id: int) -> bool:
    with _connection(collection) as connection:
        cursor = connection.execute(
            "DELETE FROM source_annotations WHERE id=? AND collection_id=?",
            (annotation_id, _collection_id(collection, connection)),
        )
    return bool(cursor.rowcount)


def list_annotations(
    collection: Collection,
    query: str = "",
    document_id: int | None = None,
    passage_id: int | None = None,
    source: str | None = None,
) -> list[dict[str, Any]]:
    """按批注内容、摘录、资料或段落筛选当前知识库的批注。"""
    where = ["a.collection_id=?"]
    parameters: list[Any] = []
    if document_id is not None:
        where.append("a.document_id=?")
        parameters.append(document_id)
    if source:
        where.append("(d.path=? OR d.title=? OR d.path LIKE ? ESCAPE '\\')")
        escaped = source.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        parameters.extend((source, source, f"%/{escaped}"))
    if query.strip():
        where.append("(a.note LIKE ? ESCAPE '\\' OR a.quote LIKE ? ESCAPE '\\')")
        escaped = query.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        parameters.extend((f"%{escaped}%", f"%{escaped}%"))

    with _connection(collection) as connection:
        parameters.insert(0, _collection_id(collection, connection))
        rows = connection.execute(
            f"""SELECT a.*, d.path AS source, d.title
                FROM source_annotations a JOIN documents d ON d.id=a.document_id
                WHERE {' AND '.join(where)}
                ORDER BY a.updated_at DESC, a.id DESC""",
            parameters,
        ).fetchall()
    annotations = [_row(collection, row) for row in rows]
    if passage_id is not None:
        annotations = [
            annotation for annotation in annotations
            if annotation["passage_id"] == passage_id
        ]
    return annotations
