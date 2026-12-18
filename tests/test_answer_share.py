from html import escape, unescape
import re
from urllib.parse import parse_qs, urljoin, urlsplit

import pytest
from fastapi.testclient import TestClient

from local_rag.web import create_app
from rag_workbench.answer_share import render_share_html


@pytest.fixture
def answered_collection(tmp_path, monkeypatch):
    for name in (
        "LOCAL_RAG_BASE_URL", "LOCAL_RAG_MODEL", "LOCAL_RAG_API_KEY",
        "OPENAI_BASE_URL", "OPENAI_API_BASE", "OPENAI_MODEL", "OPENAI_API_KEY",
    ):
        monkeypatch.delenv(name, raising=False)
    database = tmp_path / "collection.sqlite3"
    collection = "植物养护"
    excerpt = "柠檬树应在土壤表层变干后浇水，并避免积水。"
    with TestClient(create_app(database)) as client:
        client.post("/api/collections", json={"name": collection}).raise_for_status()
        client.post(
            f"/api/upload?filename=养护指南.md&collection={collection}&ocr=false",
            content=f"# 柠檬树养护\n\n{excerpt}\n".encode(),
            headers={"Content-Type": "text/markdown; charset=utf-8"},
        ).raise_for_status()
        question = "柠檬树何时浇水？"
        response = client.post(
            "/api/ask", json={"question": question, "collection": collection}
        )
        response.raise_for_status()
        answer = response.json()
        assert answer["sources"] and excerpt in answer["answer"]
        yield client, database, {"question": question, "collection": collection, **answer}, excerpt


def test_share_preview_publish_download_restart_and_revoke(answered_collection):
    client, database, payload, excerpt = answered_collection
    preview = client.post("/api/answer-shares/preview", json=payload)
    preview.raise_for_status()
    assert excerpt in preview.json()["html"]
    assert client.post("/api/answer-shares/status", json=payload).json() == {"share": None}

    response = client.post("/api/answer-shares", json=payload)
    response.raise_for_status()
    share = response.json()["share"]
    assert client.post("/api/answer-shares", json=payload).json()["share"]["token"] == share["token"]
    page = client.get(share["url"])
    page.raise_for_status()
    for value in (payload["question"], payload["answer"], payload["collection"], excerpt):
        assert escape(value) in page.text
    source = share["sources"][0]
    assert escape(source["title"]) in page.text
    assert escape(source["location"]) in page.text
    parsed = urlsplit(source["url"])
    assert parsed.scheme == "http"
    assert parse_qs(parsed.query)["collection"] == [payload["collection"]]
    assert escape(source["url"], quote=True) in page.text
    original = client.get(source["url"])
    original.raise_for_status()
    assert excerpt in original.text
    download = client.get(share["download_url"])
    download.raise_for_status()
    assert "attachment;" in download.headers["content-disposition"]
    assert download.headers["content-type"].startswith("text/html")
    assert download.text == page.text
    assert "打印" in page.text and "保存 HTML" in page.text

    with TestClient(create_app(database)) as restarted:
        assert restarted.get(share["url"]).status_code == 200
        assert restarted.post("/api/answer-shares/status", json=payload).json()["share"]["token"] == share["token"]
        revoke_url = f"/api/answer-shares/{share['token']}"
        assert restarted.delete(revoke_url).status_code == 404
        revoked = restarted.delete(revoke_url, params={"collection": payload["collection"]})
        revoked.raise_for_status()
        assert revoked.json() == {"deleted": share["token"]}
        assert restarted.get(share["url"]).status_code == 404
        assert restarted.get(share["download_url"]).status_code == 404
        assert restarted.post("/api/answer-shares/status", json=payload).json() == {"share": None}
    with TestClient(create_app(database)) as restarted:
        assert restarted.get(share["url"]).status_code == 404
        legacy_sources = [dict(source) for source in payload["sources"]]
        for source in legacy_sources:
            source.pop("content_sha256", None)
        legacy_payload = {**payload, "sources": legacy_sources}
        regenerated = restarted.post("/api/answer-shares", json=legacy_payload)
        regenerated.raise_for_status()
        new_token = regenerated.json()["share"]["token"]
        assert new_token != share["token"]
        assert restarted.post("/api/answer-shares/status", json=legacy_payload).json()["share"]["token"] == new_token


def test_stale_answer_is_rejected_and_published_excerpt_is_preserved(answered_collection):
    client, _database, payload, excerpt = answered_collection
    published = client.post("/api/answer-shares", json=payload)
    published.raise_for_status()
    share = published.json()["share"]
    client.post(
        f"/api/upload?filename=养护指南.md&collection={payload['collection']}&ocr=false",
        content=f"# 柠檬树养护\n\n{excerpt}雨天应暂停追肥。\n".encode(),
        headers={"Content-Type": "text/markdown; charset=utf-8"},
    ).raise_for_status()
    for endpoint in ("/api/answer-shares/preview", "/api/answer-shares"):
        response = client.post(endpoint, json=payload)
        assert response.status_code == 400
        assert "回答出处已过期" in response.json()["detail"]
    snapshot = client.get(share["url"])
    snapshot.raise_for_status()
    assert excerpt in snapshot.text
    assert "雨天应暂停追肥。" not in snapshot.text
    original = client.get(share["sources"][0]["url"])
    assert original.status_code == 410
    assert "原文已更新" in original.text
    return_href = _anchor_href(original.text, "返回分享回答")
    assert return_href
    assert urljoin(share["sources"][0]["url"], return_href) == f"{share['url']}#source-1"
    current_answer = client.post(
        "/api/ask", json={"question": payload["question"], "collection": payload["collection"]}
    )
    current_answer.raise_for_status()
    current_payload = {**payload, **current_answer.json()}
    assert current_payload["answer"] == payload["answer"]
    assert client.post("/api/answer-shares/status", json=current_payload).json() == {"share": None}
    new_share = client.post("/api/answer-shares", json=current_payload)
    new_share.raise_for_status()
    assert new_share.json()["share"]["token"] != share["token"]
    status = client.post("/api/answer-shares/status", json=payload)
    status.raise_for_status()
    assert status.json()["share"]["token"] == share["token"]
    client.delete(
        f"/api/answer-shares/{share['token']}", params={"collection": payload["collection"]}
    ).raise_for_status()
    assert client.get(share["url"]).status_code == 404


def test_share_html_escapes_content_and_preserves_citation_numbers():
    page = render_share_html({
        "question": "<img src=x onerror=alert(1)>",
        "answer": "正文 <script>alert(1)</script> [3] 然后 [7]",
        "collection": "植物 & 养护",
        "mode": "llm",
        "sources": [
            {"citation_number": 7, "title": "另一份资料", "excerpt": "完整保留未引用资料",
             "url": "/source/32?collection=plants", "location": "第 7 行"},
            {"citation_number": 3, "title": "<危险来源>", "excerpt": "<b>摘录</b>",
             "url": "javascript:alert(1)", "location": "第 3 行"},
        ],
    }, base_url="http://workbench.test")
    assert "<img src=x" not in page and "<script>alert(1)</script>" not in page
    assert "&lt;img src=x onerror=alert(1)&gt;" in page
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in page
    assert "&lt;b&gt;摘录&lt;/b&gt;" in page
    assert "javascript:alert(1)" not in page
    assert "完整保留未引用资料" in page
    assert "http://workbench.test/source/32?collection=plants" in page
    assert 'href="#source-3">[3]</a>' in page
    assert 'href="#source-7">[7]</a>' in page
    assert '<article class="source" id="source-3"><h3>[3] &lt;危险来源&gt;' in page
    assert '<article class="source" id="source-7"><h3>[7] 另一份资料' in page
    assert page.index("另一份资料") < page.index("&lt;危险来源&gt;")


def test_extractive_share_html_links_citations_to_source_cards():
    page = render_share_html({
        "question": "退货运费由谁承担？",
        "answer": "质量问题退货由商家承担退货运费 [1]；未拆封商品可在 30 天内退款 [2]。",
        "mode": "extractive",
        "sources": [
            {"citation_number": 1, "title": "售后规则", "excerpt": "质量问题退货由商家承担退货运费。"},
            {"citation_number": 2, "title": "退款规则", "excerpt": "未拆封商品购买后 30 天内可以申请退款。"},
        ],
    })
    assert 'href="#source-1">[1]</a>' in page
    assert 'href="#source-2">[2]</a>' in page


@pytest.mark.parametrize("numbers", [(1, 2), (7, 3), ()])
def test_extractive_share_adds_source_navigation_without_changing_answer(numbers):
    answer = "质量问题退货由商家承担退货运费。未拆封商品可在 30 天内退款。"
    page = render_share_html({
        "answer": answer,
        "mode": "extractive",
        "sources": [{"citation_number": number, "title": f"规则 {number}"} for number in numbers],
    })
    assert f'<div class="answer">{answer}</div>' in page
    assert ('aria-label="回答引用来源"' in page) == bool(numbers)
    for number in numbers:
        assert f'href="#source-{number}">[{number}]</a>' in page


def test_real_extractive_share_preserves_legacy_links_and_adds_precise_navigation(answered_collection):
    client, _database, payload, _excerpt = answered_collection
    assert payload["mode"] == "extractive"
    assert not re.search(r"\[\d+\]", payload["answer"])
    legacy_url = urljoin(str(client.base_url), payload["sources"][0]["url"])
    preview = client.post("/api/answer-shares/preview", json=payload)
    preview.raise_for_status()
    assert escape(legacy_url, quote=True) in preview.json()["html"]
    response = client.post("/api/answer-shares", json=payload)
    response.raise_for_status()
    share = response.json()["share"]
    for route in (share["url"], share["download_url"]):
        page = client.get(route)
        page.raise_for_status()
        assert escape(payload["answer"]) in page.text
        assert 'href="#source-1">[1]</a>' in page.text
        card = _source_card(page.text, 1)
        assert f'class="source-link" href="{escape(legacy_url, quote=True)}"' in card
        assert f'class="source-precise-link" href="{escape(share["sources"][0]["url"], quote=True)}"' in card


@pytest.mark.parametrize("field", ["original_url", "precise_url"])
def test_share_html_rejects_unsafe_navigation_urls(field):
    page = render_share_html({
        "answer": "回答",
        "sources": [{"title": "出处", field: "javascript:alert(1)"}],
    })
    assert "javascript:" not in page


def test_share_html_rejects_duplicate_citation_numbers():
    with pytest.raises(ValueError, match="引用编号重复"):
        render_share_html({
            "answer": "正文 [3]",
            "sources": [
                {"citation_number": 3, "title": "第一份资料"},
                {"citation_number": 3, "title": "第二份资料"},
            ],
        })


def _two_citation_share(client, payload):
    collection = payload["collection"]
    second_excerpt = "银杏树修剪应在新芽萌发前进行，并剪除枯枝。"
    client.post(
        f"/api/upload?filename=修剪指南.md&collection={collection}&ocr=false",
        content=f"# 银杏树修剪\n\n{second_excerpt}\n".encode(),
        headers={"Content-Type": "text/markdown; charset=utf-8"},
    ).raise_for_status()
    second_answer = client.post(
        "/api/ask", json={"question": "银杏树何时修剪？", "collection": collection}
    )
    second_answer.raise_for_status()
    second_source = next(
        source for source in second_answer.json()["sources"]
        if source["title"] == "修剪指南.md"
    )
    sources = [payload["sources"][0], second_source]
    numbers = (7, 3)
    selected = []
    for source, number in zip(sources, numbers, strict=True):
        full_excerpt = source["excerpt"]
        marker = "土壤" if number == 7 else "新芽"
        start = full_excerpt.index(marker)
        end = start + len(marker) + 4
        quote = full_excerpt[start:end]
        selected.append({
            **source,
            "citation_number": number,
            "selected_excerpt": quote,
        })
    share_payload = {
        **payload,
        "answer": "先看修剪依据 [3]，再看浇水依据 [7]。",
        "mode": "llm",
        "sources": selected,
    }
    response = client.post("/api/answer-shares", json=share_payload)
    response.raise_for_status()
    return share_payload, response.json()["share"], selected


def _source_card(page, number):
    match = re.search(
        rf'<article class="source" id="source-{number}">.*?</article>',
        page,
        flags=re.DOTALL,
    )
    assert match, f"missing source card {number}"
    return match.group(0)


def _anchor_href(markup, label):
    match = re.search(
        rf'<a\b[^>]*href="([^"]+)"[^>]*>[^<]*{re.escape(label)}[^<]*</a>',
        markup,
    )
    return unescape(match.group(1)) if match else None


def test_share_citations_keep_independent_exact_selections_and_safe_return_links(
    answered_collection,
):
    client, _database, payload, _excerpt = answered_collection
    _share_payload, share, sources = _two_citation_share(client, payload)
    page = client.get(share["url"])
    page.raise_for_status()
    assert 'href="#source-3">[3]</a>' in page.text
    assert 'href="#source-7">[7]</a>' in page.text

    for source in sources:
        number = source["citation_number"]
        quote = source["selected_excerpt"]
        card = _source_card(page.text, number)
        assert escape(quote) in card
        source_url = _anchor_href(card, "打开原文")
        assert source_url
        parsed = urlsplit(source_url)
        query = parse_qs(parsed.query)
        full_excerpt = source["excerpt"]
        start = full_excerpt.index(quote)
        assert query["content_sha256"] == [source["content_sha256"]]
        assert query["selection_start"] == [str(start)]
        assert query["selection_end"] == [str(start + len(quote))]
        assert query["share_token"] == [share["token"]]
        assert query["source_number"] == [str(number)]

        original = client.get(source_url)
        original.raise_for_status()
        assert f"<mark id='selection-highlight'>{escape(quote)}</mark>" in original.text
        return_href = _anchor_href(original.text, "返回分享回答")
        assert return_href
        assert urljoin(source_url, return_href) == f"{share['url']}#source-{number}"

        tampered_query = dict(query)
        tampered_query["source_number"] = ["3" if number == 7 else "7"]
        tampered_query["return_url"] = ["https://attacker.test/steal"]
        tampered_url = parsed._replace(
            query="&".join(
                f"{key}={value}"
                for key, values in tampered_query.items()
                for value in values
            )
        ).geturl()
        tampered = client.get(tampered_url)
        assert "https://attacker.test/steal" not in tampered.text
        assert _anchor_href(tampered.text, "返回分享回答") is None


def test_share_return_link_rejects_partial_selection_parameters(answered_collection):
    client, _database, payload, _excerpt = answered_collection
    response = client.post("/api/answer-shares", json=payload)
    response.raise_for_status()
    share = response.json()["share"]
    page = client.get(share["url"])
    page.raise_for_status()
    source_url = _anchor_href(_source_card(page.text, 1), "打开原文")
    assert source_url
    assert _anchor_href(client.get(source_url).text, "返回分享回答")

    partial_selection = client.get(f"{source_url}&selection_start=0")
    partial_selection.raise_for_status()
    assert _anchor_href(partial_selection.text, "返回分享回答") is None


def test_stale_and_deleted_shared_sources_keep_snapshots_and_return_targets(answered_collection):
    client, _database, payload, excerpt = answered_collection
    _share_payload, share, sources = _two_citation_share(client, payload)
    sources_by_number = {source["citation_number"]: source for source in sources}
    updated_source = sources_by_number[7]
    deleted_source = sources_by_number[3]
    updated_url = _anchor_href(_source_card(client.get(share["url"]).text, 7), "打开原文")
    deleted_url = _anchor_href(_source_card(client.get(share["url"]).text, 3), "打开原文")
    assert updated_url and deleted_url

    client.post(
        f"/api/upload?filename=养护指南.md&collection={payload['collection']}&ocr=false",
        content=f"# 柠檬树养护\n\n{excerpt}雨天应暂停追肥。\n".encode(),
        headers={"Content-Type": "text/markdown; charset=utf-8"},
    ).raise_for_status()
    stale = client.get(updated_url)
    assert stale.status_code == 404
    assert "找不到原文片段" in stale.text
    stale_return = _anchor_href(stale.text, "返回分享回答")
    assert stale_return
    assert urljoin(updated_url, stale_return) == f"{share['url']}#source-7"
    after_update = client.get(share["url"])
    after_update.raise_for_status()
    stale_card = _source_card(after_update.text, 7)
    healthy_card = _source_card(after_update.text, 3)
    assert escape(updated_source["selected_excerpt"]) in stale_card
    assert not _anchor_href(stale_card, "打开原文")
    assert re.search("已更新|已失效|不可用", stale_card)
    assert _anchor_href(healthy_card, "打开原文")
    assert "雨天应暂停追肥。" not in after_update.text

    documents = client.get("/api/documents", params={"collection": payload["collection"]})
    documents.raise_for_status()
    deleted_document = next(
        item for item in documents.json()["documents"]
        if item["title"] == deleted_source["title"]
    )
    removed = client.delete(
        "/api/documents",
        params={"collection": payload["collection"], "path": deleted_document["path"]},
    )
    removed.raise_for_status()
    missing = client.get(deleted_url)
    assert missing.status_code == 404
    missing_return = _anchor_href(missing.text, "返回分享回答")
    assert missing_return
    assert urljoin(deleted_url, missing_return) == f"{share['url']}#source-3"
    final_page = client.get(share["url"])
    final_page.raise_for_status()
    for number in (3, 7):
        card = _source_card(final_page.text, number)
        assert not _anchor_href(card, "打开原文")
        assert re.search("已更新|已失效|不可用", card)
