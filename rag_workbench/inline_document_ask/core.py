"""Validation for inline questions from the original-document reader."""

from __future__ import annotations

import re

from local_rag.storage import Collection, Passage, passage_json


def _normalize_text(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def verify_selection(
    collection: Collection, selected_text: str | None, passage_id: int | None
) -> tuple[Passage, str] | None:
    """Return a selected passage and text only when the text exists in this collection."""
    if selected_text is None and passage_id is None:
        return None
    text = (selected_text or "").strip()
    if not text or passage_id is None:
        raise ValueError("请从原文中选择有效片段后再提问。")
    passage = collection.passage(passage_id)
    if passage is None or _normalize_text(text) not in _normalize_text(passage.content):
        raise ValueError("所选原文不属于当前知识库，请返回原文重新选择。")
    return passage, text


def selection_source_url(passage: Passage) -> str:
    """Build a same-collection link that opens at the passage text in the reader."""
    url = str(passage_json(passage)["url"])
    return f"{url}#annotation-source-text"
