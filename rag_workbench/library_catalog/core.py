"""Render a self-contained HTML directory of collection documents."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from html import escape
from urllib.parse import urlsplit
from typing import Any


def _text(value: Any) -> str:
    return str(value).strip() if value is not None else ""


def _safe_link(value: str) -> str:
    """Allow web links and same-app routes without active or file schemes."""
    if not value or "\\" in value or any(ord(char) < 32 for char in value):
        return ""
    parsed = urlsplit(value)
    if parsed.scheme:
        return value if parsed.scheme.lower() in {"http", "https"} and parsed.netloc else ""
    return value if value.startswith("/") and not value.startswith("//") else ""


def _source_link(url: str, label: str) -> str:
    safe_url = _safe_link(url)
    if not safe_url:
        return ""
    return (
        f'<a href="{escape(safe_url, quote=True)}" target="_blank" '
        f'rel="noopener noreferrer">{escape(label or safe_url)}</a>'
    )


def render_catalog_html(
    entries: Iterable[Mapping[str, Any]], title: str = "资料目录"
) -> str:
    """Return an offline-ready HTML directory with title search and source details.

    Entries use ``title``, ``summary``, ``source_url``, ``source_label`` and
    ``path`` fields. All values are rendered as escaped text and no remote assets
    or scripts are loaded.
    """
    page_title = _text(title) or "资料目录"
    cards: list[str] = []
    for entry in entries:
        item_title = _text(entry.get("title")) or "未命名资料"
        summary = _text(entry.get("summary")) or "暂无摘要"
        source_url = _text(entry.get("source_url"))
        source_label = _text(entry.get("source_label"))
        path = _text(entry.get("path"))
        source_link = _source_link(source_url, source_label)
        details: list[str] = []
        if source_link:
            details.append(f"<dt>来源链接</dt><dd>{source_link}</dd>")
        elif source_label:
            details.append(f"<dt>来源</dt><dd>{escape(source_label)}</dd>")
        if path:
            details.append(f"<dt>来源文件</dt><dd><code>{escape(path)}</code></dd>")
        if not details:
            details.append("<dt>来源</dt><dd>暂无来源信息</dd>")
        cards.append(
            '<article class="entry" data-title="'
            f'{escape(item_title.lower(), quote=True)}">'
            f"<h2>{escape(item_title)}</h2>"
            f"<p>{escape(summary)}</p>"
            f"<details><summary>查看来源信息</summary><dl>{''.join(details)}</dl></details>"
            "</article>"
        )

    card_html = "\n".join(cards) or '<p class="empty" id="empty-catalog">这个资料集还没有可展示的资料。</p>'
    count = len(cards)
    return f"""<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{escape(page_title)}</title>
  <style>
    :root {{ color-scheme: light; font-family: system-ui, -apple-system, "Segoe UI", sans-serif; color: #20312c; background: #f4f7f5; }}
    body {{ max-width: 900px; margin: 0 auto; padding: 32px 20px 56px; }}
    header {{ margin-bottom: 24px; }} h1 {{ margin: 0 0 8px; font-size: 1.8rem; }}
    .meta {{ color: #60716a; margin: 0; }}
    label {{ display: block; margin: 22px 0 6px; font-weight: 650; }}
    input {{ box-sizing: border-box; width: 100%; padding: 11px 12px; border: 1px solid #b9c8c1; border-radius: 8px; font: inherit; background: white; }}
    #results {{ display: grid; gap: 12px; margin-top: 16px; }}
    .entry {{ padding: 18px 20px; border: 1px solid #d8e2dd; border-radius: 10px; background: white; }}
    .entry h2 {{ margin: 0 0 8px; font-size: 1.15rem; }} .entry p {{ margin: 0 0 14px; line-height: 1.65; white-space: pre-wrap; }}
    details {{ border-top: 1px solid #edf1ef; padding-top: 10px; }} summary {{ cursor: pointer; color: #28614e; font-weight: 600; }}
    dl {{ display: grid; grid-template-columns: max-content minmax(0, 1fr); gap: 7px 12px; margin: 12px 0 0; overflow-wrap: anywhere; }}
    dt {{ color: #60716a; }} dd {{ margin: 0; }} a {{ color: #17664c; }} code {{ white-space: pre-wrap; }}
    .empty {{ padding: 20px; text-align: center; color: #60716a; }}
    @media (max-width: 560px) {{ body {{ padding: 24px 14px 40px; }} dl {{ grid-template-columns: 1fr; gap: 3px; }} dd {{ margin-bottom: 8px; }} }}
  </style>
</head>
<body>
  <header><h1>{escape(page_title)}</h1><p class="meta">共 <span id="count">{count}</span> 份资料 · 本页面可离线打开</p></header>
  <label for="search">按标题筛选</label>
  <input id="search" type="search" placeholder="输入资料标题" autocomplete="off">
  <main id="results" aria-live="polite">{card_html}<p class="empty" id="no-results" hidden>没有符合条件的资料。</p></main>
  <script>
    const search = document.querySelector('#search');
    const cards = [...document.querySelectorAll('.entry')];
    const count = document.querySelector('#count');
    const noResults = document.querySelector('#no-results');
    const emptyCatalog = document.querySelector('#empty-catalog');
    search.addEventListener('input', () => {{
      const query = search.value.trim().toLowerCase();
      let visible = 0;
      cards.forEach((card) => {{
        const match = card.dataset.title.includes(query);
        card.hidden = !match;
        if (match) visible += 1;
      }});
      count.textContent = String(visible);
      noResults.hidden = !query || visible > 0;
      if (emptyCatalog) emptyCatalog.hidden = Boolean(query);
    }});
  </script>
</body>
</html>
"""
