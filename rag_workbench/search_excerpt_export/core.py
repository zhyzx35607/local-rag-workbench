"""Render the currently visible search hits as a portable Markdown evidence file.

The renderer deliberately has no storage dependency.  Callers provide the search
results they already have, together with the resolved document scope and (when
available) text returned by the source-preview endpoint.  This keeps an export
from silently searching a wider scope or trusting a stale source path.
"""

from __future__ import annotations

import html
import json
import math
import re
from collections.abc import Iterable, Mapping
from pathlib import PurePosixPath, PureWindowsPath
from typing import Any
from urllib.parse import urljoin


def _markdown_label(value: Any) -> str:
    """Escape a short value used outside a Markdown code block."""
    escaped = html.escape(str(value), quote=False)
    return re.sub(r"([\\`*_{}\[\]])", r"\\\1", escaped)


def _path_basename(value: Any) -> str:
    """Return a path's final component without exposing its parent directories."""
    text = str(value or "").strip()
    if not text:
        return ""
    normalized = text.replace("\\", "/")
    name = PurePosixPath(normalized).name
    return name or normalized


def _display_name(value: Any) -> str:
    """Make a document title safe when a caller supplied a path as its title."""
    text = str(value or "").strip()
    if not text:
        return ""
    if "/" in text or "\\" in text:
        return _path_basename(text)
    return text


def _mapping_value(value: Any, key: str, default: Any = None) -> Any:
    if isinstance(value, Mapping):
        return value.get(key, default)
    return getattr(value, key, default)


def _nested_mapping(value: Any, key: str) -> Mapping[str, Any]:
    nested = _mapping_value(value, key)
    return nested if isinstance(nested, Mapping) else {}


def _result_value(result: Any, key: str, default: Any = None) -> Any:
    """Read a flattened result or a raw ``source-preview`` payload.

    Search API callers normally flatten ``hit`` and ``source`` before calling
    this function.  Accepting the raw nested shape as well keeps the renderer
    useful to command-line and API callers without duplicating that conversion.
    """
    value = _mapping_value(result, key)
    if value is not None:
        return value
    hit = _nested_mapping(result, "hit")
    value = hit.get(key)
    if value is not None:
        return value
    source = _nested_mapping(result, "source")
    value = source.get(key)
    if value is not None:
        return value
    return default


def _normalise_result(result: Any) -> dict[str, Any]:
    if result is None:
        return {}
    hit = _nested_mapping(result, "hit")
    source = _nested_mapping(result, "source")

    def value(*keys: str, default: Any = None) -> Any:
        for key in keys:
            candidate = _result_value(result, key)
            if candidate is not None:
                return candidate
        return default

    raw_file = value("filename", "file", "path")
    title = value("title", "document", default="")
    if not title:
        title = raw_file
    return {
        "id": value("id", default=None),
        "document_id": value("document_id", default=None),
        "title": _display_name(title),
        "filename": _path_basename(raw_file),
        "location": value("location", default=""),
        "page": value("page", "page_number", default=None),
        "region": value("region", default=None),
        "text": value("text", "content", "original_text", "excerpt", default=""),
        "text_origin": value("text_origin", default=""),
        "source_verified": value("source_verified", default=None),
        "url": value("url", default=""),
        "file_type": value("file_type", default=""),
        "collection": value("collection", default=""),
        "_source": source,
        "_hit": hit,
    }


def _integer(value: Any) -> int | None:
    if isinstance(value, bool) or value is None:
        return None
    try:
        number = int(value)
    except (TypeError, ValueError):
        return None
    return number


def _number(value: Any) -> float | None:
    if isinstance(value, bool) or value is None:
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def _region_key(region: Any) -> tuple[float, ...]:
    if not isinstance(region, Mapping):
        return (math.inf, math.inf, math.inf, math.inf)
    # PDF regions generally use x0/y0/x1/y1.  Supporting top/left also covers
    # OCR/importers that expose a CSS-like bounding box.
    top = _number(region.get("y0"))
    if top is None:
        top = _number(region.get("top"))
    left = _number(region.get("x0"))
    if left is None:
        left = _number(region.get("left"))
    bottom = _number(region.get("y1"))
    right = _number(region.get("x1"))
    return tuple(number if number is not None else math.inf for number in (top, left, bottom, right))


def _sort_key(item: tuple[int, dict[str, Any]], document_order: Mapping[str, int]) -> tuple[Any, ...]:
    index, result = item
    document_id = _integer(result.get("document_id"))
    title = str(result.get("title") or result.get("filename") or "").casefold()
    document_key = str(document_id) if document_id is not None else f"title:{title}"
    scope_index = document_order.get(document_key, math.inf)
    page = _integer(result.get("page"))
    location = str(result.get("location") or "").casefold()
    passage_id = _integer(result.get("id"))
    return (
        scope_index,
        document_id is None,
        document_id if document_id is not None else title,
        page is None,
        page if page is not None else math.inf,
        _region_key(result.get("region")),
        location,
        passage_id if passage_id is not None else math.inf,
        index,
    )


def _scope_documents(scope: Mapping[str, Any]) -> list[dict[str, Any]]:
    raw_documents = scope.get("documents")
    documents: list[dict[str, Any]] = []
    if isinstance(raw_documents, Iterable) and not isinstance(raw_documents, (str, bytes, Mapping)):
        for document in raw_documents:
            if not isinstance(document, Mapping):
                continue
            identifier = document.get("id", document.get("document_id"))
            title = document.get("title") or document.get("document") or document.get("filename")
            if not title:
                title = document.get("file") or document.get("path")
            title = _display_name(title)
            if title or identifier is not None:
                documents.append({"id": identifier, "title": title or f"资料 {identifier}"})
    if documents:
        return documents

    raw_ids = scope.get("document_ids")
    if isinstance(raw_ids, Iterable) and not isinstance(raw_ids, (str, bytes, Mapping)):
        return [{"id": identifier, "title": f"资料 {identifier}"} for identifier in raw_ids]
    return []


def _scope_mode(scope: Mapping[str, Any]) -> str:
    return "selected" if str(scope.get("mode") or "all").casefold() == "selected" else "all"


def _scope_document_order(scope: Mapping[str, Any]) -> dict[str, int]:
    order: dict[str, int] = {}
    for index, document in enumerate(_scope_documents(scope)):
        identifier = _integer(document.get("id"))
        if identifier is not None:
            order[str(identifier)] = index
        title = str(document.get("title") or "").casefold()
        if title:
            order[f"title:{title}"] = index
    return order


def _format_scope(scope: Mapping[str, Any]) -> list[str]:
    mode = _scope_mode(scope)
    documents = _scope_documents(scope)
    count = _integer(scope.get("document_count"))
    if count is None:
        count = len(documents) if documents else None

    mode_label = "全部资料" if mode == "all" else "已选择的资料"
    lines = ["## 实际文档范围", "", f"- 范围：{mode_label}"]
    if count is not None:
        lines.append(f"- 文档数：{count}")
    if documents:
        lines.append("- 文档：" + "、".join(_markdown_label(document["title"]) for document in documents))
    elif mode == "selected":
        lines.append("- 文档：已选择的资料编号未提供名称")
    else:
        lines.append("- 文档：当前知识库中的全部资料")

    matched_ids = scope.get("matched_document_ids")
    if isinstance(matched_ids, Iterable) and not isinstance(matched_ids, (str, bytes, Mapping)):
        clean_ids = [str(identifier) for identifier in matched_ids if _integer(identifier) is not None]
        if clean_ids:
            lines.append("- 命中文档编号：" + "、".join(_markdown_label(identifier) for identifier in clean_ids))
    return lines


def _format_location(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, Mapping):
        return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(", ", ": "))
    text = str(value).strip()
    if not text:
        return ""
    # A location is metadata, so strip a raw absolute path if an importer used
    # one as its location.  Normal section/paragraph labels pass through intact.
    posix = PurePosixPath(text)
    windows = PureWindowsPath(text)
    if posix.is_absolute() or windows.is_absolute():
        return _path_basename(text)
    return text


def _format_region(value: Any) -> str:
    if not isinstance(value, Mapping):
        return ""
    return json.dumps(dict(value), ensure_ascii=False, sort_keys=True, separators=(", ", ": "))


def _text_status(result: Mapping[str, Any]) -> str:
    origin = str(result.get("text_origin") or "").strip().casefold()
    verified = result.get("source_verified")
    suffix = "已校验" if verified is True else "未校验"
    if origin == "original":
        return f"原始文件文本（{suffix}）"
    if origin == "pdf_text":
        return f"PDF 文本层（{suffix}，不代表扫描页视觉原文）"
    if origin == "ocr_index":
        return "OCR 识别与索引文本（非视觉原文）"
    if origin == "index":
        return "索引快照（非原文）"
    if verified is True:
        return "来源文本（已校验）"
    return "检索结果文本（校验状态未提供）"


def _markdown_code_block(text: str) -> str:
    runs = re.findall(r"`+", text)
    longest = max((len(run) for run in runs), default=0)
    fence = "`" * max(3, longest + 1)
    return f"{fence}\n{text}\n{fence}"


def _source_url(result: Mapping[str, Any], base_url: str) -> str:
    raw_url = str(result.get("url") or "").strip()
    # Only application routes and web URLs are safe to carry into an export.
    if raw_url.startswith(("/source/", "/audio/", "http://", "https://")):
        return urljoin(base_url, raw_url)

    passage_id = _integer(result.get("id"))
    if passage_id is None:
        return ""
    file_type = str(result.get("file_type") or "").lower().lstrip(".")
    route = "/audio/" if file_type in {"wav", "mp3", "m4a", "flac", "ogg"} else "/source/"
    collection = str(result.get("collection") or "").strip()
    url = f"{route}{passage_id}"
    if collection and collection != "default":
        # Keep the collection name readable in the exported Markdown link.
        # The workbench route accepts UTF-8 query values directly, and this
        # also keeps the evidence file searchable for non-Latin collection
        # names.
        url += f"?collection={collection}"
    return urljoin(base_url, url)


def render_search_excerpt_markdown(
    query: str,
    source_scope: Mapping[str, Any] | None = None,
    passages: Iterable[Any] | None = None,
    *,
    base_url: str = "",
    results: Iterable[Any] | None = None,
    preserve_order: bool = False,
) -> str:
    """Render the current search results as a stable Markdown evidence file.

    ``passages`` (or the keyword alias ``results``) must contain the results
    already returned by the caller.  The function never performs a search or
    reads a source file.  Each item may be a search-result mapping, a
    ``Passage``-like object, or the nested payload from ``source-preview``.
    Set ``preserve_order`` to retain the displayed search-result order instead
    of the default document/page/location order.
    """
    if passages is not None and results is not None:
        raise ValueError("请只提供 passages 或 results 其中一个参数。")
    raw_passages = passages if passages is not None else results
    normalised = [
        (index, _normalise_result(item))
        for index, item in enumerate(raw_passages or ())
        if item is not None
    ]
    scope = source_scope if isinstance(source_scope, Mapping) else {}
    if not preserve_order:
        document_order = _scope_document_order(scope)
        normalised.sort(key=lambda item: _sort_key(item, document_order))

    query_text = str(query or "").strip()
    lines = [
        "# 搜索片段导出",
        "",
        f"**查询词：** {_markdown_label(query_text) if query_text else '（未记录查询词）'}",
        "",
    ]
    lines.extend(_format_scope(scope))
    lines.extend(("", f"## 命中片段（{len(normalised)}）", ""))

    if not normalised:
        lines.extend(("当前检索范围内没有匹配的原文片段。", ""))
        return "\n".join(lines).rstrip() + "\n"

    for display_index, (_index, result) in enumerate(normalised, start=1):
        title = result.get("title") or result.get("filename") or f"片段 {display_index}"
        lines.extend((f"### {display_index}. {_markdown_label(title)}", ""))

        filename = result.get("filename")
        if filename:
            lines.append(f"- 来源文件：{_markdown_label(filename)}")
        location = _format_location(result.get("location"))
        if location:
            lines.append(f"- 定位：{_markdown_label(location)}")
        page = result.get("page")
        if page is not None and str(page).strip():
            lines.append(f"- 页码：第 {_markdown_label(page)} 页")
        region = _format_region(result.get("region"))
        if region:
            escaped_region = region.replace("`", "\\`")
            lines.append(f"- 区域：`{escaped_region}`")
        lines.append(f"- 文本状态：{_markdown_label(_text_status(result))}")
        source_url = _source_url(result, base_url)
        if source_url:
            lines.append(f"- 真实来源：[{_markdown_label('打开来源')}](<{source_url}>)")
        lines.extend(("", "#### 命中原文", "", _markdown_code_block(str(result.get("text") or "")), ""))

    return "\n".join(lines).rstrip() + "\n"
