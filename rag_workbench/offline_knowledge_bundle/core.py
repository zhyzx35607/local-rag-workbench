"""生成可在浏览器本地打开的知识库静态阅读站点。"""

from __future__ import annotations

import html
import json
import re
import shutil
import zipfile
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from local_rag.storage import Collection, Passage
from rag_workbench.answer_bookmarks import list_bookmarks


_CSS = r"""
:root{color-scheme:light;--ink:#17201c;--muted:#5d6b64;--line:#d9e2dc;--paper:#f5f7f4;--green:#176b4a;--soft:#e8f2eb;font:16px/1.6 system-ui,-apple-system,"Segoe UI",sans-serif}*{box-sizing:border-box}body{margin:0;background:var(--paper);color:var(--ink)}header{background:#fff;border-bottom:1px solid var(--line);padding:1.3rem max(1.2rem,calc((100vw - 1200px)/2))}header h1{font-size:1.65rem;margin:0 0 .2rem}header p{margin:0;color:var(--muted)}main{max-width:1200px;margin:1.2rem auto;padding:0 1.2rem;display:grid;grid-template-columns:minmax(250px, .85fr) minmax(0,2fr);gap:1.2rem}.panel{background:#fff;border:1px solid var(--line);border-radius:14px;padding:1rem;min-width:0}.wide{grid-column:1/-1}h2{font-size:1.1rem;margin:0 0 .8rem}h3{font-size:1rem;margin:.2rem 0}.search{width:100%;font:inherit;padding:.75rem .85rem;border:1px solid #aebdb3;border-radius:9px}.muted{color:var(--muted);font-size:.9rem}.doc-list,.search-results,.bookmark-list{display:grid;gap:.5rem;margin-top:.8rem}.doc-button,.result-button{appearance:none;text-align:left;background:#fff;color:var(--ink);border:1px solid var(--line);border-radius:9px;padding:.7rem;cursor:pointer;font:inherit}.doc-button:hover,.result-button:hover,.doc-button[aria-current=true]{border-color:var(--green);background:var(--soft)}.doc-meta{color:var(--muted);font-size:.82rem}.passage{padding:1rem 0;border-top:1px solid var(--line);scroll-margin:1rem}.passage p,.answer{white-space:pre-wrap;overflow-wrap:anywhere;margin:.5rem 0}.source-link{display:inline-block;margin:.35rem .6rem .2rem 0;color:var(--green)}.bookmark{border-top:1px solid var(--line);padding:1rem 0}.quote{border-left:3px solid #a9c8b2;padding-left:.8rem;color:#35433b}.external{background:#fff4df;border:1px solid #f0d49e;color:#66490b;padding:.8rem;border-radius:9px}.external a{overflow-wrap:anywhere}.empty{color:var(--muted);padding:.5rem 0}@media(max-width:760px){main{grid-template-columns:1fr}.wide{grid-column:auto}}
"""

_JS = r"""
(()=>{const data=window.OFFLINE_LIBRARY;const $=s=>document.querySelector(s);const esc=value=>String(value??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));const docs=data.documents||[];const passages=new Map();for(const doc of docs)for(const passage of doc.passages||[])passages.set(String(passage.id),{doc,passage});const reader=$('#document-reader');function showDocument(id,passageId){const doc=docs.find(item=>String(item.id)===String(id));if(!doc)return;document.querySelectorAll('.doc-button').forEach(button=>button.setAttribute('aria-current',button.dataset.id===String(id)?'true':'false'));const paragraphs=(doc.passages||[]).map(p=>`<article class="passage" id="passage-${esc(p.id)}"><h3>${esc(p.location||`段落 ${p.id}`)}${p.page?` · 第 ${esc(p.page)} 页`:''}</h3><p>${esc(p.content)}</p></article>`).join('')||'<p class="empty">此文档没有可显示的已索引正文。</p>';const source=doc.file_url?`<a class="source-link" href="${esc(doc.file_url)}" target="_blank" rel="noopener">打开原始文件</a>`:'';reader.innerHTML=`<h2>${esc(doc.title)}</h2><div class="doc-meta">${esc(doc.file_type||'文档')}${doc.page_count?` · 共 ${esc(doc.page_count)} 页`:''}</div>${source}${paragraphs}`;if(passageId){const target=document.getElementById(`passage-${passageId}`);if(target){target.scrollIntoView({block:'center'});target.style.background='#fff8dc';setTimeout(()=>target.style.background='',1800)}}}function renderDocs(){const list=$('#document-list');list.innerHTML=docs.map(doc=>`<button class="doc-button" data-id="${esc(doc.id)}"><strong>${esc(doc.title)}</strong><div class="doc-meta">${esc(doc.file_type||'文档')} · ${(doc.passages||[]).length} 段</div></button>`).join('')||'<p class="empty">此知识库没有文档。</p>';list.querySelectorAll('button').forEach(button=>button.addEventListener('click',()=>showDocument(button.dataset.id)))}function renderSearch(){const query=$('#offline-search').value.trim().toLocaleLowerCase();const output=$('#search-results');if(!query){output.innerHTML='<p class="empty">输入关键词搜索文档全文。</p>';return}const found=[];for(const doc of docs){for(const p of doc.passages||[]){const text=String(p.content||'');const at=text.toLocaleLowerCase().indexOf(query);if(at<0&&!doc.title.toLocaleLowerCase().includes(query))continue;const start=Math.max(0,at<0?0:at-70);const end=Math.min(text.length,at<0?180:at+query.length+110);found.push({doc,p,snippet:(start?'…':'')+text.slice(start,end)+(end<text.length?'…':'')});}}output.innerHTML=found.length?found.slice(0,100).map(item=>`<button class="result-button" data-doc="${esc(item.doc.id)}" data-passage="${esc(item.p.id)}"><strong>${esc(item.doc.title)}</strong><div class="doc-meta">${esc(item.p.location||'文档')} ${item.p.page?`· 第 ${esc(item.p.page)} 页`:''}</div><div>${esc(item.snippet)}</div></button>`).join(''):'<p class="empty">没有找到匹配内容。</p>';output.querySelectorAll('button').forEach(button=>button.addEventListener('click',()=>showDocument(button.dataset.doc,button.dataset.passage)))}function renderBookmarks(){const list=$('#bookmark-list');list.innerHTML=(data.bookmarks||[]).map(bookmark=>{const sources=(bookmark.sources||[]).map((source,index)=>{const match=source.offline_passage_id?passages.get(String(source.offline_passage_id)):null;const location=source.location||match?.passage.location||'';const page=source.page||match?.passage.page;const link=match?`<button class="result-button" data-doc="${esc(match.doc.id)}" data-passage="${esc(match.passage.id)}">查看原文${page?` · 第 ${esc(page)} 页`:''} ${esc(location)}</button>`:source.url?`<a class="source-link" href="${esc(source.url)}" target="_blank" rel="noopener">原文链接（需要联网）</a>`:'';const excerpt=source.content||source.excerpt||match?.passage.content||'';return `<div class="quote"><strong>[${index+1}] ${esc(source.title||source.document||'引用来源')}</strong><div class="doc-meta">${esc(location)}${page?` · 第 ${esc(page)} 页`:''}</div><p>${esc(excerpt)}</p>${link}</div>`}).join('');return `<article class="bookmark"><h3>${esc(bookmark.question||'已保存问答')}</h3>${bookmark.topic?`<div class="doc-meta">主题：${esc(bookmark.topic)}</div>`:''}<p class="answer">${esc(bookmark.answer)}</p>${bookmark.note?`<p class="quote">${esc(bookmark.note)}</p>`:''}${sources||'<p class="empty">此问答没有保存引用来源。</p>'}</article>`}).join('')||'<p class="empty">此知识库没有已保存问答。</p>';list.querySelectorAll('button[data-doc]').forEach(button=>button.addEventListener('click',()=>showDocument(button.dataset.doc,button.dataset.passage)))}function renderExternal(){const links=data.external_links||[];$('#offline-external-links').innerHTML=links.length?`<div class="external"><strong>以下 ${links.length} 个外部链接需要联网，离线时无法访问。</strong><ul>${links.map(link=>`<li><a href="${esc(link)}" target="_blank" rel="noopener">${esc(link)}</a></li>`).join('')}</ul></div>`:'<p class="empty">没有需要联网的外部链接。</p>'}$('#offline-search').addEventListener('input',renderSearch);renderDocs();renderBookmarks();renderExternal();renderSearch();if(docs.length)showDocument(docs[0].id)})();
"""


def _json_for_script(value: object) -> str:
    """避免内嵌数据中的字符结束 script 元素。"""
    return json.dumps(value, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")


def _safe_filename(value: str) -> str:
    name = re.sub(r"[^\w.-]+", "_", Path(value).name, flags=re.UNICODE).strip("._")
    return name or "文档"


def _external_url(value: object) -> str | None:
    url = str(value or "").strip()
    return url if urlsplit(url).scheme.lower() in {"http", "https", "mailto"} else None


def _passage_data(passage: Passage) -> dict[str, Any]:
    return {
        "id": passage.id,
        "content": passage.content,
        "location": passage.location,
        "page": passage.page,
        "region": passage.region,
    }


def preview_offline_bundle(collection: Collection) -> dict[str, Any]:
    """汇总导出将包含的文档、已保存问答和离线不可用链接。"""
    documents: list[dict[str, Any]] = []
    for document in collection.documents():
        path = Path(str(document["path"])).expanduser()
        passages = collection.document_passages(int(document["id"]))
        documents.append({
            "id": document["id"],
            "title": document["title"],
            "file_type": document["file_type"],
            "source_name": path.name,
            "source_available": path.is_file(),
            "modified_at": document.get("modified_at", ""),
            "page_count": document.get("page_count"),
            "passages": [_passage_data(passage) for passage in passages],
        })

    bookmarks = list_bookmarks(collection)
    known_passages = {
        str(passage["id"]): document
        for document in documents
        for passage in document["passages"]
    }
    external_links: list[str] = []
    for bookmark in bookmarks:
        for source in bookmark.get("sources", []):
            if not isinstance(source, dict):
                continue
            url = _external_url(source.get("url"))
            if url and url not in external_links:
                external_links.append(url)

    return {
        "collection": collection.collection_name,
        "title": collection.collection_name,
        "documents": documents,
        "bookmarks": bookmarks,
        "external_links": external_links,
        "document_count": len(documents),
        "bookmark_count": len(bookmarks),
        "passage_count": len(known_passages),
    }


def _site_data(
    collection: Collection, preview: dict[str, Any], output: Path
) -> tuple[dict[str, Any], list[Path]]:
    content = dict(preview)
    title = str(content.get("title") or collection.collection_name)
    created_files: list[Path] = []
    output.mkdir(parents=True, exist_ok=True)
    document_dir = output / "documents"
    document_dir.mkdir(exist_ok=True)

    for document in content["documents"]:
        original = Path(str(collection.document(int(document["id"]))["path"])).expanduser()
        relative_name = f"{document['id']}-{_safe_filename(document['source_name'])}"
        if original.is_file():
            destination = document_dir / relative_name
            if original.resolve() != destination.resolve():
                shutil.copy2(original, destination)
            document["file_url"] = f"documents/{relative_name}"
            created_files.append(destination)
        else:
            document["file_url"] = ""

    passage_map = {
        str(passage["id"]): (document, passage)
        for document in content["documents"]
        for passage in document["passages"]
    }
    external_links = list(content["external_links"])
    for bookmark in content["bookmarks"]:
        sources = bookmark.get("sources", [])
        for source in sources:
            if not isinstance(source, dict):
                continue
            source_id = source.get("id")
            match = passage_map.get(str(source_id)) if source_id is not None else None
            if match:
                source["offline_passage_id"] = match[1]["id"]
                source["online_url"] = source.get("url", "")
                source["url"] = f"#passage-{match[1]['id']}"
            else:
                remote_url = _external_url(source.get("url"))
                if remote_url:
                    source["external_url"] = remote_url
                    source["url"] = remote_url
                    if remote_url not in external_links:
                        external_links.append(remote_url)
                else:
                    source["url"] = ""
        bookmark["sources"] = sources
    content["external_links"] = external_links
    content["title"] = title

    css_path = output / "assets" / "offline.css"
    js_path = output / "assets" / "offline.js"
    data_path = output / "data" / "library.json"
    for path in (css_path, js_path, data_path):
        path.parent.mkdir(parents=True, exist_ok=True)
    css_path.write_text(_CSS.strip() + "\n", encoding="utf-8")
    js_path.write_text(_JS.strip() + "\n", encoding="utf-8")
    data_path.write_text(json.dumps(content, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    created_files.extend((css_path, js_path, data_path))
    index_path = output / "index.html"
    safe_title = html.escape(title)
    page = f"""<!doctype html>
<html lang="zh-CN">
<head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{safe_title} · 离线阅读</title><link rel="stylesheet" href="assets/offline.css"></head>
<body><header><h1>{safe_title}</h1><p>离线知识库阅读站点 · {content['document_count']} 份文档 · {content['bookmark_count']} 条已保存问答</p></header>
<main><section class="panel"><h2>搜索全文</h2><label for="offline-search" class="muted">输入关键词搜索文档全文</label><input id="offline-search" class="search" type="search" autocomplete="off" placeholder="搜索文档内容"><div id="search-results" class="search-results"></div></section>
<section class="panel"><h2>文档目录</h2><div id="document-list" class="doc-list"></div></section><section class="panel wide"><div id="document-reader"><p class="empty">选择文档以阅读原文。</p></div></section>
<section class="panel wide"><h2>已保存问答与引用</h2><div id="bookmark-list" class="bookmark-list"></div></section><section class="panel wide"><h2>需要联网的外部链接</h2><div id="offline-external-links"></div></section></main>
<script>window.OFFLINE_LIBRARY={_json_for_script(content)};</script><script src="assets/offline.js"></script></body></html>
"""
    index_path.write_text(page, encoding="utf-8")
    created_files.append(index_path)
    return content, created_files


def export_offline_bundle(
    collection: Collection,
    output: str | Path,
    *,
    title: str | None = None,
    archive: str | Path | None = None,
) -> dict[str, Any]:
    """写出可直接打开的静态站点，并生成只包含本次内容的 ZIP 包。"""
    output_path = Path(output).expanduser().resolve()
    preview = preview_offline_bundle(collection)
    if title and title.strip():
        preview["title"] = title.strip()
    content, files = _site_data(collection, preview, output_path)
    archive_path = (
        Path(archive).expanduser().resolve()
        if archive is not None
        else output_path.with_suffix(".zip")
    )
    if archive_path == output_path / "index.html":
        raise ValueError("压缩包路径不能与站点入口文件相同。")
    archive_path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(archive_path, "w", compression=zipfile.ZIP_DEFLATED) as package:
        for path in files:
            package.write(path, path.relative_to(output_path).as_posix())

    return {
        **content,
        "entrypoint": str(output_path / "index.html"),
        "archive": str(archive_path),
        "output": str(output_path),
    }
