from fastapi.testclient import TestClient

from local_rag.web import create_app
from rag_workbench.source_pack import render_source_pack_markdown


def test_extractive_source_pack_keeps_literal_bracketed_numbers():
    markdown = render_source_pack_markdown({
        "question": "文档里的编号是什么？",
        "answer": "文档把退款编号写成 [1]。",
        "mode": "extractive",
        "sources": [{"title": "退款规则", "url": "/source/1", "content": "退款编号为 [1]。"}],
    }, base_url="http://localhost/")

    assert "文档把退款编号写成 [1]。" in markdown
    assert "文档把退款编号写成 [1](<" not in markdown
    assert "[1] [退款规则](<http://localhost/source/1>)" in markdown


def test_source_pack_exports_only_selected_verified_citation(tmp_path):
    client = TestClient(create_app(tmp_path / "collection.sqlite3"))
    headers = {"Content-Type": "text/markdown; charset=utf-8"}
    documents = (
        ("蓝鲸退款须知.md", "蓝鲸退款申请须在购买后十四天内提出。蓝鲸审核需三个工作日。"),
        ("青鸟退款须知.md", "青鸟退款申请须在购买后十四天内提出。青鸟审核需两个工作日。"),
    )
    for filename, content in documents:
        response = client.post(
            f"/api/upload?filename={filename}&ocr=false",
            content=f"# {filename.removesuffix('.md')}\n\n{content}\n".encode(),
            headers=headers,
        )
        response.raise_for_status()

    question = "退款申请时限和审核时间是什么？"
    answer = client.post("/api/ask", json={"question": question}).json()
    assert len(answer["sources"]) >= 2
    first_source, selected = answer["sources"][:2]
    selected = {**selected, "citation_number": 2}
    payload = {
        "question": question,
        "collection": "default",
        "answer": "所选规定的审核需两个工作日。[2]",
        "mode": "llm",
        "sources": [selected],
    }

    response = client.post("/api/source-pack-export", json=payload)
    response.raise_for_status()
    markdown = response.content.decode("utf-8")

    assert response.headers["content-disposition"].endswith('filename="source-pack.md"')
    assert "[2] [" in markdown
    assert selected["title"] in markdown
    assert selected["excerpt"] in markdown
    assert first_source["title"] not in markdown
    assert first_source["excerpt"] not in markdown
    assert f"[2](<http://testserver/source/{selected['id']}?collection=default>)" in markdown
