import hashlib
from urllib.parse import parse_qs, urlsplit

import pytest
from fastapi.testclient import TestClient

from local_rag.answer import GenerationConfig
from local_rag.web import create_app
from rag_workbench.answer_export import render_answer_markdown


@pytest.mark.parametrize("collection", ["default", "园艺资料"])
def test_answer_export_downloads_reading_note_with_openable_source(tmp_path, collection):
    client = TestClient(create_app(tmp_path / "collection.sqlite3"))
    if collection != "default":
        client.post("/api/collections", json={"name": collection}).raise_for_status()

    excerpt = (
        "Water tomato plants before sunrise to reduce evaporation. "
        + "Water slowly around the root zone and keep the foliage dry. " * 9
        + "Finish by checking that moisture reaches the lower roots."
    )
    client.post(
        f"/api/upload?filename=watering.md&collection={collection}&ocr=false",
        content=f"# Garden care\n\n{excerpt}\n".encode("utf-8"),
        headers={"Content-Type": "text/markdown; charset=utf-8"},
    ).raise_for_status()
    question = "When should I water tomato plants?"
    answer_response = client.post(
        "/api/ask", json={"question": question, "collection": collection}
    )
    answer_response.raise_for_status()
    answer = answer_response.json()
    assert len(answer["sources"][0]["excerpt"]) < len(excerpt)
    assert answer["sources"][0]["content_sha256"] == hashlib.sha256(
        excerpt.encode("utf-8")
    ).hexdigest()
    preview_response = client.post(
        "/api/answer-preview",
        json={"question": question, "collection": collection, **answer},
    )
    preview_response.raise_for_status()
    preview_markdown = preview_response.json()["markdown"]

    response = client.post(
        "/api/answer-export",
        json={"question": question, "collection": collection, **answer},
    )
    response.raise_for_status()
    assert response.headers["content-disposition"].endswith('filename="answer-note.md"')
    markdown = response.content.decode("utf-8")
    assert question in markdown
    assert f"**知识库空间：** {collection}" in markdown
    assert f"> {excerpt}" in markdown
    assert "watering.md" in markdown

    source_url = next(
        line.split("](<", 1)[1].split(">)", 1)[0]
        for line in markdown.splitlines()
        if "watering.md](<" in line
    )
    parsed = urlsplit(source_url)
    assert parsed.scheme == "http"
    assert parse_qs(parsed.query)["collection"] == [collection]
    assert answer["answer"] in markdown.replace(f"](<{source_url}>)", "]")
    assert answer["answer"] in preview_markdown.replace(f"](<{source_url}>)", "]")
    assert f"> {excerpt}" in preview_markdown
    location = answer["sources"][0]["location"]
    assert location
    assert location in preview_markdown
    source_page = client.get(source_url)
    source_page.raise_for_status()
    assert excerpt in source_page.text
    assert "watering.md" in source_page.text

    client.post("/api/collections", json={"name": "其他资料"}).raise_for_status()
    assert client.get(parsed.path, params={"collection": "其他资料"}).status_code == 404

    # A stale answer must not point to replacement content if passage IDs are reused.
    updated_excerpt = "Updated policy: refunds are available for 14 days."
    client.post(
        f"/api/upload?filename=watering.md&collection={collection}&ocr=false",
        content=f"# Updated garden care\n\n{updated_excerpt}\n".encode("utf-8"),
        headers={"Content-Type": "text/markdown; charset=utf-8"},
    ).raise_for_status()
    stale_export = client.post(
        "/api/answer-export",
        json={"question": question, "collection": collection, **answer},
    )
    assert stale_export.status_code == 400
    assert "回答出处已过期" in stale_export.json()["detail"]
    stale_preview = client.post(
        "/api/answer-preview",
        json={"question": question, "collection": collection, **answer},
    )
    assert stale_preview.status_code == 400
    assert "回答出处已过期" in stale_preview.json()["detail"]
    for source in answer["sources"]:
        source.pop("content_sha256", None)
    legacy_stale_export = client.post(
        "/api/answer-export",
        json={"question": question, "collection": collection, **answer},
    )
    assert legacy_stale_export.status_code == 400
    assert "回答出处已过期" in legacy_stale_export.json()["detail"]


def test_legacy_answer_export_preserves_citation_number_and_excerpt():
    markdown = render_answer_markdown({
        "question": "何时浇水？",
        "answer": "日出前浇水。[2]",
        "collection": "<园艺> &copy;",
        "sources": [
            {"title": "未引用资料", "url": "/source/1", "excerpt": "无关内容"},
            {"title": "浇水 <说明> &copy;", "url": "/source/2", "excerpt": "日出前浇水。\n保持叶片干燥。"},
        ],
    })
    assert "**知识库空间：** &lt;园艺&gt; &amp;copy;" in markdown
    assert "日出前浇水。[2](</source/2>)" in markdown
    assert "[2] [浇水 &lt;说明&gt; &amp;copy;](</source/2>)" in markdown
    assert "> 日出前浇水。\n> 保持叶片干燥。" in markdown
    assert "未引用资料" not in markdown


def test_answer_export_matches_explicit_citation_numbers_and_keeps_file_location():
    markdown = render_answer_markdown({
        "question": "查看哪份指南？",
        "answer": "请查看浇水指南。[4]",
        "sources": [
            {
                "citation_number": 9,
                "file": "archive/unrelated.md",
                "url": "/source/unrelated",
                "location": "标题：无关内容",
                "excerpt": "不应导出的内容",
            },
            {
                "citation_number": 4,
                "file": "manuals/garden-guide.pdf",
                "url": "/source/garden-guide",
                "location": "标题：浇水 · 第 2 页",
                "excerpt": "沿根区缓慢浇水。",
            },
        ],
    })

    assert "请查看浇水指南。[4](</source/garden-guide>)" in markdown
    assert "[4] [garden-guide.pdf](</source/garden-guide>) — 标题：浇水 · 第 2 页" in markdown
    assert "> 沿根区缓慢浇水。" in markdown
    assert "unrelated.md" not in markdown
    assert "不应导出的内容" not in markdown


def test_answer_export_with_no_citations_states_that_no_sources_are_attached():
    markdown = render_answer_markdown({
        "question": "结论是什么？",
        "answer": "当前回答没有引用编号。",
        "sources": [
            {"title": "未引用指南", "excerpt": "不应导出的原文。"},
        ],
    })

    assert "本条回答未附原文出处。" in markdown
    assert "未引用指南" not in markdown
    assert "不应导出的原文。" not in markdown


def test_answer_export_routes_ignore_uncited_stale_sources_without_regenerating(
    tmp_path, monkeypatch
):
    client = TestClient(create_app(tmp_path / "collection.sqlite3"))
    excerpt = "Water tomato plants before sunrise."
    client.post(
        "/api/upload?filename=garden.md&collection=default&ocr=false",
        content=f"# Garden care\n\n{excerpt}\n".encode("utf-8"),
        headers={"Content-Type": "text/markdown; charset=utf-8"},
    ).raise_for_status()
    search = client.get("/api/search", params={"q": "tomato plants"})
    search.raise_for_status()
    source = search.json()["results"][0]
    cited_source = {**source, "citation_number": 1}
    uncited_stale_source = {
        **source,
        "citation_number": 2,
        "content_sha256": "0" * 64,
    }
    payload = {
        "question": "When should I water tomato plants?",
        "collection": "default",
        "answer": "Water before sunrise.[1]",
        "mode": "generative",
        "sources": [cited_source, uncited_stale_source],
    }

    def unexpected_generation_request(*_args, **_kwargs):
        pytest.fail("Answer exports must use the supplied answer without regeneration")

    monkeypatch.setattr(
        "local_rag.answer._generation_request", unexpected_generation_request
    )

    preview = client.post("/api/answer-preview", json=payload)
    preview.raise_for_status()
    preview_markdown = preview.json()["markdown"]

    download = client.post("/api/answer-export", json=payload)
    download.raise_for_status()
    downloaded_markdown = download.content.decode("utf-8")

    assert "Water before sunrise.[1](<http://testserver/source/" in preview_markdown
    assert "garden.md" in preview_markdown
    assert "Water before sunrise.[1](<http://testserver/source/" in downloaded_markdown
    assert "garden.md" in downloaded_markdown
    assert "uncited" not in preview_markdown
    assert "uncited" not in downloaded_markdown


def test_answer_hash_uses_original_passage_when_document_changes_during_generation(
    tmp_path, monkeypatch
):
    client = TestClient(create_app(tmp_path / "collection.sqlite3"))
    collection = "default"
    original = "The original orchard schedule sets watering for Friday mornings."
    updated = "The revised orchard schedule sets watering for Monday evenings."
    upload_url = "/api/upload?filename=schedule.md&collection=default&ocr=false"
    headers = {"Content-Type": "text/markdown; charset=utf-8"}
    client.post(upload_url, content=f"# Schedule\n\n{original}\n".encode(), headers=headers).raise_for_status()

    monkeypatch.setattr(
        "local_rag.answer.generation_config",
        lambda: GenerationConfig("http://generation.test", "test", None),
    )

    def update_document_during_generation(_config, _question, passages):
        assert passages[0].content == original
        client.post(
            upload_url,
            content=f"# Revised schedule\n\n{updated}\n".encode(),
            headers=headers,
        ).raise_for_status()
        return "The original schedule set watering for Friday mornings.[1]"

    monkeypatch.setattr(
        "local_rag.answer._generation_request", update_document_during_generation
    )
    question = "When does the original orchard schedule set watering?"
    answer_response = client.post(
        "/api/ask", json={"question": question, "collection": collection}
    )
    answer_response.raise_for_status()
    answer = answer_response.json()
    assert answer["sources"][0]["content_sha256"] == hashlib.sha256(
        original.encode("utf-8")
    ).hexdigest()
    stale_export = client.post(
        "/api/answer-export",
        json={"question": question, "collection": collection, **answer},
    )
    assert stale_export.status_code == 400
    assert "回答出处已过期" in stale_export.json()["detail"]


def test_extractive_answer_keeps_literal_bracketed_text_and_all_sources():
    markdown = render_answer_markdown({
        "question": "文档中的编号是什么？",
        "answer": "文档中把这项写成 [1]。",
        "mode": "extractive",
        "sources": [
            {"title": "第一份资料", "url": "/source/1", "excerpt": "第一项内容"},
            {"title": "第二份资料", "url": "/source/2", "excerpt": "第二项内容"},
        ],
    })
    assert "文档中把这项写成 [1]。" in markdown
    assert "第一份资料" in markdown and "第二份资料" in markdown
    assert "> 第一项内容" in markdown and "> 第二项内容" in markdown
