"""Markdown rendering for saved RAG answers."""

from __future__ import annotations

import re
from collections.abc import Mapping
from typing import Any


def _markdown_label(value: str) -> str:
    return re.sub(r"([\\`*_{}\[\]])", r"\\\1", value)


def _cited_sources(answer: str, sources: list[dict[str, Any]]) -> list[tuple[int, dict[str, Any]]]:
    citation_numbers = {
        int(match.group(1))
        for match in re.finditer(r"\[(\d+)\]", answer)
        if 1 <= int(match.group(1)) <= len(sources)
    }
    if not citation_numbers:
        citation_numbers = set(range(1, len(sources) + 1))
    return [(index, sources[index - 1]) for index in sorted(citation_numbers)]


def render_answer_markdown(session: Mapping[str, Any]) -> str:
    """Render one saved answer record with source links and cited excerpts."""
    question = str(session.get("question") or "").strip()
    answer = str(session.get("answer") or "").strip()
    if not answer:
        raise ValueError("The saved session does not contain an answer")

    raw_sources = session.get("sources", [])
    if not isinstance(raw_sources, list):
        raise ValueError("The saved session sources must be a list")
    sources = [source for source in raw_sources if isinstance(source, Mapping)]
    cited = _cited_sources(answer, sources)

    linked_answer = answer
    for index, source in cited:
        url = str(source.get("url") or "").strip()
        if url:
            linked_answer = re.sub(
                rf"\[{index}\](?!\()",
                lambda _match: f"[{index}](<{url}>)",
                linked_answer,
            )

    lines = ["# Answer note", ""]
    if question:
        lines.extend((f"**Question:** {question}", ""))
    collection = str(session.get("collection") or "").strip()
    if collection and collection != "default":
        lines.extend((f"**Collection:** {collection}", ""))
    lines.extend(("## Answer", "", linked_answer, "", "## Sources", ""))

    if not cited:
        lines.extend(("No source passages were attached to this answer.", ""))
    for index, source in cited:
        title = str(source.get("title") or source.get("document") or f"Source {index}")
        location = str(source.get("location") or "").strip()
        url = str(source.get("url") or "").strip()
        label = _markdown_label(title)
        source_label = f"[{index}] **{label}**"
        if url:
            source_label = f"[{index}] [{label}](<{url}>)"
        if location:
            source_label += f" — {location}"
        lines.extend((source_label, ""))

        excerpt = str(source.get("excerpt") or source.get("content") or "").strip()
        if excerpt:
            lines.extend(f"> {line}" if line else ">" for line in excerpt.splitlines())
            lines.append("")

    return "\n".join(lines).rstrip() + "\n"
