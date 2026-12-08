"""Persistent, source-linked FAQ books for Local RAG Workbench."""

from __future__ import annotations

import html
import json
import re
import sqlite3
import uuid
from typing import Any
from urllib.parse import quote

from local_rag.storage import Collection


def _connect(database_path: str) -> sqlite3.Connection:
    connection = sqlite3.connect(
        database_path,
        timeout=30,
        uri=database_path.startswith("file:"),
    )
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    connection.execute("PRAGMA busy_timeout = 30000")
    connection.executescript(
        """
        CREATE TABLE IF NOT EXISTS faq_books (
            id TEXT PRIMARY KEY,
            collection_id INTEGER NOT NULL REFERENCES collections(id) ON DELETE CASCADE,
            title TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS faq_book_items (
            id TEXT PRIMARY KEY,
            book_id TEXT NOT NULL REFERENCES faq_books(id) ON DELETE CASCADE,
            position INTEGER NOT NULL,
            question TEXT NOT NULL,
            answer TEXT NOT NULL,
            sources_json TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS faq_books_collection
            ON faq_books(collection_id, updated_at);
        CREATE INDEX IF NOT EXISTS faq_book_items_order
            ON faq_book_items(book_id, position);
        """
    )
    return connection


def _collection_id(connection: sqlite3.Connection, collection: str) -> int:
    row = connection.execute(
        "SELECT id FROM collections WHERE name = ?", (collection,)
    ).fetchone()
    if row is None:
        raise ValueError(f"资料集“{collection}”不存在")
    return int(row["id"])


def _book_id(connection: sqlite3.Connection, book_id: str, collection: str) -> str:
    row = connection.execute(
        """SELECT b.id FROM faq_books b JOIN collections c ON c.id=b.collection_id
           WHERE b.id=? AND c.name=?""",
        (book_id, collection),
    ).fetchone()
    if row is None:
        raise ValueError("常见问题手册不存在")
    return str(row["id"])


def _source_url(source: dict[str, Any], collection: str) -> str:
    saved_url = str(source.get("url", ""))
    if re.fullmatch(
        r"/(?:source|audio)/\d+(?:\?[A-Za-z0-9_.~%=&-]*)?(?:#[A-Za-z0-9_.-]*)?",
        saved_url,
    ):
        return saved_url
    passage_id = source.get("id")
    if passage_id is None:
        return saved_url
    try:
        passage_id = int(passage_id)
    except (TypeError, ValueError):
        return saved_url
    audio_types = {"wav", "mp3", "m4a", "flac", "ogg"}
    file_type = str(source.get("file_type", "")).lower().lstrip(".")
    route = "audio" if file_type in audio_types else "source"
    url = f"/{route}/{passage_id}"
    if collection != "default":
        url += f"?collection={quote(collection, safe='')}"
    return url


def _read_book(connection: sqlite3.Connection, book_id: str, collection: str) -> dict[str, Any] | None:
    book = connection.execute(
        """SELECT b.id, b.title, b.created_at, b.updated_at, c.name AS collection
           FROM faq_books b JOIN collections c ON c.id=b.collection_id
           WHERE b.id=? AND c.name=?""",
        (book_id, collection),
    ).fetchone()
    if book is None:
        return None
    rows = connection.execute(
        "SELECT id, question, answer, sources_json FROM faq_book_items "
        "WHERE book_id=? ORDER BY position, id",
        (book_id,),
    ).fetchall()
    items = []
    for row in rows:
        sources = json.loads(row["sources_json"])
        for source in sources:
            source["url"] = _source_url(source, collection)
        items.append({
            "id": row["id"],
            "question": row["question"],
            "answer": row["answer"],
            "sources": sources,
        })
    return {**dict(book), "items": items}


def list_books(collection: Collection) -> list[dict[str, Any]]:
    with _connect(collection.database_path) as connection:
        collection_id = _collection_id(connection, collection.collection_name)
        rows = connection.execute(
            """SELECT b.id, b.title, b.created_at, b.updated_at,
                      COUNT(i.id) AS items
               FROM faq_books b LEFT JOIN faq_book_items i ON i.book_id=b.id
               WHERE b.collection_id=? GROUP BY b.id
               ORDER BY b.updated_at DESC, b.id""",
            (collection_id,),
        ).fetchall()
    return [dict(row) for row in rows]


def create_book(collection: Collection, title: str) -> dict[str, Any]:
    title = title.strip()
    if not title or len(title) > 200:
        raise ValueError("手册名称不能为空，且不能超过 200 个字符")
    book_id = uuid.uuid4().hex
    with _connect(collection.database_path) as connection:
        collection_id = _collection_id(connection, collection.collection_name)
        connection.execute(
            "INSERT INTO faq_books(id, collection_id, title) VALUES (?, ?, ?)",
            (book_id, collection_id, title),
        )
        result = _read_book(connection, book_id, collection.collection_name)
    if result is None:
        raise RuntimeError("手册保存失败")
    return result


def get_book(collection: Collection, book_id: str) -> dict[str, Any]:
    with _connect(collection.database_path) as connection:
        result = _read_book(connection, book_id, collection.collection_name)
    if result is None:
        raise ValueError("常见问题手册不存在")
    return result


def update_book(collection: Collection, book_id: str, title: str) -> dict[str, Any] | None:
    title = title.strip()
    if not title or len(title) > 200:
        raise ValueError("手册名称不能为空，且不能超过 200 个字符")
    with _connect(collection.database_path) as connection:
        updated = connection.execute(
            """UPDATE faq_books SET title=?, updated_at=CURRENT_TIMESTAMP WHERE id=?
               AND collection_id=(SELECT id FROM collections WHERE name=?)""",
            (title, book_id, collection.collection_name),
        )
        if not updated.rowcount:
            return None
        return _read_book(connection, book_id, collection.collection_name)


def _validate_item(question: str, answer: str) -> tuple[str, str]:
    question, answer = question.strip(), answer.strip()
    if not question or not answer:
        raise ValueError("问题和答案不能为空")
    if len(question) > 2000 or len(answer) > 10000:
        raise ValueError("问题不能超过 2000 个字符，答案不能超过 10000 个字符")
    return question, answer


def add_item(
    collection: Collection,
    book_id: str,
    question: str,
    answer: str,
    sources: list[dict[str, Any]],
) -> dict[str, Any]:
    question, answer = _validate_item(question, answer)
    if not isinstance(sources, list) or any(not isinstance(source, dict) for source in sources):
        raise ValueError("引用来源格式无效")
    item_id = uuid.uuid4().hex
    with _connect(collection.database_path) as connection:
        _book_id(connection, book_id, collection.collection_name)
        position = connection.execute(
            "SELECT COALESCE(MAX(position), -1) + 1 FROM faq_book_items WHERE book_id=?",
            (book_id,),
        ).fetchone()[0]
        connection.execute(
            """INSERT INTO faq_book_items(
                   id, book_id, position, question, answer, sources_json
               ) VALUES (?, ?, ?, ?, ?, ?)""",
            (item_id, book_id, position, question, answer, json.dumps(sources, ensure_ascii=False)),
        )
        connection.execute(
            "UPDATE faq_books SET updated_at=CURRENT_TIMESTAMP WHERE id=?", (book_id,)
        )
        result = _read_book(connection, book_id, collection.collection_name)
    if result is None:
        raise RuntimeError("手册条目保存失败")
    return result


def update_item(
    collection: Collection,
    book_id: str,
    item_id: str,
    question: str,
    answer: str,
) -> dict[str, Any]:
    question, answer = _validate_item(question, answer)
    with _connect(collection.database_path) as connection:
        _book_id(connection, book_id, collection.collection_name)
        updated = connection.execute(
            """UPDATE faq_book_items SET question=?, answer=?
               WHERE id=? AND book_id=?""",
            (question, answer, item_id, book_id),
        )
        if not updated.rowcount:
            raise ValueError("手册条目不存在")
        connection.execute(
            "UPDATE faq_books SET updated_at=CURRENT_TIMESTAMP WHERE id=?", (book_id,)
        )
        result = _read_book(connection, book_id, collection.collection_name)
    if result is None:
        raise RuntimeError("常见问题手册不存在")
    return result


def reorder_items(collection: Collection, book_id: str, item_ids: list[str]) -> dict[str, Any]:
    with _connect(collection.database_path) as connection:
        _book_id(connection, book_id, collection.collection_name)
        existing = [
            row[0] for row in connection.execute(
                "SELECT id FROM faq_book_items WHERE book_id=? ORDER BY position, id", (book_id,)
            )
        ]
        if len(item_ids) != len(set(item_ids)) or set(item_ids) != set(existing):
            raise ValueError("排序必须包含手册中的全部条目，且不能重复")
        connection.executemany(
            "UPDATE faq_book_items SET position=? WHERE id=? AND book_id=?",
            [(position, item_id, book_id) for position, item_id in enumerate(item_ids)],
        )
        connection.execute(
            "UPDATE faq_books SET updated_at=CURRENT_TIMESTAMP WHERE id=?", (book_id,)
        )
        result = _read_book(connection, book_id, collection.collection_name)
    if result is None:
        raise RuntimeError("常见问题手册不存在")
    return result


def delete_item(collection: Collection, book_id: str, item_id: str) -> dict[str, Any]:
    with _connect(collection.database_path) as connection:
        _book_id(connection, book_id, collection.collection_name)
        deleted = connection.execute(
            "DELETE FROM faq_book_items WHERE id=? AND book_id=?", (item_id, book_id)
        )
        if not deleted.rowcount:
            raise ValueError("手册条目不存在")
        rows = connection.execute(
            "SELECT id FROM faq_book_items WHERE book_id=? ORDER BY position, id", (book_id,)
        ).fetchall()
        connection.executemany(
            "UPDATE faq_book_items SET position=? WHERE id=?",
            [(position, row["id"]) for position, row in enumerate(rows)],
        )
        connection.execute(
            "UPDATE faq_books SET updated_at=CURRENT_TIMESTAMP WHERE id=?", (book_id,)
        )
        result = _read_book(connection, book_id, collection.collection_name)
    if result is None:
        raise RuntimeError("常见问题手册不存在")
    return result


def delete_book(collection: Collection, book_id: str) -> bool:
    with _connect(collection.database_path) as connection:
        deleted = connection.execute(
            """DELETE FROM faq_books WHERE id=?
               AND collection_id=(SELECT id FROM collections WHERE name=?)""",
            (book_id, collection.collection_name),
        )
    return bool(deleted.rowcount)


def _sources(item: dict[str, Any]) -> list[dict[str, Any]]:
    sources = item.get("sources", [])
    return sources if isinstance(sources, list) else []


def _markdown(value: object) -> str:
    return (
        str(value)
        .replace("\\", "\\\\")
        .replace("`", "\\`")
        .replace("[", "\\[")
        .replace("]", "\\]")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )


def _export_url(source: dict[str, Any]) -> str:
    url = str(source.get("url", ""))
    if re.fullmatch(r"/(?:source|audio)/\d+(?:\?[A-Za-z0-9_.~%=&-]*)?", url):
        return url
    return ""


def _markdown_excerpt(excerpt: str) -> str:
    return "\n".join(f"> {line}" if line else ">" for line in excerpt.splitlines())


def _faq_markdown(book: dict[str, Any]) -> str:
    items = book.get("items", [])
    lines = [f"# {_markdown(book.get('title', '常见问题手册'))}", "", "## 目录", ""]
    for index, item in enumerate(items, 1):
        lines.append(f"{index}. [{_markdown(item.get('question', ''))}](#问题-{index})")
    lines.extend(["", "---", ""])
    for index, item in enumerate(items, 1):
        lines.extend([
            f'<a id="问题-{index}"></a>',
            f"## {index}. {_markdown(item.get('question', ''))}",
            "",
            _markdown(item.get("answer", "")),
            "",
        ])
        for source_index, source in enumerate(_sources(item), 1):
            title = _markdown(source.get("title", source.get("document", "未命名来源")))
            location = _markdown(source.get("location", "原文片段"))
            link = _export_url(source)
            source_name = f"[{title} · {location}](<{link}>)" if link else f"{title} · {location}"
            lines.extend([f"### 原文摘录 {index}.{source_index}", "", f"来源：{source_name}", ""])
            excerpt = str(source.get("excerpt", ""))
            lines.extend([_markdown_excerpt(excerpt), ""])
    return "\n".join(lines).rstrip() + "\n"


def _faq_html(book: dict[str, Any]) -> str:
    items = book.get("items", [])
    toc = []
    rendered_items = []
    for index, item in enumerate(items, 1):
        question = html.escape(str(item.get("question", "")))
        answer = html.escape(str(item.get("answer", ""))).replace("\n", "<br>")
        anchor = f"问题-{index}"
        toc.append(f'<li><a href="#{anchor}">{question}</a></li>')
        sources = []
        for source_index, source in enumerate(_sources(item), 1):
            title = html.escape(str(source.get("title", source.get("document", "未命名来源"))))
            location = html.escape(str(source.get("location", "原文片段")))
            excerpt = html.escape(str(source.get("excerpt", ""))).replace("\n", "<br>")
            source_url = _export_url(source)
            linked_title = (
                f'<a href="{html.escape(source_url, quote=True)}">{title}</a>'
                if source_url else title
            )
            sources.append(
                f'<section class="evidence"><h3>原文摘录 {index}.{source_index}</h3>'
                f'<p class="source">来源：{linked_title} · {location}</p>'
                f'<blockquote>{excerpt}</blockquote></section>'
            )
        rendered_items.append(
            f'<article id="{anchor}" class="faq-item"><h2>{index}. {question}</h2>'
            f'<p class="answer">{answer}</p>{"".join(sources)}</article>'
        )
    title = html.escape(str(book.get("title", "常见问题手册")))
    return (
        "<!doctype html>\n<html lang=\"zh-CN\"><head><meta charset=\"utf-8\">"
        "<meta name=\"viewport\" content=\"width=device-width,initial-scale=1\">"
        f"<title>{title}</title><style>"
        "body{font:16px/1.7 system-ui,-apple-system,sans-serif;max-width:820px;margin:40px auto;padding:0 22px;color:#202a24;background:#fafbf8}"
        "h1{font-size:2rem;margin-bottom:1.4rem}nav,.faq-item{padding:20px 24px;margin:16px 0;background:#fff;border:1px solid #dce4da;border-radius:12px}"
        "nav h2,.faq-item h2{font-size:1.2rem;margin:0 0 .8rem}nav ol{margin:0;padding-left:1.5rem}"
        "a{color:#176b4a}.answer{white-space:pre-wrap;margin:.5rem 0 1.4rem}.evidence{border-top:1px solid #e5e9e2;padding-top:12px;margin-top:16px}"
        ".evidence h3{font-size:1rem;margin:0}.source{color:#5a665f;font-size:.9rem;margin:.2rem 0}.evidence blockquote{white-space:pre-wrap;margin:.7rem 0;padding:12px 16px;background:#f4f6f1;border-left:3px solid #91ac98}"
        "</style></head><body><main><h1>常见问题手册：" + title + "</h1>"
        f"<nav aria-label=\"目录\"><h2>目录</h2><ol>{''.join(toc)}</ol></nav>"
        f"{''.join(rendered_items)}</main></body></html>\n"
    )


def export_book(book: dict[str, Any], format: str) -> tuple[str, str, str]:
    safe_id = re.sub(r"[^a-zA-Z0-9_-]", "", str(book.get("id", "")))[:8]
    if format in {"md", "markdown"}:
        return _faq_markdown(book), f"常见问题手册-{safe_id or 'export'}.md", "text/markdown;charset=utf-8"
    if format in {"html", "网页"}:
        return _faq_html(book), f"常见问题手册-{safe_id or 'export'}.html", "text/html;charset=utf-8"
    raise ValueError("导出格式必须是 Markdown 或 HTML")
