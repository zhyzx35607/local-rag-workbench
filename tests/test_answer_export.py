from urllib.parse import parse_qs, urlsplit

import pytest
from fastapi.testclient import TestClient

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
    source_page = client.get(source_url)
    source_page.raise_for_status()
    assert excerpt in source_page.text
    assert "watering.md" in source_page.text

    client.post("/api/collections", json={"name": "其他资料"}).raise_for_status()
    assert client.get(parsed.path, params={"collection": "其他资料"}).status_code == 404


def test_legacy_answer_export_preserves_citation_number_and_excerpt():
    markdown = render_answer_markdown({
        "question": "何时浇水？",
        "answer": "日出前浇水。[2]",
        "sources": [
            {"title": "未引用资料", "url": "/source/1", "excerpt": "无关内容"},
            {"title": "浇水说明", "url": "/source/2", "excerpt": "日出前浇水。\n保持叶片干燥。"},
        ],
    })
    assert "**知识库空间：** default" in markdown
    assert "日出前浇水。[2](</source/2>)" in markdown
    assert "[2] [浇水说明](</source/2>)" in markdown
    assert "> 日出前浇水。\n> 保持叶片干燥。" in markdown
    assert "未引用资料" not in markdown
