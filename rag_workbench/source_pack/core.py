"""Render selected answer citations as a shareable Markdown source pack."""

from __future__ import annotations

import html
import re
from collections.abc import Mapping
from typing import Any
from urllib.parse import urljoin


def _label(value: str) -> str:
    return re.sub(r"([\\`*_{}\[\]])", r"\\\1", html.escape(value, quote=False))


def render_source_pack_markdown(
    session: Mapping[str, Any], base_url: str = ""
) -> str:
    """Render the answer and only the selected, already verified source passages."""
    answer = str(session.get("answer") or "").strip()
    if not answer:
        raise ValueError("该回答为空，无法生成引用资料包。")
    raw_sources = session.get("sources", [])
    if not isinstance(raw_sources, list):
        raise ValueError("回答的原文出处必须是列表。")

    sources: list[tuple[int, Mapping[str, Any]]] = []
    for index, source in enumerate(raw_sources, start=1):
        if not isinstance(source, Mapping):
            continue
        number = source.get("citation_number", index)
        if isinstance(number, bool) or not isinstance(number, int) or number < 1:
            raise ValueError("引用编号无效，请重新提问后导出。")
        sources.append((number, source))

    link_by_number = {
        number: urljoin(base_url, str(source.get("url") or "").strip())
        for number, source in sources
        if str(source.get("url") or "").strip()
    }
    linked_answer = answer
    if session.get("mode") != "extractive":
        linked_answer = re.sub(
            r"\[(\d+)\](?!\()",
            lambda match: (
                f"[{match.group(1)}](<{link_by_number[int(match.group(1))]}>)"
                if int(match.group(1)) in link_by_number
                else match.group(0)
            ),
            answer,
        )

    collection = str(session.get("collection") or "default").strip() or "default"
    question = str(session.get("question") or "").strip() or "（未记录问题）"
    lines = [
        "# 回答引用资料包",
        "",
        f"**知识库空间：** {_label(collection)}",
        "",
        "## 问题",
        "",
        question,
        "",
        "## 回答",
        "",
        linked_answer,
        "",
        "## 所选引用",
        "",
    ]
    if not sources:
        lines.extend(("未选择原文出处。", ""))
    for number, source in sources:
        title = str(source.get("title") or source.get("document") or f"出处 {number}")
        location = str(source.get("location") or "").strip()
        url = str(source.get("url") or "").strip()
        linked_title = f"[{_label(title)}](<{urljoin(base_url, url)}>)" if url else f"**{_label(title)}**"
        heading = f"[{number}] {linked_title}"
        if location:
            heading += f" — {location}"
        lines.extend((heading, ""))
        excerpt = str(source.get("content") or source.get("excerpt") or "").strip()
        if excerpt:
            lines.extend(f"> {line}" if line else ">" for line in excerpt.splitlines())
            lines.append("")

    return "\n".join(lines).rstrip() + "\n"
