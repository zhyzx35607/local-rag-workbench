from local_rag.web import create_app
from fastapi.testclient import TestClient


def test_referential_question_finds_same_document_context_from_selection(tmp_path, monkeypatch):
    for name in (
        "LOCAL_RAG_BASE_URL",
        "OPENAI_BASE_URL",
        "OPENAI_API_BASE",
        "LOCAL_RAG_API_KEY",
        "OPENAI_API_KEY",
    ):
        monkeypatch.delenv(name, raising=False)
    client = TestClient(create_app(tmp_path / "collection.sqlite3"))
    document_text = (
        "# 设备手册\n\n"
        "## 故障处理\n\n"
        "出现 E17 故障码时，必须立即停止设备运行。\n\n"
        "## 故障说明\n\n"
        "E17 故障码表示温度传感器连接异常，检查连接后再重新启动设备。\n"
    )
    client.post(
        "/api/upload?filename=设备手册.md&ocr=false", content=document_text.encode()
    ).raise_for_status()
    document = client.get("/api/documents").json()["documents"][0]
    passages = client.app.state.collection.document_passages(document["id"])
    selected_text = "出现 E17 故障码时，必须立即停止设备运行。"
    selected = next(item for item in passages if selected_text in item.content)
    start = selected.content.index(selected_text)

    response = client.post(
        "/api/ask",
        json={
            "question": "解释这段。",
            "selected_text": selected_text,
            "selected_passage_id": selected.id,
            "selected_start_offset": start,
            "selected_end_offset": start + len(selected_text),
        },
    )
    response.raise_for_status()

    answer = response.json()
    assert answer["selection"]["text"] == selected_text
    assert any(
        source["id"] != selected.id and "温度传感器" in source["excerpt"]
        for source in answer["sources"]
    )
