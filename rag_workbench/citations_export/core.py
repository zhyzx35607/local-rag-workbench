"""Render answer citations as a reusable Markdown source list."""

from __future__ import annotations

import html
import posixpath
import re
from collections.abc import Mapping
from typing import Any
from urllib.parse import urljoin


def _markdown_label(value: str) -> str:
    escaped_html = html.escape(value, quote=False)
    return re.sub(r"([\\`*_{}\[\]])", r"\\\1", escaped_html)


def _citation_number(source: Mapping[str, Any], index: int) -> int:
    number = source.get("citation_number")
    if isinstance(number, int) and not isinstance(number, bool) and number > 0:
        return number
    return index


def _cited_sources(
    answer_data: Mapping[str, Any], sources: list[Mapping[str, Any]]
) -> list[tuple[int, Mapping[str, Any]]]:
    numbered_sources = [
        (_citation_number(source, index), source)
        for index, source in enumerate(sources, start=1)
    ]
    if answer_data.get("mode") == "extractive":
        return numbered_sources

    answer = str(answer_data.get("answer") or "")
    cited_numbers = {
        int(match.group(1))
        for match in re.finditer(r"\[(\d+)\]", answer)
        if int(match.group(1)) > 0
    }
    if not cited_numbers:
        return numbered_sources
    selected_sources = [
        (number, source)
        for number, source in numbered_sources
        if number in cited_numbers
    ]
    return sorted(selected_sources, key=lambda citation: citation[0])


def _source_title(source: Mapping[str, Any], number: int) -> str:
    title = source.get("title") or source.get("document") or source.get("file")
    if not title:
        title = source.get("filename")
    if not title:
        return f"出处 {number}"
    value = str(title).strip()
    if source.get("title") or source.get("document") or source.get("filename"):
        return value
    return posixpath.basename(value.replace("\\", "/")) or value


def render_citation_list_markdown(
    answer_data: Mapping[str, Any], base_url: str | None = None
) -> str:
    """Render cited sources with original excerpts and optional source links."""
    raw_sources = answer_data.get("sources", [])
    if not isinstance(raw_sources, list):
        raise ValueError("回答的原文出处必须是列表。")
    sources = [source for source in raw_sources if isinstance(source, Mapping)]
    cited_sources = _cited_sources(answer_data, sources)

    lines = ["## 引用来源", ""]
    if not cited_sources:
        lines.extend(("本条回答未附原文出处。", ""))
        return "\n".join(lines).rstrip() + "\n"

    for number, source in cited_sources:
        title = _markdown_label(_source_title(source, number))
        url = str(source.get("url") or "").strip()
        if url and base_url:
            title = f"[{title}](<{urljoin(base_url, url)}>)"
        else:
            title = f"**{title}**"

        label = f"- [{number}] {title}"
        location = str(source.get("location") or "").strip()
        if location:
            label += f" — {location}"
        page = source.get("page")
        if page:
            label += f" · 第 {page} 页"
        lines.extend((label, ""))

        excerpt = str(source.get("content") or source.get("excerpt") or "").strip()
        if excerpt:
            lines.extend(f"  > {line}" if line else "  >" for line in excerpt.splitlines())
            lines.append("")

    return "\n".join(lines).rstrip() + "\n"
