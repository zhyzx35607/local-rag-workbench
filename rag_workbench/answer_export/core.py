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


def _markdown_text(value: str) -> str:
    escaped_html = html.escape(value, quote=False)
    return re.sub(
        r"([!\"#$%'()*+,\-./<=>?@\[\]\\^_`{|}~])",
        r"\\\1",
        escaped_html,
    )


def _numbered_sources(sources: list[dict[str, Any]]) -> list[tuple[int, dict[str, Any]]]:
    numbered_sources: list[tuple[int, dict[str, Any]]] = []
    for position, source in enumerate(sources, start=1):
        citation_number = source.get("citation_number")
        if isinstance(citation_number, bool) or not isinstance(citation_number, int) or citation_number < 1:
            citation_number = position
        numbered_sources.append((citation_number, source))
    return numbered_sources


def _cited_sources(answer: str, sources: list[dict[str, Any]]) -> list[tuple[int, dict[str, Any]]]:
    answer_numbers = {
        int(match.group(1)) for match in re.finditer(r"\[(\d+)\]", answer)
    }
    if not answer_numbers:
        return []
    return sorted(
        (
            (citation_number, source)
            for citation_number, source in _numbered_sources(sources)
            if citation_number in answer_numbers
        ),
        key=lambda citation: citation[0],
    )


def _source_scope_titles(session: Mapping[str, Any]) -> list[str]:
    source_scope = session.get("source_scope")
    if not isinstance(source_scope, Mapping):
        return []
    documents = source_scope.get("documents")
    if not isinstance(documents, list):
        return []
    return [
        title.strip()
        for document in documents
        if isinstance(document, Mapping)
        for title in [document.get("title")]
        if isinstance(title, str) and title.strip()
    ]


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
    if is_extractive:
        cited = _numbered_sources(sources)
    else:
        cited = _cited_sources(answer, sources)
    if len({citation_number for citation_number, _source in cited}) != len(cited):
        raise ValueError("回答出处的引用编号重复，无法生成无歧义的阅读稿。")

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
    ]

    source_scope = session.get("source_scope")
    if isinstance(source_scope, Mapping):
        scope_mode = source_scope.get("mode")
        scope_titles = _source_scope_titles(session)
        document_count = source_scope.get("document_count")
        if not isinstance(document_count, int) or isinstance(document_count, bool):
            document_count = len(scope_titles)
        scope_summary = (
            "整个知识库"
            if scope_mode == "all"
            else "仅所选资料"
        )
        lines.extend(
            (
                "## 本次资料范围",
                "",
                f"{scope_summary} · {document_count} 份资料",
                "",
            )
        )
        lines.extend(f"- {_markdown_label(title)}" for title in scope_titles)
        matched_document_ids = source_scope.get("matched_document_ids")
        result_count = source_scope.get("result_count")
        if isinstance(matched_document_ids, list):
            if matched_document_ids:
                match_summary = f"命中 {len(set(matched_document_ids))} 份资料"
                if isinstance(result_count, int) and not isinstance(result_count, bool):
                    match_summary += f" · {result_count} 个片段"
            else:
                match_summary = "本次范围内未找到相关内容。"
            if scope_titles:
                lines.append("")
            lines.append(match_summary)
        lines.append("")

    lines.extend(("## 原文摘录与出处", ""))

    if not cited:
        lines.extend(("本条回答未附原文出处。", ""))
    for index, source in cited:
        title = str(source.get("title") or source.get("document") or f"出处 {index}")
        location = " ".join(str(source.get("location") or "").split())
        url = str(source.get("url") or "").strip()
        label = _markdown_label(title)
        source_label = f"[{index}] **{label}**"
        if url:
            url = urljoin(base_url, url)
            source_label = f"[{index}] [{label}](<{url}>)"
        if location:
            source_label += f" — {_markdown_text(location)}"
        lines.extend((source_label, ""))

        excerpt = str(source.get("content") or source.get("excerpt") or "").strip()
        if excerpt:
            lines.extend(
                f"> {_markdown_text(line)}" if line else ">"
                for line in excerpt.splitlines()
            )
            lines.append("")

    return "\n".join(lines).rstrip() + "\n"
