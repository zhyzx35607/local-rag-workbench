"""Saved, editable comparisons backed by the existing source comparison flow."""

from __future__ import annotations

import csv
import io
import json
import re
import sqlite3
import uuid
from datetime import datetime, timezone
from typing import Any
from urllib.parse import urlsplit

from local_rag.storage import Collection
from rag_workbench.source_compare import compare_sources
from rag_workbench.source_compare.core import NO_EVIDENCE


_SERVICE_DURATION_DIMENSION = re.compile(r"服务期限|服务期|合同期限|合同期|订阅期限|订阅期|服务有效期")
_SERVICE_DURATION_LABEL = r"(?:服务(?:保障)?|合同|订阅|授权|许可|使用|维保|试用|质保)(?:期限|期|有效期|持续至|至)"
_SERVICE_DURATION_VALUE = r"(?:\d{1,4}|[一二三四五六七八九十百千万两零〇]+)\s*(?:年|个?月|天|日)"
_SERVICE_DURATION_DATE = r"20\d{2}\s*年\s*\d{1,2}\s*月(?:\s*\d{1,2}\s*[日号]?)?"
_SERVICE_DURATION_EVIDENCE = re.compile(
    rf"(?:{_SERVICE_DURATION_LABEL}.{{0,12}}(?:{_SERVICE_DURATION_VALUE}|{_SERVICE_DURATION_DATE})|"
    rf"{_SERVICE_DURATION_VALUE}.{{0,6}}{_SERVICE_DURATION_LABEL})"
)
_UNDISCLOSED_SERVICE_DURATION = re.compile(r"未披露|未提供|未约定|未说明|暂无|不详|以合同为准")
_DURATION_MENTION = re.compile(
    rf"(?P<date>{_SERVICE_DURATION_DATE})|"
    rf"(?P<number>\d{{1,4}}|[一二三四五六七八九十百千万两零〇]+)\s*(?P<unit>年|个?月|天|日)"
)
_CHINESE_DIGITS = {
    "零": 0,
    "〇": 0,
    "一": 1,
    "二": 2,
    "两": 2,
    "三": 3,
    "四": 4,
    "五": 5,
    "六": 6,
    "七": 7,
    "八": 8,
    "九": 9,
}
_CHINESE_UNITS = {"十": 10, "百": 100, "千": 1000}


def _number_value(value: str) -> int:
    if value.isdigit():
        return int(value)
    if all(character in _CHINESE_DIGITS for character in value):
        digits = "".join(str(_CHINESE_DIGITS[character]) for character in value)
        return int(digits)

    total = section = current = 0
    for character in value:
        if character in _CHINESE_DIGITS:
            current = _CHINESE_DIGITS[character]
        elif character in _CHINESE_UNITS:
            section += (current or 1) * _CHINESE_UNITS[character]
            current = 0
        elif character == "万":
            total += (section + current) * 10_000
            section = current = 0
    return total + section + current


def _duration_values(text: str) -> set[tuple[str, int | str]]:
    values = set()
    for match in _DURATION_MENTION.finditer(text):
        if match["date"]:
            values.add(("date", re.sub(r"\s+", "", match["date"])))
            continue
        number = _number_value(match["number"])
        unit = match["unit"]
        if unit == "年":
            values.add(("months", number * 12))
        elif unit.endswith("月"):
            values.add(("months", number))
        else:
            values.add(("days", number))
    return values


def _supported_service_durations(excerpt: str) -> set[tuple[str, int | str]]:
    values = set()
    for sentence in re.split(r"[。；;,，\n]+", excerpt):
        if _UNDISCLOSED_SERVICE_DURATION.search(sentence):
            continue
        for match in _SERVICE_DURATION_EVIDENCE.finditer(sentence):
            values.update(_duration_values(match.group(0)))
    return values


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _connection(collection: Collection) -> sqlite3.Connection:
    connection = collection._connect()
    connection.execute(
        """CREATE TABLE IF NOT EXISTS comparison_matrices (
               id TEXT PRIMARY KEY,
               collection_id INTEGER NOT NULL REFERENCES collections(id) ON DELETE CASCADE,
               question TEXT NOT NULL,
               title TEXT NOT NULL,
               created_at TEXT NOT NULL,
               updated_at TEXT NOT NULL,
               matrix_json TEXT NOT NULL
           )"""
    )
    connection.execute(
        "CREATE INDEX IF NOT EXISTS comparison_matrices_collection_updated "
        "ON comparison_matrices(collection_id, updated_at DESC)"
    )
    return connection


def _collection_id(collection: Collection, connection: sqlite3.Connection) -> int:
    return collection._collection_id(connection)


def _read_matrix(row: sqlite3.Row, collection: str) -> dict[str, Any]:
    matrix = json.loads(row["matrix_json"])
    matrix.update(
        {
            "id": row["id"],
            "title": row["title"],
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
            "collection": collection,
        }
    )
    return matrix


def _apply_service_duration_guard(matrix: dict[str, Any]) -> None:
    """Keep billing cadence from being treated as an explicit service or contract term."""
    for row in matrix["rows"]:
        if not _SERVICE_DURATION_DIMENSION.search(row["dimension"]):
            continue
        for cell in row["cells"]:
            sources = []
            supported_values = set()
            for source in cell["sources"]:
                values = _supported_service_durations(str(source.get("excerpt", "")))
                if values:
                    sources.append(source)
                    supported_values.update(values)
            answer_values = _duration_values(str(cell.get("answer", "")))
            if answer_values and not answer_values.issubset(supported_values):
                sources = []
            cell["sources"] = sources
            if not sources:
                cell["answer"] = NO_EVIDENCE
                cell["has_evidence"] = False
                cell["origin"] = "missing"
                cell["generated_answer"] = NO_EVIDENCE
                cell["generated_origin"] = "missing"
            else:
                cell["has_evidence"] = True


def _add_origins(matrix: dict[str, Any]) -> None:
    synthesized = matrix.get("mode") == "llm"
    for row in matrix["rows"]:
        for cell in row["cells"]:
            answer = str(cell.get("answer", "")).strip()
            if not answer or NO_EVIDENCE in answer or not cell.get("sources"):
                origin = "missing"
            else:
                origin = "source" if synthesized else "evidence"
            cell["generated_answer"] = answer if answer else NO_EVIDENCE
            cell["generated_origin"] = origin
            cell["origin"] = origin


def create_matrix(
    collection: Collection,
    document_ids: list[int],
    question: str,
    dimensions: list[str] | None = None,
    limit: int = 3,
    synthesize: bool = True,
) -> dict[str, Any]:
    """Generate a comparison with citations and save it in the collection database."""
    result = compare_sources(
        collection,
        document_ids,
        question,
        dimensions=dimensions,
        limit=limit,
        synthesize=synthesize,
    )
    matrix = {key: value for key, value in result.items() if key != "markdown"}
    _apply_service_duration_guard(matrix)
    _add_origins(matrix)

    matrix_id = uuid.uuid4().hex
    timestamp = _now()
    title = question.strip()[:80]
    with _connection(collection) as connection:
        collection_id = _collection_id(collection, connection)
        connection.execute(
            """INSERT INTO comparison_matrices
               (id, collection_id, question, title, created_at, updated_at, matrix_json)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (
                matrix_id,
                collection_id,
                result["question"],
                title,
                timestamp,
                timestamp,
                json.dumps(matrix, ensure_ascii=False, separators=(",", ":")),
            ),
        )
    matrix.update(
        {
            "id": matrix_id,
            "title": title,
            "created_at": timestamp,
            "updated_at": timestamp,
            "collection": collection.collection_name,
        }
    )
    return matrix


def list_matrices(collection: Collection) -> list[dict[str, Any]]:
    with _connection(collection) as connection:
        collection_id = _collection_id(collection, connection)
        rows = connection.execute(
            """SELECT id, question, title, created_at, updated_at, matrix_json
               FROM comparison_matrices WHERE collection_id=?
               ORDER BY updated_at DESC, id DESC""",
            (collection_id,),
        ).fetchall()
    results = []
    for row in rows:
        matrix = _read_matrix(row, collection.collection_name)
        results.append(
            {
                "id": matrix["id"],
                "title": matrix["title"],
                "question": matrix["question"],
                "documents": matrix["documents"],
                "dimensions": matrix["dimensions"],
                "mode": matrix["mode"],
                "created_at": matrix["created_at"],
                "updated_at": matrix["updated_at"],
            }
        )
    return results


def get_matrix(collection: Collection, matrix_id: str) -> dict[str, Any] | None:
    with _connection(collection) as connection:
        collection_id = _collection_id(collection, connection)
        row = connection.execute(
            """SELECT id, title, created_at, updated_at, matrix_json
               FROM comparison_matrices WHERE id=? AND collection_id=?""",
            (matrix_id, collection_id),
        ).fetchone()
    return _read_matrix(row, collection.collection_name) if row else None


def update_cell(
    collection: Collection,
    matrix_id: str,
    dimension_index: int,
    document_id: int,
    value: str,
) -> dict[str, Any] | None:
    """Save a personal value, or restore the generated answer when it is blank."""
    if not isinstance(value, str):
        raise ValueError("单元格内容必须是文字")
    if not isinstance(dimension_index, int) or isinstance(dimension_index, bool):
        raise ValueError("比较维度编号无效")
    if not isinstance(document_id, int) or isinstance(document_id, bool):
        raise ValueError("资料 ID 无效")
    with _connection(collection) as connection:
        collection_id = _collection_id(collection, connection)
        row = connection.execute(
            """SELECT id, title, created_at, updated_at, matrix_json
               FROM comparison_matrices WHERE id=? AND collection_id=?""",
            (matrix_id, collection_id),
        ).fetchone()
        if row is None:
            return None
        matrix = _read_matrix(row, collection.collection_name)
        if not 0 <= dimension_index < len(matrix["rows"]):
            raise ValueError("比较维度编号无效")
        cells = matrix["rows"][dimension_index]["cells"]
        cell = next((item for item in cells if item["document_id"] == document_id), None)
        if cell is None:
            raise ValueError("找不到对应资料的单元格")
        cleaned = value.strip()
        if cleaned:
            cell["answer"] = cleaned
            cell["origin"] = "personal"
        else:
            cell["answer"] = cell["generated_answer"]
            cell["origin"] = cell["generated_origin"]
        timestamp = _now()
        connection.execute(
            "UPDATE comparison_matrices SET updated_at=?, matrix_json=? WHERE id=? AND collection_id=?",
            (
                timestamp,
                json.dumps(
                    {key: value for key, value in matrix.items() if key not in {"id", "title", "created_at", "updated_at", "collection"}},
                    ensure_ascii=False,
                    separators=(",", ":"),
                ),
                matrix_id,
                collection_id,
            ),
        )
        refreshed = connection.execute(
            """SELECT id, title, created_at, updated_at, matrix_json
               FROM comparison_matrices WHERE id=? AND collection_id=?""",
            (matrix_id, collection_id),
        ).fetchone()
    return _read_matrix(refreshed, collection.collection_name)


def _absolute_source_url(source: dict[str, Any], base_url: str) -> str:
    url = str(source.get("url") or "")
    if not url and source.get("id") is not None:
        url = f"/source/{source['id']}"
    if not base_url or not url or urlsplit(url).scheme:
        return url
    return base_url.rstrip("/") + "/" + url.lstrip("/")


def _markdown_text(value: Any) -> str:
    return str(value).replace("\\", "\\\\").replace("|", "\\|").replace("\n", "<br>")


def _markdown_link_label(value: Any) -> str:
    return _markdown_text(value).replace("[", "\\[").replace("]", "\\]")


def _markdown_cell(cell: dict[str, Any], base_url: str) -> str:
    answer = str(cell.get("answer", ""))
    if cell.get("origin") == "personal":
        parts = [f"**个人补充：** {_markdown_text(answer)}"]
        if cell.get("sources"):
            parts.append("原生成依据（仅供参考，不代表个人补充内容有原文支持）：")
    elif cell.get("origin") == "missing":
        return "未找到依据"
    elif cell.get("origin") == "evidence":
        parts = [f"**仅检索依据：** {_markdown_text(answer)}"]
    else:
        parts = [_markdown_text(answer)]
    for number, source in enumerate(cell.get("sources", []), 1):
        location = " · ".join(
            str(part) for part in (source.get("title") or source.get("document"), source.get("location")) if part
        )
        label = f"[{number}] {_markdown_link_label(location or '原文') }"
        url = _absolute_source_url(source, base_url)
        citation = f"[{label}]({url})" if url else label
        excerpt = _markdown_text(source.get("excerpt", ""))
        parts.append(f"{citation}<br>“{excerpt}”")
    return "<br><br>".join(parts)


def export_markdown(matrix: dict[str, Any], base_url: str = "") -> str:
    """Export a source-numbered Markdown comparison table."""
    headers = ["比较维度", *(_markdown_text(item["title"]) for item in matrix["documents"])]
    lines = [
        f"# {_markdown_text(matrix.get('title') or '多资料对照')}",
        "",
        f"**比较问题：** {_markdown_text(matrix['question'])}",
        "",
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join("---" for _ in headers) + " |",
    ]
    for row in matrix["rows"]:
        cells = [_markdown_text(row["dimension"])]
        cells.extend(_markdown_cell(cell, base_url) for cell in row["cells"])
        lines.append("| " + " | ".join(cells) + " |")
    if matrix.get("notice"):
        lines.extend(["", f"> {_markdown_text(matrix['notice'])}"])
    return "\n".join(lines) + "\n"


def export_csv(matrix: dict[str, Any], base_url: str = "") -> str:
    """Export one row per dimension/document cell with numbered source details."""
    output = io.StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow(["比较维度", "资料", "结论", "内容来源", "来源编号", "原文位置", "原文片段", "来源链接"])
    for row in matrix["rows"]:
        for cell in row["cells"]:
            sources = cell.get("sources", [])
            writer.writerow(
                [
                    row["dimension"],
                    cell.get("document_title", ""),
                    cell.get("answer", ""),
                    {"source": "原文依据", "evidence": "仅检索依据", "missing": "未找到", "personal": "个人补充"}.get(cell.get("origin"), ""),
                    ", ".join(f"[{number}]" for number in range(1, len(sources) + 1)),
                    "\n".join(str(source.get("location", "")) for source in sources),
                    "\n".join(str(source.get("excerpt", "")) for source in sources),
                    "\n".join(_absolute_source_url(source, base_url) for source in sources),
                ]
            )
    return output.getvalue()
