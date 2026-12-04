"""Build and export evidence-linked FAQs from a local collection."""

from __future__ import annotations

import html
import re
from typing import Any

from .answer import (
    _extractive_answer,
    _generation_request,
    generation_config,
)
from .storage import _QUERY_STOP_WORDS, Collection, Passage, passage_json

NO_ANSWER = "No answer found in the selected documents."


def _question_terms(question: str) -> set[str]:
    return {
        term.lower()
        for term in re.findall(r"[^\W_]+", question, flags=re.UNICODE)
        if term.lower() not in _QUERY_STOP_WORDS
    }


def _has_relevant_evidence(question: str, passages: list[Passage]) -> list[Passage]:
    """Drop OR-search matches that share only one incidental term with a question."""
    terms = _question_terms(question)
    if not terms:
        return []
    required = 1 if len(terms) == 1 else 2
    relevant = []
    for passage in passages:
        passage_terms = set(re.findall(r"[^\W_]+", passage.content.lower(), flags=re.UNICODE))
        if len(terms & passage_terms) >= required:
            relevant.append(passage)
    return relevant


def _retrieve(
    collection: Collection,
    question: str,
    selected_documents: list[int] | None,
    limit: int,
) -> list[Passage]:
    if selected_documents is None:
        return collection.search(question, limit=limit)

    documents = []
    for document_id in selected_documents:
        if collection.document(document_id) is None:
            raise ValueError(f"Document {document_id} was not found in collection '{collection.collection_name}'")
        documents.extend(collection.search_document(document_id, question, limit=limit))
    documents.sort(key=lambda passage: passage.score, reverse=True)
    return documents[:limit]


def build_faq(
    collection: Collection,
    questions: list[str],
    selected_documents: list[int] | None = None,
    *,
    limit: int = 5,
    offline: bool = False,
) -> dict[str, Any]:
    """Answer supplied questions from a collection and retain each citation passage."""
    cleaned_questions = [question.strip() for question in questions if question.strip()]
    if not cleaned_questions:
        raise ValueError("Add at least one question")
    if any(len(question) > 2000 for question in cleaned_questions):
        raise ValueError("Questions must be 2000 characters or fewer")

    items: list[dict[str, Any]] = []
    for index, question in enumerate(cleaned_questions, start=1):
        retrieved = _retrieve(collection, question, selected_documents, limit)
        passages = _has_relevant_evidence(question, retrieved)
        sources = [passage_json(passage, excerpt_limit=2000) for passage in passages]
        if not passages:
            items.append(
                {
                    "id": f"faq-{index}",
                    "question": question,
                    "answer": NO_ANSWER,
                    "unanswered": True,
                    "sources": [],
                    "mode": "unanswered",
                }
            )
            continue

        config = None if offline else generation_config()
        notice = None
        mode = "extractive"
        if config:
            try:
                answer = _generation_request(config, question, passages)
                mode = "llm"
            except RuntimeError as error:
                answer = _extractive_answer(question, passages)
                notice = f"Model generation was unavailable; this answer is extracted from the cited passages. {error}"
        else:
            answer = _extractive_answer(question, passages)

        item: dict[str, Any] = {
            "id": f"faq-{index}",
            "question": question,
            "answer": answer,
            "unanswered": False,
            "sources": sources,
            "mode": mode,
        }
        if notice:
            item["notice"] = notice
        items.append(item)
    return {"collection": collection.collection_name, "items": items}


def _items_with_sources(items: list[dict[str, Any]]) -> list[tuple[dict[str, Any], list[dict[str, Any]]]]:
    normalized = []
    for item in items:
        sources = item.get("sources", [])
        normalized.append((item, sources if isinstance(sources, list) else []))
    return normalized


def _markdown_text(value: object) -> str:
    return (
        str(value)
        .replace("\r", " ")
        .replace("\n", " ")
        .replace("\\", "\\\\")
        .replace("[", "\\[")
        .replace("]", "\\]")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )


def faq_markdown(items: list[dict[str, Any]], collection: str) -> str:
    """Render a portable Markdown FAQ with linked citations and included passages."""
    lines = [f"# FAQ: {_markdown_text(collection)}", ""]
    source_sections: list[str] = []
    for item_index, (item, sources) in enumerate(_items_with_sources(items), start=1):
        question = _markdown_text(item.get("question", ""))
        answer = _markdown_text(item.get("answer", NO_ANSWER))
        lines.extend([f"## {item_index}. {question}", "", answer])
        if sources:
            citations = []
            for source_index, source in enumerate(sources, start=1):
                anchor = f"faq-source-{item_index}-{source_index}"
                citations.append(f"[{item_index}.{source_index}](#{anchor})")
                title = _markdown_text(source.get("title", source.get("document", "Source")))
                location = _markdown_text(source.get("location", "Passage"))
                excerpt = _markdown_text(source.get("excerpt", ""))
                source_sections.extend(
                    [
                        f'<a id="{anchor}"></a>',
                        f"### {item_index}.{source_index} · {title} · {location}",
                        "",
                        excerpt,
                        "",
                    ]
                )
            lines[-1] += " " + " ".join(citations)
        lines.append("")
    if source_sections:
        lines.extend(["## Supporting passages", "", *source_sections])
    return "\n".join(lines).rstrip() + "\n"


def faq_html(items: list[dict[str, Any]], collection: str) -> str:
    """Render a standalone HTML FAQ with citations linked to included passages."""
    rendered_items = []
    source_sections = []
    for item_index, (item, sources) in enumerate(_items_with_sources(items), start=1):
        question = html.escape(str(item.get("question", "")))
        answer = html.escape(str(item.get("answer", NO_ANSWER))).replace("\n", "<br>")
        citations = []
        for source_index, source in enumerate(sources, start=1):
            anchor = f"faq-source-{item_index}-{source_index}"
            citations.append(f'<a href="#{anchor}" aria-label="Source {item_index}.{source_index}">[{source_index}]</a>')
            title = html.escape(str(source.get("title", source.get("document", "Source"))))
            location = html.escape(str(source.get("location", "Passage")))
            excerpt = html.escape(str(source.get("excerpt", ""))).replace("\n", "<br>")
            source_sections.append(
                f'<article class="source" id="{anchor}"><h3>{item_index}.{source_index} · {title}</h3>'
                f'<p class="location">{location}</p><p>{excerpt}</p></article>'
            )
        citation_markup = " " + " ".join(citations) if citations else ""
        rendered_items.append(
            f'<article class="faq-item"><h2>{item_index}. {question}</h2>'
            f'<p class="answer">{answer}{citation_markup}</p></article>'
        )
    title = html.escape(collection)
    sources_markup = "".join(source_sections)
    sources_heading = "<h2>Supporting passages</h2>" if source_sections else ""
    return (
        "<!doctype html>\n<html lang=\"en\"><head><meta charset=\"utf-8\">"
        "<meta name=\"viewport\" content=\"width=device-width,initial-scale=1\">"
        f"<title>FAQ: {title}</title><style>"
        "body{font:16px/1.65 system-ui,sans-serif;max-width:800px;margin:48px auto;padding:0 24px;color:#1c2b2b;background:#fafcfb}"
        "h1{font-size:2rem;margin-bottom:2rem}.faq-item,.source{padding:18px 22px;margin:16px 0;background:#fff;border:1px solid #dce7e2;border-radius:12px}"
        "h2{font-size:1.15rem;margin:0 0 .7rem}.answer{margin:0}.answer a{font-weight:700;color:#087c70;text-decoration:none;margin-left:.35rem}"
        ".source h3{font-size:1rem;margin:0}.location{color:#506662;font-size:.9rem;margin:.2rem 0 .7rem}"
        "#sources{border-top:1px solid #cbd8d2;margin-top:3rem;padding-top:1rem}"
        "</style></head><body>"
        f"<main><h1>FAQ: {title}</h1>{''.join(rendered_items)}"
        f"<section id=\"sources\">{sources_heading}{sources_markup}</section></main></body></html>\n"
    )
