from pathlib import Path

from fastapi.testclient import TestClient

from local_rag.web import create_app


SAMPLE = Path(__file__).resolve().parents[1] / "examples/docs/refund-policy.md"


def test_annotation_upload_crud_filters_restart_and_collection_move(tmp_path):
    database = tmp_path / "collection.sqlite3"
    app = create_app(database)
    client = TestClient(app)
    uploaded = client.post(
        "/api/upload?filename=refund-policy.md&ocr=false", content=SAMPLE.read_bytes()
    )
    uploaded.raise_for_status()
    document = client.get("/api/documents").json()["documents"][0]
    passage = app.state.collection.passage(document["source_id"])
    quote = "30 days of purchase"
    start = passage.content.index(quote)
    created = client.post(
        "/api/annotations",
        json={
            "passage_id": passage.id,
            "quote": quote,
            "start_offset": start,
            "end_offset": start + len(quote),
            "note": "购买后核对退款期限",
        },
    )
    created.raise_for_status()
    annotation = created.json()
    assert annotation["anchored"]
    annotation_id = annotation["id"]
    updated = client.patch(
        f"/api/annotations/{annotation_id}", json={"note": "收据和退款期限一起确认"}
    )
    updated.raise_for_status()
    filters = {"query": "收据", "document_id": document["id"], "passage_id": passage.id}
    found = client.get("/api/annotations", params=filters).json()["annotations"]
    assert [item["id"] for item in found] == [annotation_id]
    assert client.get(
        "/api/annotations", params={"document_id": document["id"] + 1}
    ).json()["annotations"] == []

    # 重新创建应用实例，用同一数据库读取保存的个人批注。
    restored = TestClient(create_app(database))
    saved = restored.get("/api/annotations", params=filters).json()["annotations"][0]
    assert saved["note"] == "收据和退款期限一起确认"
    source = restored.get(saved["href"])
    source.raise_for_status()
    assert quote in source.text and "annotation-source-text" in source.text
    restored.post("/api/collections", json={"name": "阅读归档"}).raise_for_status()
    restored.post(
        "/api/documents/move",
        json={
            "path": document["path"],
            "collection": "default",
            "destination_collection": "阅读归档",
        },
    ).raise_for_status()
    assert restored.get("/api/annotations").json()["annotations"] == []
    moved = restored.get(
        "/api/annotations", params={"collection": "阅读归档"}
    ).json()["annotations"][0]
    assert moved["id"] == annotation_id and moved["anchored"]
    restored.get(moved["href"]).raise_for_status()
    restored.delete(
        f"/api/annotations/{annotation_id}", params={"collection": "阅读归档"}
    ).raise_for_status()
    assert restored.get(
        "/api/annotations", params={"collection": "阅读归档"}
    ).json()["annotations"] == []


def test_annotation_unicode_offsets_and_reimport_relocate(tmp_path):
    app = create_app(tmp_path / "collection.sqlite3")
    client = TestClient(app)
    original = "项目记录 🚀 退款需要保留收据。\n"
    client.post(
        "/api/upload?filename=记录.md&ocr=false", content=original.encode()
    ).raise_for_status()
    document = client.get("/api/documents").json()["documents"][0]
    passage = app.state.collection.passage(document["source_id"])
    quote = "退款需要保留收据"
    start = passage.content.index(quote)
    payload = {
        "passage_id": passage.id,
        "quote": quote,
        "start_offset": start,
        "end_offset": start + len(quote),
        "note": "请在报销前确认",
    }
    created = client.post("/api/annotations", json=payload)
    created.raise_for_status()
    assert created.json()["start_offset"] == start
    invalid = client.post(
        "/api/annotations", json={**payload, "start_offset": start + 1}
    )
    assert invalid.status_code == 400
    revised = (
        f"# 记录\n\n## 培训说明\n\n费用说明。{quote}，此条仅供销售培训参考。\n\n"
        f"## 更新记录\n\n更新说明。{original}"
    )
    client.post(
        "/api/upload?filename=记录.md&ocr=false", content=revised.encode()
    ).raise_for_status()
    relocated = client.get("/api/annotations").json()["annotations"][0]
    assert relocated["anchored"] and relocated["quote"] == quote
    current_passage = app.state.collection.passage(relocated["passage_id"])
    assert current_passage.content[
        relocated["start_offset"]:relocated["end_offset"]
    ] == quote
    assert "项目记录 🚀" in current_passage.content
    client.delete("/api/documents", params={"path": document["path"]}).raise_for_status()
    assert client.get("/api/annotations").json()["annotations"] == []


def test_consecutive_overlapping_annotations_keep_distinct_source_ranges(tmp_path):
    client = TestClient(create_app(tmp_path / "collection.sqlite3"))
    client.post(
        "/api/upload?filename=refund-policy.md&ocr=false", content=SAMPLE.read_bytes()
    ).raise_for_status()
    document = client.get("/api/documents").json()["documents"][0]
    passage = client.app.state.collection.passage(document["source_id"])
    first_quote = "30 days of purchase"
    second_quote = "days of purchase"
    first_start = passage.content.index(first_quote)
    second_start = passage.content.index(second_quote)

    first = client.post(
        "/api/annotations",
        json={
            "passage_id": passage.id,
            "quote": first_quote,
            "start_offset": first_start,
            "end_offset": first_start + len(first_quote),
            "note": "核对退款期限",
        },
    )
    first.raise_for_status()
    second = client.post(
        "/api/annotations",
        json={
            "passage_id": passage.id,
            "quote": second_quote,
            "start_offset": second_start,
            "end_offset": second_start + len(second_quote),
            "note": "关注期限起点",
        },
    )
    second.raise_for_status()

    annotations = client.get(
        "/api/annotations", params={"passage_id": passage.id}
    ).json()["annotations"]
    assert {item["id"] for item in annotations} == {first.json()["id"], second.json()["id"]}
    for annotation in annotations:
        assert annotation["anchored"]
        assert annotation["passage_id"] == passage.id
        assert passage.content[annotation["start_offset"]:annotation["end_offset"]] == annotation["quote"]
        source = client.get(annotation["href"])
        source.raise_for_status()
        assert annotation["quote"] in source.text

    answer = client.post("/api/ask", json={"question": "What is the refund policy for 30 days of purchase?"})
    answer.raise_for_status()
    sources = answer.json()["sources"]
    matched = next(source for source in sources if source["id"] == passage.id)
    assert {item["id"] for item in matched["annotations"]} == {
        first.json()["id"], second.json()["id"],
    }
    assert {item["note"] for item in matched["annotations"]} == {"核对退款期限", "关注期限起点"}
    assert all(
        not source["annotations"] for source in sources if source["id"] != passage.id
    )
