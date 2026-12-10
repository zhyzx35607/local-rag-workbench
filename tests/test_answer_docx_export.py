from io import BytesIO

from docx import Document
from fastapi.testclient import TestClient

from local_rag.web import create_app


def test_answer_docx_download_preserves_question_lists_and_clickable_sources(
    tmp_path, monkeypatch
):
    # Keep the question run local and deterministic while exercising the real index.
    monkeypatch.setattr("local_rag.answer.generation_config", lambda: None)
    client = TestClient(create_app(tmp_path / "collection.sqlite3"))
    documents = {
        "watering-time.md": (
            "# 浇水时间\n\n番茄浇水宜在日出前进行，可以减少水分蒸发。"
            "园艺种植时应缓慢浇水，让水分到达根区。"
        ),
        "root-care.md": (
            "# 根区管理\n\n番茄浇水应沿根区缓慢浇透，让下层土壤均匀湿润。"
            "保持叶片干燥有助于减少病害。"
        ),
    }
    for filename, content in documents.items():
        client.post(
            f"/api/upload?filename={filename}&collection=default&ocr=false",
            content=content.encode("utf-8"),
            headers={"Content-Type": "text/markdown; charset=utf-8"},
        ).raise_for_status()

    question = "番茄浇水的时间和方法是什么？"
    answer = client.post("/api/ask", json={"question": question})
    answer.raise_for_status()
    session = answer.json()
    sources = session["sources"][:2]
    assert len(sources) == 2
    assert len({source["title"] for source in sources}) == 2

    # Use a deterministic formatted answer so this smoke test also checks Word lists.
    session.update(
        question=question,
        answer=(
            "建议按以下步骤操作：\n\n"
            "1. 日出前浇水，减少水分蒸发。[1]\n"
            "2. 缓慢浇透根区并保持叶片干燥。[2]\n"
            "不安全链接：[本地文件](file:///tmp/private)、[脚本](javascript:alert)、"
            "[凭据地址](https://user:pass@example.com) 与 [无效端口](https://example.com:bad)。"
        ),
        mode="llm",
        sources=sources,
    )
    response = client.post("/api/answer-export.docx", json=session)
    response.raise_for_status()
    assert response.headers["content-type"].startswith(
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    )
    assert response.headers["content-disposition"].endswith('filename="answer.docx"')

    document = Document(BytesIO(response.content))
    text = "\n".join(paragraph.text for paragraph in document.paragraphs)
    assert "知识库回答" in text
    assert question in text
    assert "建议按以下步骤操作：" in text
    assert "日出前浇水，减少水分蒸发。[1]" in text
    assert "缓慢浇透根区并保持叶片干燥。[2]" in text
    assert "[本地文件](file:///tmp/private)" in text
    assert "[脚本](javascript:alert)" in text
    assert "[凭据地址](https://user:pass@example.com)" in text
    assert "[无效端口](https://example.com:bad)" in text
    assert "watering-time.md" in text and "root-care.md" in text
    assert [
        paragraph.style.name
        for paragraph in document.paragraphs
        if "日出前浇水" in paragraph.text or "缓慢浇透根区" in paragraph.text
    ] == ["List Number", "List Number"]

    source_targets = {
        relation.target_ref
        for relation in document.part.rels.values()
        if relation.is_external
    }
    assert len(source_targets) >= 2
    assert all(target.startswith(("http://", "https://")) for target in source_targets)
    assert all(target.startswith("http://testserver/") for target in source_targets)
    for source in sources:
        assert source["excerpt"] in text
        source_page = client.get(next(
            target for target in source_targets if f"/source/{source['id']}?" in target
        ))
        source_page.raise_for_status()
        assert source["excerpt"] in source_page.text
