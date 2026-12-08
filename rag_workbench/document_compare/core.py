"""Text comparison for two already indexed document versions."""

from __future__ import annotations

import difflib
import re
from collections import OrderedDict
from urllib.parse import quote

from local_rag.ingest import OVERLAP_CHARS
from local_rag.storage import Collection, Passage


_HEADING_LOCATION = re.compile(r"^Heading:\s*(.*?)\s*·\s*line\s+\d+\s*$")
_CHAPTER_LINE = re.compile(r"^\s*((?:第\s*[0-9一二三四五六七八九十百零〇两]+\s*[章节篇部卷条])[^\n]{0,100})\s*$")


def _chapter_from_content(content: str) -> str | None:
    for line in content.splitlines():
        line = line.strip().lstrip("#").strip()
        if not line:
            continue
        match = _CHAPTER_LINE.match(line)
        if match:
            return match.group(1).strip()
        # Numbered section headings are common in extracted text and PDFs.
        if re.match(r"^\d+(?:\.\d+){0,3}[、.)）]\s*\S", line) and len(line) <= 100:
            return line
        return None
    return None


def _normalized_title(title: str) -> str:
    title = re.sub(r"^#+\s*", "", title.strip()).casefold()
    return re.sub(r"\s+", " ", title)


def _source_url(passage: Passage | None) -> str | None:
    if passage is None:
        return None
    suffix = f"?collection={quote(passage.collection, safe='')}" if passage.collection != "default" else ""
    return f"/source/{passage.id}{suffix}"


def _canonical_text(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def _join_passages(passages: list[Passage]) -> str:
    """Reassemble indexed chunks and remove the overlap used by the importer."""
    text = ""
    for passage in passages:
        piece = passage.content.strip()
        if not piece:
            continue
        overlap = (
            OVERLAP_CHARS
            if len(text) >= OVERLAP_CHARS
            and len(piece) >= OVERLAP_CHARS
            and text.endswith(piece[:OVERLAP_CHARS])
            else 0
        )
        if overlap:
            text += piece[overlap:]
        elif text:
            text += "\n\n" + piece
        else:
            text = piece
    return text


def _comparison_units(text: str) -> list[str]:
    normalized = _canonical_text(text)
    return [unit.strip() for unit in re.findall(r".+?(?:[。！？!?；;]+|$)", normalized) if unit.strip()]


def _group_sections(passages: list[Passage]) -> OrderedDict[str, dict[str, object]]:
    sections: OrderedDict[str, dict[str, object]] = OrderedDict()
    title_counts: dict[str, int] = {}
    previous_base: str | None = None
    previous_key: str | None = None
    inferred_title = "正文"
    for passage in passages:
        heading_match = _HEADING_LOCATION.match(passage.location)
        if heading_match:
            title = heading_match.group(1).strip() or "正文"
        else:
            detected = _chapter_from_content(passage.content)
            if detected:
                inferred_title = detected
            title = inferred_title
        base = _normalized_title(title)
        # Keep chunks under one heading together, while preserving repeated headings.
        if base == previous_base and previous_key is not None:
            key = previous_key
        else:
            occurrence = title_counts.get(base, 0) + 1
            title_counts[base] = occurrence
            key = f"{base}\0{occurrence}"
            previous_base = base
            previous_key = key
        if key not in sections:
            sections[key] = {"title": title, "passages": []}
        sections[key]["passages"].append(passage)
    return sections


def _section_data(section: dict[str, object] | None) -> dict[str, object] | None:
    if section is None:
        return None
    passages = section["passages"]
    first = passages[0] if passages else None
    return {
        "text": _join_passages(passages),
        "location": first.location if first else "正文",
        "url": _source_url(first),
    }


def _url_for_fragment(section: dict[str, object] | None, fragment: str) -> str | None:
    if section is None:
        return None
    passages = section["passages"]
    fragment = _canonical_text(fragment)
    if fragment:
        for passage in passages:
            passage_text = _canonical_text(passage.content)
            if fragment in passage_text or fragment[:80] in passage_text:
                return _source_url(passage)
    return _source_url(passages[0]) if passages else None


def _changes(
    before: str,
    after: str,
    old_section: dict[str, object] | None,
    new_section: dict[str, object] | None,
) -> list[dict[str, object]]:
    old_units = _comparison_units(before)
    new_units = _comparison_units(after)
    matcher = difflib.SequenceMatcher(a=old_units, b=new_units, autojunk=False)
    changes: list[dict[str, object]] = []
    for tag, old_start, old_end, new_start, new_end in matcher.get_opcodes():
        if tag == "equal":
            continue
        removed = "\n".join(old_units[old_start:old_end]).strip()
        added = "\n".join(new_units[new_start:new_end]).strip()
        if tag == "replace":
            kind = "修改"
        elif tag == "delete":
            kind = "删除"
        else:
            kind = "新增"
        changes.append({
            "kind": kind,
            "before": removed,
            "after": added,
            "before_url": _url_for_fragment(old_section, removed),
            "after_url": _url_for_fragment(new_section, added),
        })
    return changes


def _markdown_link(label: str, url: str | None) -> str:
    escaped = label.replace("[", "\\[").replace("]", "\\]")
    return f"[{escaped}]({url})" if url else escaped


def _export_markdown(
    title_a: str,
    title_b: str,
    sections: list[dict[str, object]],
    has_changes: bool,
) -> str:
    lines = [
        "# 文档版本差异清单",
        "",
        f"- 旧版：{title_a}",
        f"- 新版：{title_b}",
        "- 比较依据：已提取的文本；本清单只记录文本差异，不对版式变化作业务判断。",
        "",
    ]
    changed_sections = [section for section in sections if section["status"] != "unchanged"]
    if not has_changes:
        lines.extend(["未发现文本变化。", ""])
    for section in changed_sections:
        lines.extend([f"## {section['title']} · {section['status_label']}", ""])
        changes = section["changes"]
        for change in changes:
            kind = change["kind"]
            lines.extend([f"### {kind}", ""])
            if change["before"]:
                old_url = change["before_url"] or section["a"]["url"]
                old_location = _markdown_link(str(section["a"]["location"]), old_url)
                old_excerpt = str(change["before"]).replace("\n", "\n> ")
                lines.extend([f"旧版（{old_location}）：", "", f"> {old_excerpt}", ""])
            if change["after"]:
                new_url = change["after_url"] or section["b"]["url"]
                new_location = _markdown_link(str(section["b"]["location"]), new_url)
                new_excerpt = str(change["after"]).replace("\n", "\n> ")
                lines.extend([f"新版（{new_location}）：", "", f"> {new_excerpt}", ""])
    return "\n".join(lines).rstrip() + "\n"


def compare_document_versions(
    collection: Collection,
    document_a_id: int,
    document_b_id: int,
) -> dict[str, object]:
    """Compare indexed text from two documents without rereading either file."""
    document_a = collection.document(document_a_id)
    document_b = collection.document(document_b_id)
    if document_a is None:
        raise ValueError(f"Document {document_a_id} was not found")
    if document_b is None:
        raise ValueError(f"Document {document_b_id} was not found")
    passages_a = collection.document_passages(document_a_id)
    passages_b = collection.document_passages(document_b_id)
    if not passages_a and not passages_b:
        raise ValueError("所选文档没有可比较的已提取文本")

    old_sections = _group_sections(passages_a)
    new_sections = _group_sections(passages_b)
    keys = list(new_sections)
    keys.extend(key for key in old_sections if key not in new_sections)
    sections: list[dict[str, object]] = []
    for index, key in enumerate(keys):
        old_section = old_sections.get(key)
        new_section = new_sections.get(key)
        old_data = _section_data(old_section)
        new_data = _section_data(new_section)
        before = str(old_data["text"]) if old_data else ""
        after = str(new_data["text"]) if new_data else ""
        changes = _changes(before, after, old_section, new_section)
        if not changes:
            status = "unchanged"
            status_label = "无变化"
        elif old_section is None:
            status = "added"
            status_label = "新增章节"
        elif new_section is None:
            status = "removed"
            status_label = "删除章节"
        else:
            status = "changed"
            status_label = "有修改"
        sections.append({
            "id": f"section-{index + 1}",
            "title": (new_section or old_section)["title"],
            "status": status,
            "status_label": status_label,
            "a": old_data,
            "b": new_data,
            "changes": changes,
        })
    has_changes = any(section["status"] != "unchanged" for section in sections)
    markdown = _export_markdown(str(document_a["title"]), str(document_b["title"]), sections, has_changes)
    return {
        "documents": {
            "a": {"id": document_a["id"], "title": document_a["title"]},
            "b": {"id": document_b["id"], "title": document_b["title"]},
        },
        "sections": sections,
        "has_changes": has_changes,
        "markdown": markdown,
    }
