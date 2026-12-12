from html import escape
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
    assert urljoin(str(client.base_url), payload["sources"][0]["url"]) == source["url"]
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
        "answer": "正文 <script>alert(1)</script> [3]",
        "collection": "植物 & 养护",
        "mode": "llm",
        "sources": [
            {"citation_number": 3, "title": "<危险来源>", "excerpt": "<b>摘录</b>",
             "url": "javascript:alert(1)", "location": "第 3 行"},
            {"citation_number": 7, "title": "另一份资料", "excerpt": "完整保留未引用资料",
             "url": "/source/32?collection=plants", "location": "第 7 行"},
        ],
    }, base_url="http://workbench.test")
    assert "<img src=x" not in page and "<script>alert(1)</script>" not in page
    assert "&lt;img src=x onerror=alert(1)&gt;" in page
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in page
    assert "&lt;b&gt;摘录&lt;/b&gt;" in page
    assert "javascript:alert(1)" not in page
    assert "完整保留未引用资料" in page
    assert "http://workbench.test/source/32?collection=plants" in page
    assert 'href="#source-3"' in page
    assert 'id="source-3"' in page and 'id="source-7"' in page
    assert page.index("&lt;危险来源&gt;") < page.index("另一份资料")
