"""将知识库回答和原文出处生成为 Markdown 阅读稿。"""

from __future__ import annotations

import html
import re
from collections.abc import Mapping
from typing import Any
from urllib.parse import urljoin


def _markdown_label(value: str) -> str:
    escaped_html = html.escape(value, quote=False)
    return re.sub(r"([\\`*_{}\[\]])", r"\\\1", escaped_html)


def _cited_sources(answer: str, sources: list[dict[str, Any]]) -> list[tuple[int, dict[str, Any]]]:
    citation_numbers = {
        int(match.group(1))
        for match in re.finditer(r"\[(\d+)\]", answer)
        if 1 <= int(match.group(1)) <= len(sources)
    }
    if not citation_numbers:
        citation_numbers = set(range(1, len(sources) + 1))
    return [(index, sources[index - 1]) for index in sorted(citation_numbers)]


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
    cited = _cited_sources("" if is_extractive else answer, sources)

    linked_answer = answer
    for index, source in (() if is_extractive else cited):
        url = str(source.get("url") or "").strip()
        if url:
            url = urljoin(base_url, url)
            linked_answer = re.sub(
                rf"\[{index}\](?!\()",
                lambda _match: f"[{index}](<{url}>)",
                linked_answer,
            )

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
    for index, source in cited:
        title = str(source.get("title") or source.get("document") or f"出处 {index}")
        location = str(source.get("location") or "").strip()
        url = str(source.get("url") or "").strip()
        label = _markdown_label(title)
        source_label = f"[{index}] **{label}**"
        if url:
            url = urljoin(base_url, url)
            source_label = f"[{index}] [{label}](<{url}>)"
        if location:
            source_label += f" — {location}"
        lines.extend((source_label, ""))

        excerpt = str(source.get("content") or source.get("excerpt") or "").strip()
        if excerpt:
            lines.extend(f"> {line}" if line else ">" for line in excerpt.splitlines())
            lines.append("")

    return "\n".join(lines).rstrip() + "\n"
