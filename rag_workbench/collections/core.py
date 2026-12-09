"""Operations for managing documents across knowledge-base collections."""

from __future__ import annotations

import sqlite3
from typing import Any

from local_rag.storage import Collection


def move_document(
    collection: Collection, path: str, destination_collection: str
) -> dict[str, Any]:
    """Move a document and its existing passages into another collection."""
    if destination_collection == collection.collection_name:
        raise ValueError("请选择其他知识库空间")

    try:
        with collection._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            source_id = collection._collection_id(connection)
            destination = connection.execute(
                "SELECT id FROM collections WHERE name = ?", (destination_collection,)
            ).fetchone()
            if destination is None:
                raise ValueError(f"知识库空间“{destination_collection}”不存在")

            document = collection._find_document(connection, source_id, path)
            connection.execute(
                "UPDATE documents SET collection_id = ? WHERE id = ? AND collection_id = ?",
                (destination["id"], document["id"], source_id),
            )
            has_annotations = connection.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='source_annotations'"
            ).fetchone()
            if has_annotations:
                connection.execute(
                    "UPDATE source_annotations SET collection_id = ? WHERE document_id = ?",
                    (destination["id"], document["id"]),
                )
    except sqlite3.IntegrityError as error:
        raise ValueError(
            f"知识库空间“{destination_collection}”中已有资料“{path}”"
        ) from error

    return {
        "moved": 1,
        "path": document["path"],
        "title": document["title"],
        "collection": destination_collection,
    }
