from copy import deepcopy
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


def test_answer_export_includes_source_filename_page_and_matching_excerpt():
    markdown = render_answer_markdown({
        "question": "手册哪页介绍浇水？",
        "answer": "手册在第三页介绍浇水。[7]",
        "sources": [
            {
                "citation_number": 3,
                "file": "C:\\manuals\\unrelated.pdf",
                "page": 1,
                "excerpt": "不相关片段",
            },
            {
                "citation_number": 7,
                "file": "C:\\manuals\\garden-guide.pdf",
                "location": "浇水章节",
                "page": 3,
                "excerpt": "清晨浇水并保持叶片干燥。",
            },
        ],
    })

    assert "[7] **garden-guide.pdf** — 浇水章节 · 第 3 页" in markdown
    assert "> 清晨浇水并保持叶片干燥。" in markdown
    assert "unrelated.pdf" not in markdown
    assert "不相关片段" not in markdown


def test_answer_export_does_not_attach_sources_for_unmatched_citation_numbers():
    markdown = render_answer_markdown({
        "question": "保修期是多久？",
        "answer": "回答引用了不存在的来源编号。[9]",
        "sources": [{"citation_number": 2, "title": "未匹配资料", "excerpt": "无关内容"}],
    })

    assert "本条回答未附原文出处。" in markdown
    assert "未匹配资料" not in markdown
    assert "无关内容" not in markdown


def test_answer_export_explicitly_reports_when_no_sources_are_attached():
    markdown = render_answer_markdown({
        "question": "资料是否说明了保修期限？",
        "answer": "目前资料中没有找到相关信息。",
        "sources": [],
    })

    assert "目前资料中没有找到相关信息。" in markdown
    assert "## 原文摘录与出处\n\n本条回答未附原文出处。" in markdown
    assert "[1]" not in markdown


def test_answer_preview_and_export_match_when_no_sources_are_attached(tmp_path):
    client = TestClient(create_app(tmp_path / "collection.sqlite3"))
    payload = {
        "question": "资料是否说明了保修期限？",
        "answer": "目前资料中没有找到相关信息。",
        "sources": [],
    }

    preview_response = client.post("/api/answer-preview", json=payload)
    preview_response.raise_for_status()
    preview_markdown = preview_response.json()["markdown"]

    export_response = client.post("/api/answer-export", json=payload)
    export_response.raise_for_status()
    export_markdown = export_response.content.decode("utf-8")

    assert preview_markdown == export_markdown
    assert "本条回答未附原文出处。" in preview_markdown
    assert "[1]" not in preview_markdown


def test_answer_without_retrieval_results_exports_without_citations(tmp_path):
    client = TestClient(create_app(tmp_path / "collection.sqlite3"))
    answer_response = client.post(
        "/api/ask", json={"question": "How do I renew a moonstone permit?"}
    )
    answer_response.raise_for_status()
    answer = answer_response.json()
    assert answer["sources"] == []

    payload = {"question": "How do I renew a moonstone permit?", **answer}
    preview_response = client.post("/api/answer-preview", json=payload)
    preview_response.raise_for_status()
    export_response = client.post("/api/answer-export", json=payload)
    export_response.raise_for_status()

    markdown = export_response.content.decode("utf-8")
    assert markdown == preview_response.json()["markdown"]
    assert "本条回答未附原文出处。" in markdown
    assert "[1]" not in markdown


def test_answer_export_does_not_mutate_session_or_sources():
    session = {
        "question": "Which schedule applies?",
        "answer": "Use the Friday schedule. [1]",
        "sources": [
            {
                "citation_number": 1,
                "title": "<Orchard guide>",
                "url": "/source/1",
                "excerpt": "Water on Friday mornings.",
            }
        ],
    }
    original_session = deepcopy(session)

    markdown = render_answer_markdown(session, base_url="http://testserver/")

    assert "http://testserver/source/1" in markdown
    assert session == original_session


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
        return "The original schedule set watering for Friday mornings."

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
