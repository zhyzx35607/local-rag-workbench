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
    escaped_excerpt = excerpt.replace(".", r"\.")
    assert f"> {escaped_excerpt}" in markdown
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
    assert f"> {escaped_excerpt}" in preview_markdown
    location = answer["sources"][0]["location"]
    assert location
    assert location.replace(":", r"\:") in preview_markdown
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


def test_answer_export_preserves_sparse_citation_numbers_and_filters_unused_sources():
    markdown = render_answer_markdown(
        {
            "question": "应如何浇水？",
            "answer": "清晨浇水。[4] 保持叶片干燥。[2]",
            "mode": "llm",
            "sources": [
                {
                    "citation_number": 4,
                    "title": "清晨浇水指南",
                    "location": "Heading: Timing · line 3",
                    "excerpt": "日出前浇水。",
                    "url": "/source/27?collection=garden",
                },
                {
                    "citation_number": 7,
                    "title": "未引用的肥料说明",
                    "excerpt": "UNUSED_SOURCE_CONTENT",
                    "url": "/source/28?collection=garden",
                },
                {
                    "citation_number": 2,
                    "title": "叶片养护指南",
                    "location": "Heading: Leaves · line 8",
                    "excerpt": "叶片应保持干燥。",
                    "url": "/source/29?collection=garden",
                },
            ],
        },
        base_url="https://workbench.example/",
    )

    timing_url = "https://workbench.example/source/27?collection=garden"
    leaves_url = "https://workbench.example/source/29?collection=garden"
    assert f"清晨浇水。[4](<{timing_url}>)" in markdown
    assert f"保持叶片干燥。[2](<{leaves_url}>)" in markdown
    assert f"[4] [清晨浇水指南](<{timing_url}>)" in markdown
    assert f"[2] [叶片养护指南](<{leaves_url}>)" in markdown
    assert r"Heading\: Timing · line 3" in markdown
    assert r"Heading\: Leaves · line 8" in markdown
    assert "> 日出前浇水。" in markdown
    assert "> 叶片应保持干燥。" in markdown
    assert "未引用的肥料说明" not in markdown
    assert "UNUSED_SOURCE_CONTENT" not in markdown
    assert "/source/28" not in markdown


def test_answer_export_escapes_source_location_and_excerpt_as_plain_text():
    markdown = render_answer_markdown({
        "question": "What did the source say?",
        "answer": "See [1].",
        "sources": [
            {
                "citation_number": 1,
                "title": "Source",
                "location": "Heading: timing\n\n# injected <section> & text",
                "excerpt": (
                    "# heading\n"
                    "1. [link](https://example.test)\n"
                    "<script>alert(1)</script>\n"
                    "\n> nested quote"
                ),
            }
        ],
    })

    assert "See [1]." in markdown
    assert r"Heading\: timing \# injected &lt;section&gt; &amp; text" in markdown
    assert r"> \# heading" in markdown
    assert r"> 1\. \[link\]\(https\:\/\/example\.test\)" in markdown
    assert r"> &lt;script&gt;alert\(1\)&lt;\/script&gt;" in markdown
    assert "> &gt; nested quote" in markdown
    assert "<script>" not in markdown
    assert "\n\n# injected" not in markdown


def test_answer_export_rejects_duplicate_cited_numbers_but_ignores_unused_duplicates():
    duplicate_sources = [
        {"citation_number": 2, "title": "First source", "url": "/source/1"},
        {"citation_number": 2, "title": "Second source", "url": "/source/2"},
    ]
    with pytest.raises(ValueError, match="引用编号重复"):
        render_answer_markdown({
            "answer": "See [2].",
            "sources": duplicate_sources,
        })

    markdown = render_answer_markdown({
        "answer": "See [1].",
        "sources": [
            {"citation_number": 1, "title": "Cited source"},
            *duplicate_sources,
        ],
    })
    assert "Cited source" in markdown
    assert "First source" not in markdown
    assert "Second source" not in markdown


def test_answer_export_does_not_list_sources_when_answer_has_no_citation():
    markdown = render_answer_markdown(
        {
            "question": "资料提到了什么？",
            "answer": "资料中没有相关说明。",
            "mode": "llm",
            "sources": [
                {
                    "citation_number": 1,
                    "title": "检索到但未引用的资料",
                    "location": "第 3 页",
                    "excerpt": "UNUSED_SOURCE_CONTENT",
                    "url": "/source/41",
                }
            ],
        }
    )

    assert "资料中没有相关说明。" in markdown
    assert "本条回答未附原文出处。" in markdown
    assert "检索到但未引用的资料" not in markdown
    assert "UNUSED_SOURCE_CONTENT" not in markdown
    assert "/source/41" not in markdown


def test_answer_export_without_sources_keeps_question_answer_and_chinese_notice():
    markdown = render_answer_markdown(
        {
            "question": "资料中是否说明修剪时间？",
            "answer": "选定资料范围内未找到匹配内容，请调整问题或选择其他资料。",
            "mode": "extractive",
            "sources": [],
            "source_scope": {
                "mode": "selected",
                "document_ids": [11],
                "documents": [{"id": 11, "title": "本次选择的园艺手册.md"}],
                "document_count": 1,
                "matched_document_ids": [],
                "result_count": 0,
            },
        }
    )

    assert "资料中是否说明修剪时间？" in markdown
    assert "选定资料范围内未找到匹配内容，请调整问题或选择其他资料。" in markdown
    assert "本条回答未附原文出处。" in markdown
    assert "资料范围" in markdown
    assert "本次选择的园艺手册.md" in markdown


def test_answer_export_reuses_scoped_answer_and_keeps_annotations_private(
    tmp_path, monkeypatch
):
    client = TestClient(create_app(tmp_path / "collection.sqlite3"))
    collection = "园艺阅读"
    client.post("/api/collections", json={"name": collection}).raise_for_status()
    excerpt = "Water tomato plants before sunrise and keep the foliage dry."
    private_appendix = "PRIVATE_UNRETRIEVED_APPENDIX"
    unselected_content = "UNSELECTED_SOURCE_CONTENT"
    uncited_selected_content = "SELECTED_BUT_UNRETRIEVED_CONTENT"
    for filename, content in (
        (
            "watering.md",
            f"# Watering schedule\n\n{excerpt}\n\n# Appendix\n\n{private_appendix}\n",
        ),
        ("reading-list.md", f"# Reading list\n\n{uncited_selected_content}\n"),
        (
            "not-selected.md",
            f"# Alternative advice\n\nWater tomato plants at noon. {unselected_content}\n",
        ),
    ):
        client.post(
            "/api/upload",
            params={"filename": filename, "collection": collection, "ocr": "false"},
            content=content.encode("utf-8"),
        ).raise_for_status()
    documents = {
        document["title"]: document
        for document in client.get(
            "/api/documents", params={"collection": collection}
        ).json()["documents"]
    }
    selected_ids = [documents[title]["id"] for title in ("watering.md", "reading-list.md")]
    passage = client.app.state.collection.for_collection(collection).document_passages(
        documents["watering.md"]["id"]
    )[0]
    assert passage.content == excerpt
    annotation_marker = "PRIVATE_ANNOTATION_DO_NOT_EXPORT"
    annotation_response = client.post(
        "/api/annotations",
        json={
            "collection": collection,
            "passage_id": passage.id,
            "quote": excerpt,
            "start_offset": 0,
            "end_offset": len(excerpt),
            "note": annotation_marker,
        },
    )
    annotation_response.raise_for_status()

    generation_calls = []
    monkeypatch.setattr(
        "local_rag.answer.generation_config",
        lambda: GenerationConfig("http://generation.test", "test", None),
    )

    def generate_answer(_config, question, passages):
        generation_calls.append((question, passages))
        assert [item.content for item in passages] == [excerpt]
        return "应在日出前浇水，并保持叶片干燥。[1]"

    monkeypatch.setattr("local_rag.answer._generation_request", generate_answer)
    question = "When should I water tomato plants?"
    answer_response = client.post(
        "/api/ask",
        json={
            "question": question,
            "collection": collection,
            "document_ids": selected_ids,
        },
    )
    answer_response.raise_for_status()
    answer = answer_response.json()
    assert len(generation_calls) == 1
    assert answer["mode"] == "llm"
    assert answer["source_scope"]["document_ids"] == selected_ids
    assert {source["title"] for source in answer["sources"]} == {"watering.md"}
    assert answer["sources"][0]["annotations"][0]["note"] == annotation_marker

    client.post(
        "/api/upload",
        params={"filename": "later-upload.md", "collection": collection, "ocr": "false"},
        content=b"A document imported after this answer was generated.",
    ).raise_for_status()
    payload = {"question": question, "collection": collection, **answer}
    preview_response = client.post("/api/answer-preview", json=payload)
    preview_response.raise_for_status()
    export_response = client.post("/api/answer-export", json=payload)
    export_response.raise_for_status()
    for route in ("/api/answer-preview", "/api/answer-export"):
        missing_scope = dict(payload)
        missing_scope.pop("source_scope")
        empty_scope = {**payload, "source_scope": {}}
        for invalid_payload in (missing_scope, empty_scope):
            invalid_response = client.post(route, json=invalid_payload)
            assert invalid_response.status_code == 400
    markdown = preview_response.json()["markdown"]
    assert markdown == export_response.content.decode("utf-8")
    assert len(generation_calls) == 1
    assert question in markdown
    assert f"**知识库空间：** {collection}" in markdown
    assert "资料范围" in markdown
    assert "reading-list.md" in markdown
    assert "> " + excerpt.replace(".", r"\.") in markdown
    assert answer["sources"][0]["location"].replace(":", r"\:") in markdown
    assert "应在日出前浇水，并保持叶片干燥。[1](" in markdown
    for private_value in (
        annotation_marker,
        private_appendix,
        unselected_content,
        uncited_selected_content,
        "not-selected.md",
        "later-upload.md",
        str(tmp_path),
        documents["watering.md"]["path"],
    ):
        assert private_value not in markdown

    source_url = next(
        line.split("](<", 1)[1].split(">)", 1)[0]
        for line in markdown.splitlines()
        if "watering.md](<" in line
    )
    assert parse_qs(urlsplit(source_url).query)["collection"] == [collection]
    source_response = client.get(source_url)
    source_response.raise_for_status()
    assert excerpt in source_response.text
