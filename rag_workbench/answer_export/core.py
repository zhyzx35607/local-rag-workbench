"""将知识库回答和原文出处生成为 Markdown 阅读稿。"""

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
    answer: str, sources: list[Mapping[str, Any]], *, include_all: bool = False
) -> list[tuple[int, Mapping[str, Any]]]:
    numbered_sources = [
        (_citation_number(source, index), source)
        for index, source in enumerate(sources, start=1)
    ]
    if include_all:
        return numbered_sources

    citation_numbers = {
        int(match.group(1))
        for match in re.finditer(r"\[(\d+)\]", answer)
    }
    if not citation_numbers:
        return []
    return sorted(
        (
            (number, source)
            for number, source in numbered_sources
            if number in citation_numbers
        ),
        key=lambda citation: citation[0],
    )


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


def render_answer_markdown(session: Mapping[str, Any], base_url: str = "") -> str:
    """保留回答引用编号，并在提供应用地址时生成可从下载文件打开的出处链接。"""
    question = str(session.get("question") or "").strip()
    answer = str(session.get("answer") or "").strip()
    if not answer:
        raise ValueError("该回答为空，无法生成阅读稿。")

    raw_sources = session.get("sources", [])
    if not isinstance(raw_sources, list):
        raise ValueError("回答的原文出处必须是列表。")
    sources = [source for source in raw_sources if isinstance(source, Mapping)]
    # 提取式答案中的编号来自原文本身，不能据此删掉其他检索出处。
    is_extractive = session.get("mode") == "extractive"
    cited = _cited_sources(answer, sources, include_all=is_extractive)

    linked_answer = answer
    if not is_extractive:
        citation_urls = {}
        for number, source in cited:
            url = str(source.get("url") or "").strip()
            if url:
                citation_urls.setdefault(number, urljoin(base_url, url))

        def link_citation(match: re.Match[str]) -> str:
            number = int(match.group(1))
            url = citation_urls.get(number)
            if not url:
                return match.group(0)
            return f"[{match.group(1)}](<{url}>)"

        linked_answer = re.sub(r"\[(\d+)\](?!\()", link_citation, answer)

    collection = str(session.get("collection") or "default").strip() or "default"
    lines = [
        "# 知识库回答阅读稿",
        "",
        f"**知识库空间：** {_markdown_label(collection)}",
        "",
        "## 问题",
        "",
        question or "（未记录问题）",
        "",
        "## 回答",
        "",
        linked_answer,
        "",
        "## 原文摘录与出处",
        "",
    ]

    if not cited:
        lines.extend(("本条回答未附原文出处。", ""))
    for number, source in cited:
        title = _source_title(source, number)
        location = str(source.get("location") or "").strip()
        url = str(source.get("url") or "").strip()
        label = _markdown_label(title)
        source_label = f"[{number}] **{label}**"
        if url:
            url = urljoin(base_url, url)
            source_label = f"[{number}] [{label}](<{url}>)"
        if location:
            source_label += f" — {location}"
        lines.extend((source_label, ""))

        excerpt = str(source.get("content") or source.get("excerpt") or "").strip()
        if excerpt:
            lines.extend(f"> {line}" if line else ">" for line in excerpt.splitlines())
            lines.append("")

    return "\n".join(lines).rstrip() + "\n"
