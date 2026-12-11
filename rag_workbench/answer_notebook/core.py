"""按问题标题或关键词搜索已有的问答收藏。"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from local_rag.storage import Collection
from rag_workbench.answer_bookmarks import list_bookmarks


def search_bookmarks(
    collection: Collection,
    query: str,
    *,
    bookmarks: list[dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    """按笔记与引用的可见内容匹配全部关键词，保留原列表顺序。"""
    terms = [term.casefold() for term in query.split() if term]
    bookmarks = list_bookmarks(collection) if bookmarks is None else bookmarks
    if not terms:
        return bookmarks

    def matches(bookmark: Mapping[str, Any]) -> bool:
        text = [
            str(bookmark.get(field) or "")
            for field in ("question", "answer", "topic", "note")
        ]
        for source in bookmark.get("sources", []):
            text.extend(
                str(source.get(field) or "")
                for field in ("title", "document", "location", "excerpt")
            )
        searchable = "\n".join(text).casefold()
        return all(term in searchable for term in terms)

    return [bookmark for bookmark in bookmarks if matches(bookmark)]
