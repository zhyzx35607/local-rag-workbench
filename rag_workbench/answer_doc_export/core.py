"""将知识库问答及可追溯的出处排版为 Word 文档。"""

from __future__ import annotations

import posixpath
import re
from collections.abc import Mapping
from typing import Any
from urllib.parse import urljoin, urlsplit

from docx import Document
from docx.enum.style import WD_STYLE_TYPE
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor

_INLINE_MARKDOWN = re.compile(
    r"(\[[^\]]+\]\(<[^>]+>\)|\[[^\]]+\]\([^)]+\)|\[\d+\]|\*\*.+?\*\*|(?<!\*)\*[^*]+\*|`[^`]+`)",
)
_CITATION = re.compile(r"^\[(\d+)\]$")
_LINK = re.compile(r"^\[([^\]]+)\]\((?:<([^>]+)>|([^)]+))\)$")


def _citation_number(source: Mapping[str, Any], index: int) -> int:
    number = source.get("citation_number")
    if isinstance(number, int) and not isinstance(number, bool) and number > 0:
        return number
    return index


def _cited_sources(
    answer: str, sources: list[Mapping[str, Any]], *, include_all: bool
) -> list[tuple[int, Mapping[str, Any]]]:
    numbered_sources = [
        (_citation_number(source, index), source)
        for index, source in enumerate(sources, start=1)
    ]
    if include_all:
        return numbered_sources

    citation_numbers = {
        int(match.group(1)) for match in re.finditer(r"\[(\d+)\]", answer)
    }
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


def _set_font(run: Any, *, east_asia: str = "宋体") -> None:
    run.font.name = "Arial"
    run._element.get_or_add_rPr().rFonts.set(qn("w:eastAsia"), east_asia)


def _set_style_font(style: Any, *, size: float, bold: bool = False) -> None:
    style.font.name = "Arial"
    style.font.size = Pt(size)
    style.font.bold = bold
    style._element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")


def _add_hyperlink(paragraph: Any, label: str, url: str) -> None:
    """添加在 Word 中可点击的外部链接。"""
    relationship_id = paragraph.part.relate_to(
        url,
        "http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink",
        is_external=True,
    )
    hyperlink = OxmlElement("w:hyperlink")
    hyperlink.set(qn("r:id"), relationship_id)
    run = OxmlElement("w:r")
    properties = OxmlElement("w:rPr")
    color = OxmlElement("w:color")
    color.set(qn("w:val"), "0563C1")
    properties.append(color)
    underline = OxmlElement("w:u")
    underline.set(qn("w:val"), "single")
    properties.append(underline)
    run.append(properties)
    text = OxmlElement("w:t")
    text.text = label
    run.append(text)
    hyperlink.append(run)
    paragraph._p.append(hyperlink)


def _is_http_url(url: str) -> bool:
    if any(char.isspace() or ord(char) < 0x20 for char in url) or "\\" in url:
        return False
    try:
        parsed = urlsplit(url)
        port = parsed.port
    except ValueError:
        return False
    return (
        parsed.scheme.lower() in {"http", "https"}
        and bool(parsed.hostname)
        and "@" not in parsed.netloc
        and parsed.username is None
        and parsed.password is None
        and (port is None or 1 <= port <= 65535)
    )


def _write_inline(
    paragraph: Any,
    text: str,
    citation_urls: Mapping[int, str],
    *,
    link_citations: bool,
) -> None:
    for piece in _INLINE_MARKDOWN.split(text):
        if not piece:
            continue
        link = _LINK.fullmatch(piece)
        if link:
            label, url = link.group(1), link.group(2) or link.group(3)
            if _is_http_url(url):
                _add_hyperlink(paragraph, label, url)
            else:
                _set_font(paragraph.add_run(piece))
            continue
        citation = _CITATION.fullmatch(piece)
        if citation:
            number = int(citation.group(1))
            url = citation_urls.get(number) if link_citations else None
            if url:
                _add_hyperlink(paragraph, piece, url)
            else:
                _set_font(paragraph.add_run(piece))
            continue

        run = paragraph.add_run()
        if piece.startswith("**") and piece.endswith("**"):
            run.text, run.bold = piece[2:-2], True
        elif piece.startswith("*") and piece.endswith("*"):
            run.text, run.italic = piece[1:-1], True
        elif piece.startswith("`") and piece.endswith("`"):
            run.text, run.font.name = piece[1:-1], "Consolas"
        else:
            run.text = piece
        _set_font(run, east_asia="等线" if piece.startswith("`") else "宋体")


def _answer_blocks(
    document: Any,
    answer: str,
    citation_urls: Mapping[int, str],
    *,
    link_citations: bool,
) -> None:
    for line in answer.splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        heading = re.match(r"^(#{1,6})\s+(.+)$", stripped)
        if heading:
            level = min(len(heading.group(1)) + 1, 4)
            paragraph = document.add_paragraph(style=f"Heading {level}")
            _write_inline(paragraph, heading.group(2), citation_urls, link_citations=link_citations)
            continue

        item = re.match(r"^(\s*)([-+*]|\d+[.)])\s+(.+)$", line)
        if item:
            indent = min(len(item.group(1).expandtabs(2)) // 2, 3)
            ordered = item.group(2)[0].isdigit()
            style = "List Number" if ordered else "List Bullet"
            if indent:
                try:
                    style += f" {indent + 1}"
                    document.styles[style]
                except KeyError:
                    style = "List Number" if ordered else "List Bullet"
            paragraph = document.add_paragraph(style=style)
            paragraph.paragraph_format.space_after = Pt(2)
            if indent:
                paragraph.paragraph_format.left_indent = Inches(0.25 * indent)
            _write_inline(paragraph, item.group(3), citation_urls, link_citations=link_citations)
            continue

        if stripped.startswith(">"):
            paragraph = document.add_paragraph(style="Quote")
            _write_inline(
                paragraph,
                stripped.lstrip("> "),
                citation_urls,
                link_citations=link_citations,
            )
            continue

        paragraph = document.add_paragraph()
        _write_inline(paragraph, stripped, citation_urls, link_citations=link_citations)


def render_answer_docx(session: Mapping[str, Any], base_url: str = "") -> bytes:
    """返回可编辑 DOCX 字节，包含问题、回答、引用和可点击出处。"""
    question = str(session.get("question") or "").strip()
    answer = str(session.get("answer") or "").strip()
    if not answer:
        raise ValueError("该回答为空，无法生成 Word 文档。")

    raw_sources = session.get("sources", [])
    if not isinstance(raw_sources, list):
        raise ValueError("回答的原文出处必须是列表。")
    sources = [source for source in raw_sources if isinstance(source, Mapping)]
    # 提取式答案可能引用原文里的方括号编号，不能把它误认作问答引用。
    is_extractive = session.get("mode") == "extractive"
    cited_sources = _cited_sources(answer, sources, include_all=is_extractive)
    citation_urls = {
        number: urljoin(base_url, str(source.get("url") or "").strip())
        for number, source in cited_sources
        if str(source.get("url") or "").strip()
    }

    document = Document()
    section = document.sections[0]
    section.top_margin = Inches(0.7)
    section.bottom_margin = Inches(0.7)
    section.left_margin = Inches(0.8)
    section.right_margin = Inches(0.8)
    _set_style_font(document.styles["Normal"], size=10.5)
    _set_style_font(document.styles["Title"], size=22, bold=True)
    for level, size in ((1, 16), (2, 13), (3, 11)):
        _set_style_font(document.styles[f"Heading {level}"], size=size, bold=True)
    for name in ("List Bullet", "List Number", "Quote"):
        if name in document.styles:
            _set_style_font(document.styles[name], size=10.5)
    if "Source Excerpt" not in document.styles:
        excerpt_style = document.styles.add_style("Source Excerpt", WD_STYLE_TYPE.PARAGRAPH)
        excerpt_style.base_style = document.styles["Normal"]
        excerpt_style.paragraph_format.left_indent = Inches(0.25)
        excerpt_style.paragraph_format.space_after = Pt(5)
        _set_style_font(excerpt_style, size=9.5)

    title = document.add_paragraph(style="Title")
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    title.add_run("知识库回答")
    collection = str(session.get("collection") or "default").strip() or "default"
    metadata = document.add_paragraph()
    metadata.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = metadata.add_run(f"知识库空间：{collection}")
    _set_font(run)
    run.font.size = Pt(9)
    run.font.color.rgb = RGBColor(100, 100, 100)

    document.add_heading("问题", level=1)
    question_paragraph = document.add_paragraph()
    _write_inline(question_paragraph, question or "（未记录问题）", {}, link_citations=False)
    document.add_heading("回答", level=1)
    _answer_blocks(
        document,
        answer,
        citation_urls,
        link_citations=not is_extractive,
    )
    document.add_heading("引用来源", level=1)
    if not cited_sources:
        paragraph = document.add_paragraph("本条回答未附原文出处。")
        for run in paragraph.runs:
            _set_font(run)
    for number, source in cited_sources:
        title_text = _source_title(source, number)
        location = str(source.get("location") or "").strip()
        url = citation_urls.get(number, "")
        paragraph = document.add_paragraph(style="Heading 2")
        _set_font(paragraph.add_run(f"[{number}] "))
        if url:
            _add_hyperlink(paragraph, title_text, url)
        else:
            _set_font(paragraph.add_run(title_text))
        if location:
            location_run = paragraph.add_run(f" · {location}")
            _set_font(location_run)
            location_run.bold = False
            location_run.font.size = Pt(9.5)
        excerpt = str(source.get("content") or source.get("excerpt") or "").strip()
        if excerpt:
            excerpt_paragraph = document.add_paragraph(style="Source Excerpt")
            for excerpt_line in excerpt.splitlines():
                if excerpt_paragraph.text:
                    excerpt_paragraph.add_run().add_break()
                run = excerpt_paragraph.add_run(excerpt_line)
                _set_font(run)

    from io import BytesIO

    output = BytesIO()
    document.save(output)
    return output.getvalue()
