"""Verified questions about text selected in the original-document reader."""

from __future__ import annotations

import re

from local_rag.answer import answer_question, validate_selected_passage_scope
from local_rag.storage import Collection, Passage, passage_json


def _normalize_text(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def verify_selection(
    collection: Collection,
    selected_text: str | None,
    passage_id: int | None,
    start_offset: int | None = None,
    end_offset: int | None = None,
) -> tuple[Passage, str] | None:
    """Return a verified passage and selection; offsets address passage.content."""
    if selected_text is None and passage_id is None:
        if start_offset is not None or end_offset is not None:
            raise ValueError("选区位置不完整，请返回原文重新选择。")
        return None
    text = (selected_text or "").strip()
    if not text or passage_id is None:
        raise ValueError("请从原文中选择有效片段后再提问。")
    if (start_offset is None) != (end_offset is None):
        raise ValueError("选区位置不完整，请返回原文重新选择。")
    passage = collection.passage(passage_id)
    if passage is None:
        raise ValueError("所选原文不属于当前知识库，请返回原文重新选择。")
    if start_offset is not None and end_offset is not None:
        if start_offset < 0 or end_offset <= start_offset or end_offset > len(passage.content):
            raise ValueError("所选原文位置已失效，请返回原文重新选择。")
        if _normalize_text(passage.content[start_offset:end_offset]) != _normalize_text(text):
            raise ValueError("所选原文位置与文本不匹配，请返回原文重新选择。")
    elif _normalize_text(text) not in _normalize_text(passage.content):
        raise ValueError("所选原文不属于当前知识库，请返回原文重新选择。")
    return passage, text


def selection_source_url(
    passage: Passage,
    text: str | None = None,
    start_offset: int | None = None,
    end_offset: int | None = None,
) -> str:
    """Build a reader URL that returns to this passage and its selected range."""
    url = str(passage_json(passage)["url"])
    if start_offset is not None and end_offset is not None:
        separator = "&" if "?" in url else "?"
        return f"{url}{separator}selection_start={start_offset}&selection_end={end_offset}#selection-highlight"
    return f"{url}#annotation-source-text"


def _document_context(
    collection: Collection, passage: Passage, query: str
) -> list[Passage]:
    record = collection.document_record(passage.path)
    if not record:
        return []
    related = collection.search_document(record["id"], query, limit=4)
    if not related:
        return []
    return [item for item in related if item.id != passage.id][:3]


def answer_selection(
    collection: Collection,
    question: str,
    selection: tuple[Passage, str],
    *,
    start_offset: int | None = None,
    end_offset: int | None = None,
    history: list[dict[str, str]] | None = None,
    **filters: object,
) -> dict[str, object]:
    """Answer with the selected excerpt, its document context, and normal citations."""
    passage, text = selection
    turns = [
        {"question": item["question"].strip(), "answer": item["answer"].strip()}
        for item in (history or [])[-8:]
        if item.get("question", "").strip() and item.get("answer", "").strip()
    ]
    # Questions like “解释这段” carry no useful retrieval terms by themselves.
    # Lead with the selected text so its key terms survive the search token limit.
    context_query = " ".join(
        [text, question, *(turn["question"] for turn in turns[-3:])]
    )
    validate_selected_passage_scope(
        collection,
        passage,
        file=filters.get("file"),
        file_type=filters.get("file_type"),
        modified_after=filters.get("modified_after"),
        modified_before=filters.get("modified_before"),
        document_tags=filters.get("document_tags"),
        document_ids=filters.get("document_ids"),
    )
    document_context = _document_context(collection, passage, context_query)
    result = answer_question(
        collection,
        question,
        selected_text=text,
        selected_passage=passage,
        additional_context=document_context,
        history=turns,
        **filters,
    )
    selected = {
        "text": text,
        "passage_id": passage.id,
        "source_url": selection_source_url(passage, text, start_offset, end_offset),
        "title": passage.title,
        "location": passage.location,
        "page": passage.page,
    }
    if start_offset is not None and end_offset is not None:
        selected["start_offset"] = start_offset
        selected["end_offset"] = end_offset
    result["selection"] = selected
    return result


__all__ = ["answer_selection", "selection_source_url", "verify_selection"]
