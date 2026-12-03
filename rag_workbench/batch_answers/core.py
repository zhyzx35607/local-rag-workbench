"""Question-set parsing, answer runs, persistence, and answer-pack exports."""

from __future__ import annotations

import csv
import html
import io
import json
import re
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import quote

import yaml

from local_rag.faq import _question_terms, build_faq
from local_rag.storage import _QUERY_STOP_WORDS, Collection


def parse_question_set(text: str, filename: str = "questions.yaml") -> dict[str, Any]:
    """Read a JSON or YAML list of questions, optionally with a set name."""
    suffix = Path(filename).suffix.lower()
    if suffix not in {".json", ".yaml", ".yml"}:
        raise ValueError("Question set file must end in .json, .yaml, or .yml")
    try:
        content = json.loads(text) if suffix == ".json" else yaml.safe_load(text)
    except (json.JSONDecodeError, yaml.YAMLError) as error:
        raise ValueError(f"Could not parse question set: {error}") from error

    if isinstance(content, list):
        name = Path(filename).stem
        questions = content
    elif isinstance(content, dict):
        name = content.get("name") or content.get("title") or Path(filename).stem
        questions = content.get("questions")
    else:
        raise TypeError("Question set must be a list or an object with a questions list")

    if not isinstance(name, str) or not name.strip():
        raise ValueError("Question set name must be text")
    if not isinstance(questions, list) or any(not isinstance(item, str) for item in questions):
        raise ValueError("Question set must contain a list of question strings")
    cleaned = [question.strip() for question in questions if question.strip()]
    _validate_questions(cleaned)
    return {"name": name.strip(), "questions": cleaned}


def _validate_questions(questions: list[str]) -> None:
    if not questions:
        raise ValueError("Add at least one question")
    if any(len(question) > 2000 for question in questions):
        raise ValueError("Questions must be 2000 characters or fewer")


def _connection(collection: Collection) -> sqlite3.Connection:
    connection = collection._connect()
    connection.execute(
        """CREATE TABLE IF NOT EXISTS batch_answer_runs (
               id TEXT PRIMARY KEY,
               collection_id INTEGER NOT NULL REFERENCES collections(id) ON DELETE CASCADE,
               name TEXT NOT NULL,
               created_at TEXT NOT NULL,
               updated_at TEXT NOT NULL,
               question_count INTEGER NOT NULL,
               items_json TEXT NOT NULL
           )"""
    )
    connection.execute(
        "CREATE INDEX IF NOT EXISTS batch_answer_runs_collection_created "
        "ON batch_answer_runs(collection_id, created_at DESC)"
    )
    return connection


def _collection_id(collection: Collection, connection: sqlite3.Connection) -> int:
    row = connection.execute(
        "SELECT id FROM collections WHERE name = ?", (collection.collection_name,)
    ).fetchone()
    if row is None:
        raise ValueError(f"Collection '{collection.collection_name}' does not exist")
    return int(row["id"])


def _confidence(question: str, sources: list[dict[str, Any]]) -> float:
    terms = _question_terms(question)
    if not terms:
        return 0.0
    evidence_terms = {
        term.lower()
        for source in sources
        for term in re.findall(r"[^\W_]+", str(source.get("excerpt", "")), flags=re.UNICODE)
        if term.lower() not in _QUERY_STOP_WORDS
    }
    return round(len(terms & evidence_terms) / len(terms), 2)


def _prepare_run_items(items: list[dict[str, Any]], collection_name: str) -> list[dict[str, Any]]:
    prepared = []
    for item in items:
        current = dict(item)
        sources = []
        for source in current.get("sources", []):
            citation = dict(source)
            citation["collection"] = collection_name
            source_id = citation.get("id")
            if source_id is not None:
                query = "" if collection_name == "default" else f"?collection={quote(collection_name)}"
                citation["url"] = f"/source/{source_id}{query}"
                page = citation.get("page")
                if citation.get("file_type") == "pdf" and page:
                    page_query = "" if collection_name == "default" else f"?collection={quote(collection_name)}"
                    citation["page_url"] = f"/source/{source_id}/pdf{page_query}#page={page}&toolbar=0&view=FitH"
            sources.append(citation)
        current["sources"] = sources
        current["confidence"] = None if current.get("unanswered") else _confidence(current["question"], sources)
        prepared.append(current)
    return prepared


def run_batch(
    collection: Collection,
    questions: list[str],
    *,
    name: str = "Question set",
    offline: bool = False,
) -> dict[str, Any]:
    cleaned = [question.strip() for question in questions if question.strip()]
    _validate_questions(cleaned)
    if not name.strip():
        raise ValueError("Question set name cannot be empty")

    result = build_faq(collection, cleaned, offline=offline)
    items = _prepare_run_items(result["items"], collection.collection_name)
    run_id = uuid.uuid4().hex
    created_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    with _connection(collection) as connection:
        collection_id = _collection_id(collection, connection)
        connection.execute(
            """INSERT INTO batch_answer_runs
               (id, collection_id, name, created_at, updated_at, question_count, items_json)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (
                run_id,
                collection_id,
                name.strip(),
                created_at,
                created_at,
                len(items),
                json.dumps(items, ensure_ascii=False),
            ),
        )
    return {
        "id": run_id,
        "collection": collection.collection_name,
        "name": name.strip(),
        "created_at": created_at,
        "updated_at": created_at,
        "items": items,
    }


def list_runs(collection: Collection) -> list[dict[str, Any]]:
    with _connection(collection) as connection:
        collection_id = _collection_id(collection, connection)
        rows = connection.execute(
            """SELECT id, name, created_at, updated_at, question_count
               FROM batch_answer_runs WHERE collection_id = ?
               ORDER BY created_at DESC, rowid DESC""",
            (collection_id,),
        ).fetchall()
    return [
        {
            "id": row["id"],
            "collection": collection.collection_name,
            "name": row["name"],
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
            "count": row["question_count"],
        }
        for row in rows
    ]


def get_run(collection: Collection, run_id: str) -> dict[str, Any] | None:
    with _connection(collection) as connection:
        collection_id = _collection_id(collection, connection)
        row = connection.execute(
            """SELECT id, name, created_at, updated_at, items_json
               FROM batch_answer_runs WHERE id = ? AND collection_id = ?""",
            (run_id, collection_id),
        ).fetchone()
    if row is None:
        return None
    return {
        "id": row["id"],
        "collection": collection.collection_name,
        "name": row["name"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
        "items": _prepare_run_items(json.loads(row["items_json"]), collection.collection_name),
    }


def rerun_question(
    collection: Collection,
    run_id: str,
    question_index: int,
    *,
    offline: bool = False,
) -> dict[str, Any]:
    run = get_run(collection, run_id)
    if run is None:
        raise ValueError(f"Batch run '{run_id}' was not found")
    if question_index < 0 or question_index >= len(run["items"]):
        raise ValueError("Question index is out of range")

    item = run["items"][question_index]
    rebuilt = build_faq(collection, [item["question"]], offline=offline)["items"][0]
    rebuilt["id"] = item["id"]
    updated_items = list(run["items"])
    updated_items[question_index] = _prepare_run_items([rebuilt], collection.collection_name)[0]
    updated_at = datetime.now(timezone.utc).isoformat(timespec="seconds")

    with _connection(collection) as connection:
        collection_id = _collection_id(collection, connection)
        cursor = connection.execute(
            """UPDATE batch_answer_runs SET updated_at = ?, items_json = ?
               WHERE id = ? AND collection_id = ?""",
            (updated_at, json.dumps(updated_items, ensure_ascii=False), run_id, collection_id),
        )
        if cursor.rowcount == 0:
            raise ValueError(f"Batch run '{run_id}' was not found")

    run["updated_at"] = updated_at
    run["items"] = updated_items
    return run


def _file_url(source: dict[str, Any]) -> str:
    file_path = source.get("file")
    if file_path:
        return Path(str(file_path)).expanduser().resolve().as_uri()
    return "http://127.0.0.1:8000" + str(source.get("url", ""))


def _page_url(source: dict[str, Any]) -> str:
    url = _file_url(source)
    page = source.get("page")
    if source.get("file_type") == "pdf" and page:
        return f"{url}#page={page}"
    return ""


def _safe_markdown(value: object) -> str:
    return (
        str(value).replace("\\", "\\\\").replace("[", "\\[").replace("]", "\\]")
        .replace("\r", " ").replace("\n", " ").replace("<", "&lt;").replace(">", "&gt;")
    )


def markdown_export(run: dict[str, Any]) -> str:
    lines = [f"# Answer pack: {_safe_markdown(run['name'])}", "", f"Collection: {_safe_markdown(run['collection'])}", ""]
    for index, item in enumerate(run["items"], start=1):
        lines.extend([f"## {index}. {_safe_markdown(item['question'])}", "", _safe_markdown(item["answer"]), ""])
        if item.get("unanswered"):
            lines.extend(["**Status:** Unanswered", ""])
            continue
        lines.extend([f"**Confidence:** {round(float(item.get('confidence') or 0) * 100)}%", ""])
        for source in item.get("sources", []):
            title = _safe_markdown(source.get("title", "Source"))
            location = _safe_markdown(source.get("location", ""))
            file_link = _file_url(source)
            page_link = _page_url(source)
            label = f"{title} · {location}" if location else title
            lines.append(f"- [{label}]({file_link})")
            if page_link:
                lines.append(f"  [Open page {source['page']}]({page_link})")
            excerpt = _safe_markdown(source.get("excerpt", ""))
            if excerpt:
                lines.append(f"  > {excerpt}")
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def csv_export(run: dict[str, Any]) -> str:
    output = io.StringIO(newline="")
    writer = csv.DictWriter(
        output,
        fieldnames=("question", "answer", "status", "confidence", "sources", "source_links", "page_links"),
    )
    writer.writeheader()
    for item in run["items"]:
        sources = item.get("sources", [])
        writer.writerow(
            {
                "question": item["question"],
                "answer": item["answer"],
                "status": "unanswered" if item.get("unanswered") else "answered",
                "confidence": "" if item.get("unanswered") else f"{round(float(item.get('confidence') or 0) * 100)}%",
                "sources": " | ".join(str(source.get("title", "Source")) for source in sources),
                "source_links": " | ".join(_file_url(source) for source in sources),
                "page_links": " | ".join(url for source in sources if (url := _page_url(source))),
            }
        )
    return output.getvalue()


def html_export(run: dict[str, Any]) -> str:
    rows = []
    for index, item in enumerate(run["items"], start=1):
        question = html.escape(str(item["question"]))
        answer = html.escape(str(item["answer"])).replace("\n", "<br>")
        if item.get("unanswered"):
            evidence = "<p class=\"state unanswered\">Unanswered · no supporting evidence found</p>"
        else:
            confidence = round(float(item.get("confidence") or 0) * 100)
            state = f"Confidence {confidence}%"
            links = []
            for source in item.get("sources", []):
                title = html.escape(str(source.get("title", "Source")))
                location = html.escape(str(source.get("location", "")))
                source_url = html.escape(_file_url(source), quote=True)
                page_url = html.escape(_page_url(source), quote=True)
                page = source.get("page")
                page_link = f' · <a href="{page_url}">Page {html.escape(str(page))}</a>' if page_url else ""
                excerpt = html.escape(str(source.get("excerpt", ""))).replace("\n", "<br>")
                links.append(
                    f'<li><a href="{source_url}">{title}</a> · {location}{page_link}'
                    f"<blockquote>{excerpt}</blockquote></li>"
                )
            evidence = f"<p class=\"state\">{state}</p><ul>{''.join(links)}</ul>"
        rows.append(
            f'<article class="answer"><h2>{index}. {question}</h2><p>{answer}</p>{evidence}</article>'
        )
    title = html.escape(str(run["name"]))
    collection = html.escape(str(run["collection"]))
    return (
        "<!doctype html><html lang=\"en\"><head><meta charset=\"utf-8\">"
        "<meta name=\"viewport\" content=\"width=device-width,initial-scale=1\">"
        f"<title>Answer pack: {title}</title><style>"
        "body{font:16px/1.6 system-ui,sans-serif;max-width:900px;margin:40px auto;padding:0 22px;color:#172a28;background:#f5f8f6}"
        "h1{font-size:2rem}.answer{background:white;border:1px solid #dce7e2;border-radius:12px;padding:20px 24px;margin:16px 0}"
        "h2{font-size:1.15rem}.state{color:#167064;font-weight:650}.unanswered{color:#755b13}"
        "a{color:#087c70}blockquote{border-left:3px solid #dce7e2;padding-left:12px;color:#4d615c;margin-left:0}"
        f"</style></head><body><main><h1>Answer pack: {title}</h1><p>Collection: {collection}</p>{''.join(rows)}"
        "</main></body></html>\n"
    )


def export_run(run: dict[str, Any], format: str) -> str:
    normalized_format = format.lower().lstrip(".")
    if normalized_format in {"md", "markdown"}:
        return markdown_export(run)
    if normalized_format == "csv":
        return csv_export(run)
    if normalized_format in {"html", "htm"}:
        return html_export(run)
    raise ValueError("Format must be Markdown, CSV, or HTML")
