"""保存回答与引用快照，生成可独立打开的中文分享页面。"""

from __future__ import annotations

import html
import json
import re
import secrets
import sqlite3
from collections.abc import Mapping
from datetime import datetime, timezone
from typing import Any
from urllib.parse import urljoin, urlsplit

from local_rag.storage import Collection


def _connection(collection: Collection) -> sqlite3.Connection:
    connection = collection._connect()
    connection.execute(
        """CREATE TABLE IF NOT EXISTS answer_shares (
               token TEXT PRIMARY KEY,
               collection_id INTEGER NOT NULL REFERENCES collections(id) ON DELETE CASCADE,
               question TEXT NOT NULL,
               answer TEXT NOT NULL,
               mode TEXT NOT NULL,
               sources_json TEXT NOT NULL,
               created_at TEXT NOT NULL,
               revoked_at TEXT
           )"""
    )
    connection.execute(
        "CREATE INDEX IF NOT EXISTS answer_shares_collection_created "
        "ON answer_shares(collection_id, created_at DESC)"
    )
    return connection


def _share(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "token": row["token"],
        "collection": row["collection"],
        "question": row["question"],
        "answer": row["answer"],
        "mode": row["mode"],
        "sources": json.loads(row["sources_json"]),
        "created_at": row["created_at"],
        "revoked_at": row["revoked_at"],
    }


_SELECT = (
    "SELECT answer_shares.*, collections.name AS collection FROM answer_shares "
    "JOIN collections ON collections.id=answer_shares.collection_id "
)


def _safe_url(value: Any, base_url: str = "") -> str:
    url = str(value or "").strip()
    if (
        not url
        or url.startswith("//")
        or "\\" in url
        or any(ord(character) < 32 for character in url)
    ):
        return ""
    try:
        parts = urlsplit(url)
        if parts.scheme.lower() in {"http", "https"} and parts.netloc:
            return url
        if url.startswith("/") and not parts.scheme and not parts.netloc:
            return urljoin(_safe_url(base_url), url) if base_url else url
    except ValueError:
        pass
    return ""


def _sources(session: Mapping[str, Any], base_url: str) -> list[dict[str, Any]]:
    raw_sources = session.get("sources", [])
    if not isinstance(raw_sources, list) or any(
        not isinstance(source, Mapping) for source in raw_sources
    ):
        raise ValueError("回答的原文出处必须是列表。")
    sources = [dict(source) for source in raw_sources]
    citation_numbers = set()
    for index, source in enumerate(sources, start=1):
        number = source.get("citation_number", index)
        if isinstance(number, bool) or not isinstance(number, int) or number < 1:
            raise ValueError("引用编号无效，请重新提问后分享。")
        if number in citation_numbers:
            raise ValueError("引用编号重复，请重新提问后分享。")
        citation_numbers.add(number)
        for field in ("url", "original_url", "precise_url", "page_url"):
            if field in source:
                source[field] = _safe_url(source[field], base_url)
    return sources


def create_share(
    collection: Collection, session: Mapping[str, Any], *, base_url: str = ""
) -> dict[str, Any]:
    """保存回答及完整引用快照，来源链接可从下载的 HTML 回到应用。"""
    answer = str(session.get("answer") or "")
    if not answer.strip():
        raise ValueError("该回答为空，无法生成分享页。")
    token = secrets.token_urlsafe(24)
    sources_json = json.dumps(_sources(session, base_url), ensure_ascii=False)
    with _connection(collection) as connection:
        connection.execute(
            """INSERT INTO answer_shares
               (token, collection_id, question, answer, mode, sources_json, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (
                token,
                collection._collection_id(connection),
                str(session.get("question") or ""),
                answer,
                str(session.get("mode") or ""),
                sources_json,
                datetime.now(timezone.utc).isoformat(timespec="seconds"),
            ),
        )
        row = connection.execute(_SELECT + "WHERE token=?", (token,)).fetchone()
    return _share(row)


def get_share(
    collection: Collection, token: str, *, include_revoked: bool = False
) -> dict[str, Any] | None:
    """以随机分享口令读取同数据库中的快照，适用于独立分享地址。"""
    with _connection(collection) as connection:
        row = connection.execute(_SELECT + "WHERE token=?", (token,)).fetchone()
    if row is None or (row["revoked_at"] is not None and not include_revoked):
        return None
    return _share(row)


def list_shares(collection: Collection) -> list[dict[str, Any]]:
    """列出当前知识库的分享记录及撤销状态。"""
    with _connection(collection) as connection:
        rows = connection.execute(
            _SELECT + "WHERE collection_id=? ORDER BY created_at DESC, token",
            (collection._collection_id(connection),),
        ).fetchall()
    return [_share(row) for row in rows]


def revoke_share(collection: Collection, token: str) -> bool:
    """撤销当前知识库的分享口令，重复调用保留首次撤销时间。"""
    with _connection(collection) as connection:
        cursor = connection.execute(
            """UPDATE answer_shares SET revoked_at=COALESCE(revoked_at, ?)
               WHERE token=? AND collection_id=?""",
            (
                datetime.now(timezone.utc).isoformat(timespec="seconds"),
                token,
                collection._collection_id(connection),
            ),
        )
    return cursor.rowcount > 0


_STYLE = """
:root{font-family:system-ui,-apple-system,"Microsoft YaHei",sans-serif;color:#172b36;background:#f4f6f7;line-height:1.75}
*{box-sizing:border-box}body{margin:0}main{max-width:900px;margin:40px auto;padding:44px 52px;background:white;border:1px solid #dce3e7;border-radius:12px}
h1{font-size:1.8rem;line-height:1.4;overflow-wrap:anywhere}h2{font-size:1.2rem;margin:30px 0 12px}h3{font-size:1.02rem;margin:0}
a{color:#096877;text-underline-offset:3px}button{font:inherit;cursor:pointer;padding:8px 14px;border:1px solid #c5d3d8;border-radius:7px;background:#fff;color:#134e59}
.actions{display:flex;flex-wrap:wrap;gap:10px;margin-bottom:26px}.meta,.location{font-size:.9rem;color:#596c76}.answer,.excerpt{white-space:pre-wrap;overflow-wrap:anywhere}
.answer{font-size:1.02rem}.source{padding:20px 0;border-top:1px solid #dce3e7;break-inside:avoid}.source:target{background:#f0f8f8}.location{margin:5px 0}.source-links{display:flex;flex-wrap:wrap;gap:18px;margin:10px 0}
.excerpt{margin:12px 0 0;padding-left:16px;border-left:3px solid #c9dfe2;color:#334b58}.preview{padding:10px 14px;background:#eef7f7;border-radius:7px;color:#215a63}
footer{margin-top:32px;padding-top:16px;border-top:1px solid #dce3e7;font-size:.85rem;color:#657780}
@media(max-width:640px){main{margin:0;padding:24px 20px;border:0;border-radius:0}h1{font-size:1.5rem}}
@media print{@page{margin:18mm}body,main{background:#fff}main{max-width:none;margin:0;padding:0;border:0}.actions,.preview{display:none}a{color:inherit}.source{break-inside:auto}h2,h3{break-after:avoid}}
"""

_SCRIPT = """
document.getElementById('print-share').addEventListener('click', () => window.print());
document.getElementById('save-share').addEventListener('click', () => {
  const blob = new Blob(['<!doctype html>\\n', document.documentElement.outerHTML], {type: 'text/html;charset=utf-8'});
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = 'answer-share.html';
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
});
"""


def render_share_html(
    session: Mapping[str, Any], base_url: str = "", *, preview: bool = False
) -> str:
    """渲染无需远程资源的分享页，保留正文、引用编号和可用原文链接。"""
    answer = str(session.get("answer") or "")
    if not answer.strip():
        raise ValueError("该回答为空，无法生成分享页。")
    sources = _sources(session, base_url)
    source_cards = []
    citation_links = {}
    for index, source in enumerate(sources, start=1):
        number = source.get("citation_number", index)
        citation_links[str(number)] = f'<a href="#source-{number}">[{number}]</a>'
        title = html.escape(str(source.get("title") or source.get("document") or f"出处 {number}"))
        location = str(source.get("location") or "")
        page = source.get("page")
        if page:
            location = f"{location} · 第 {page} 页" if location else f"第 {page} 页"
        excerpt = html.escape(str(source.get("content") or source.get("excerpt") or ""))
        availability_status = str(source.get("availability_status") or "")
        status_html = (
            f'<p class="source-status">{html.escape(availability_status)}</p>'
            if availability_status
            else ""
        )
        links = []
        for url, label, class_name in (
            (source.get("precise_url"), "打开原文（定位引用并可返回回答）", "source-precise-link"),
            (source.get("original_url") or source.get("url"), "打开原文", "source-link"),
            (source.get("page_url"), "打开原始页面", "source-link"),
        ):
            if url:
                links.append(
                    f'<a class="{class_name}" href="{html.escape(url, quote=True)}" '
                    f'target="_blank" rel="noopener noreferrer">{label}</a>'
                )
        source_cards.append(
            f'<article class="source" id="source-{number}"><h3>[{number}] {title}</h3>'
            f'<p class="location">{html.escape(location)}</p>{status_html}'
            f'<div class="source-links">{"".join(links)}</div>'
            f'<blockquote class="excerpt">{excerpt}</blockquote></article>'
        )
    answer_html = html.escape(answer)
    answer_html = re.sub(
        r"\[(\d+)\]",
        lambda match: citation_links.get(match.group(1), match.group(0)),
        answer_html,
    )
    answer_citations = ""
    if session.get("mode") == "extractive":
        cited_numbers = set(re.findall(r"\[(\d+)\]", answer))
        missing_links = [link for number, link in citation_links.items() if number not in cited_numbers]
        if missing_links:
            answer_citations = (
                '<p class="answer-citations" aria-label="回答引用来源">原文依据：'
                + " ".join(missing_links)
                + "</p>"
            )
    question = html.escape(str(session.get("question") or "（未记录问题）"))
    collection = html.escape(str(session.get("collection") or "default"))
    preview_message = '<p class="preview">分享页预览，生成后可获取分享链接。</p>' if preview else ""
    citations = "".join(source_cards) or "<p>本条回答未附原文出处。</p>"
    return (
        '<!doctype html>\n<html lang="zh-CN"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        '<meta name="referrer" content="no-referrer">'
        '<meta name="robots" content="noindex,nofollow">'
        f'<title>{question} · 知识库回答分享</title><style>{_STYLE}</style></head><body><main>'
        '<nav class="actions" aria-label="分享页操作">'
        '<button id="print-share" type="button">打印 / 保存 PDF</button>'
        '<button id="save-share" type="button">保存 HTML</button></nav>'
        f'{preview_message}<p class="meta">知识库空间 {collection}</p><h1>{question}</h1>'
        f'<section id="answer"><h2>回答</h2><div class="answer">{answer_html}</div>{answer_citations}</section>'
        f'<section id="sources"><h2>引用来源与原文定位</h2>{citations}</section>'
        '<footer>本页面保存生成时的回答与引用快照。原文链接由本地知识库应用提供。</footer>'
        f'</main><script>{_SCRIPT}</script></body></html>\n'
    )
