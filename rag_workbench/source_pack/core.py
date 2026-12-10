"""将回答及选中的检索原文整理为可分享的 Markdown 资料包。"""

from __future__ import annotations

import html
import re
from collections.abc import Mapping, Sequence
from typing import Any
from urllib.parse import urljoin


def _markdown_label(value: str) -> str:
    escaped_html = html.escape(value, quote=False)
    return re.sub(r"([\\`*_{}\[\]])", r"\\\1", escaped_html)


def render_source_pack_markdown(
    session: Mapping[str, Any],
    source_numbers: Sequence[int],
    base_url: str = "",
) -> str:
    """生成保留回答原编号、来源位置和完整检索片段的资料包。"""
    question = str(session.get("question") or "").strip()
    answer = str(session.get("answer") or "").strip()
    if not answer:
        raise ValueError("该回答为空，无法生成资料包。")

    raw_sources = session.get("sources", [])
    if not isinstance(raw_sources, list):
        raise ValueError("回答的原文出处必须是列表。")
    sources = [source for source in raw_sources if isinstance(source, Mapping)]
    if any(isinstance(number, bool) or not isinstance(number, int) for number in source_numbers):
        raise ValueError("请至少选择一条有效引用。")
    selected_numbers = set(source_numbers)
    if not selected_numbers or any(number < 1 or number > len(sources) for number in selected_numbers):
        raise ValueError("请至少选择一条有效引用。")

    collection = str(session.get("collection") or "default").strip() or "default"
    lines = [
        "# 回答引用资料包",
        "",
        f"**知识库空间：** {_markdown_label(collection)}",
        "",
        "## 问题",
        "",
        question or "（未记录问题）",
        "",
        "## 回答",
        "",
        answer,
        "",
        "## 已选引用",
        "",
    ]

    for number, source in enumerate(sources, start=1):
        if number not in selected_numbers:
            continue
        title = str(source.get("title") or source.get("document") or f"出处 {number}")
        label = _markdown_label(title)
        url = str(source.get("url") or "").strip()
        source_label = f"[{number}] **{label}**"
        if url:
            source_label = f"[{number}] [{label}](<{urljoin(base_url, url)}>)"
        lines.extend((source_label, ""))

        location = str(source.get("location") or "").strip()
        if location:
            lines.extend((f"**原文定位：** {_markdown_label(location)}", ""))
        page = source.get("page")
        if page is not None:
            lines.extend((f"**页码：** {page}", ""))
        region = source.get("region")
        if region:
            lines.extend((f"**页面区域：** {_markdown_label(str(region))}", ""))

        excerpt = str(source.get("excerpt") or "").strip()
        if excerpt:
            lines.extend(f"> {line}" if line else ">" for line in excerpt.splitlines())
            lines.append("")

    return "\n".join(lines).rstrip() + "\n"
