import json
import hashlib
from pathlib import Path

from fastapi.testclient import TestClient

from local_rag.ingest import _read_document
from local_rag.web import create_app


def test_source_preview_returns_indexed_context_and_search_hides_absolute_path(tmp_path):
    database_path = tmp_path / "collection.sqlite3"
    source_path = tmp_path / "private" / "source.md"
    source_path.parent.mkdir()
    source_path.write_text("This on-disk text differs from the indexed snapshot.", encoding="utf-8")

    app = create_app(database_path)
    app.state.collection.add_document(
        str(source_path),
        "Source title",
        "md",
        [
            ("Previous indexed passage", "Page 1", 1, None),
            ("Hit indexed passage with LANTERN QUARTZ", "Page 2", 2, {"x0": 0.1, "y0": 0.2}),
            ("Next indexed passage", "Page 3", 3, None),
        ],
    )
    passage = app.state.collection.document_passages(
        app.state.collection.documents()[0]["id"]
    )[1]

    with TestClient(app) as client:
        response = client.get(f"/api/source-preview/{passage.id}")
        response.raise_for_status()
        preview = response.json()

        assert preview["text_origin"] == "index"
        assert preview["original_file_available"] is True
        assert preview["source"] == {
            "document_id": passage.document_id,
            "title": "Source title",
            "filename": "source.md",
            "file_type": "md",
        }
        assert preview["hit"] == {
            "id": passage.id,
            "text": "Hit indexed passage with LANTERN QUARTZ",
            "location": "Page 2",
            "page": 2,
            "region": {"x0": 0.1, "y0": 0.2},
        }
        assert preview["previous"]["text"] == "Previous indexed passage"
        assert preview["previous"]["location"] == "Page 1"
        assert preview["next"]["text"] == "Next indexed passage"
        assert preview["next"]["page"] == 3

        search = client.get("/api/search", params={"q": "LANTERN QUARTZ"})
        search.raise_for_status()
        search_payload = json.dumps(search.json())
        assert str(source_path) not in search_payload
        assert "source.md" in search_payload


def test_source_preview_is_collection_scoped_and_survives_missing_original(tmp_path):
    app = create_app(tmp_path / "collection.sqlite3")
    source_path = tmp_path / "removed-source.md"
    source_path.write_text("Original text", encoding="utf-8")
    app.state.collection.create_collection("other")
    other = app.state.collection.for_collection("other")
    other.add_document(
        str(source_path),
        "Removed source",
        "md",
        [("Indexed snapshot remains available", "Heading: Snapshot · line 2")],
    )
    passage_id = other.document_passages(other.documents()[0]["id"])[0].id
    source_path.unlink()

    with TestClient(app) as client:
        assert client.get(f"/api/source-preview/{passage_id}").status_code == 404
        assert client.get("/api/source-preview/999999?collection=other").status_code == 404

        response = client.get(f"/api/source-preview/{passage_id}?collection=other")
        response.raise_for_status()
        preview = response.json()
        assert preview["text_origin"] == "index"
        assert preview["original_file_available"] is False
        assert "仅为索引快照" in preview["message"]
        assert preview["hit"]["text"] == "Indexed snapshot remains available"


def test_source_preview_reads_and_verifies_exact_imported_passages(tmp_path):
    source_path = tmp_path / "准确原文.md"
    source_path.write_text(
        "# 资料标题\n\n## 前置背景\n\n前一段保留青色标记。\n\n"
        "## 命中内容\n\n命中段落包含唯一检索标记 LANTERN QUARTZ。\n\n"
        "## 后续说明\n\n后一段保留金色标记。\n",
        encoding="utf-8",
    )
    app = create_app(tmp_path / "collection.sqlite3")
    app.state.collection.add_document(
        str(source_path),
        source_path.name,
        "md",
        _read_document(source_path)[0],
        checksum=hashlib.sha256(source_path.read_bytes()).hexdigest(),
    )
    passages = app.state.collection.document_passages(app.state.collection.documents()[0]["id"])
    hit = next(passage for passage in passages if "LANTERN QUARTZ" in passage.content)

    with TestClient(app) as client:
        search = client.get("/api/search", params={"q": "LANTERN QUARTZ"})
        search.raise_for_status()
        assert search.json()["results"][0]["id"] == hit.id

        response = client.get(f"/api/source-preview/{hit.id}")
        response.raise_for_status()
        preview = response.json()

    assert preview["text_origin"] == "original"
    assert preview["source_verified"] is True
    assert preview["hit"]["text"] == "命中段落包含唯一检索标记 LANTERN QUARTZ。"
    assert preview["previous"]["text"] == "前一段保留青色标记。"
    assert preview["next"]["text"] == "后一段保留金色标记。"


def test_source_preview_uses_exact_passage_id_when_duplicate_text_occurs(tmp_path):
    source_path = tmp_path / "重复段落.md"
    source_path.write_text("## 前段\n\n重复段落\n\n## 命中\n\n重复段落\n\n## 尾段\n\n尾段落\n", encoding="utf-8")
    indexed_passages, _ = _read_document(source_path)
    app = create_app(tmp_path / "collection.sqlite3")
    app.state.collection.add_document(
        str(source_path),
        source_path.name,
        "md",
        indexed_passages,
        checksum=hashlib.sha256(source_path.read_bytes()).hexdigest(),
    )
    passages = app.state.collection.document_passages(app.state.collection.documents()[0]["id"])
    assert passages[0].content == passages[1].content
    assert passages[0].id != passages[1].id

    with TestClient(app) as client:
        response = client.get(f"/api/source-preview/{passages[1].id}")
        response.raise_for_status()
        preview = response.json()

    assert preview["text_origin"] == "original"
    assert preview["hit"]["id"] == passages[1].id
    assert preview["hit"]["location"] == passages[1].location
    assert preview["previous"]["id"] == passages[0].id
    assert preview["next"]["id"] == passages[2].id


def test_source_preview_warns_after_source_change_and_keeps_indexed_passage(tmp_path):
    source_path = tmp_path / "已修改资料.md"
    original = "## 前段\n\n重复段落\n\n## 命中\n\n索引中的命中段落\n\n## 尾段\n\n重复段落\n"
    source_path.write_text(original, encoding="utf-8")
    indexed_passages, _ = _read_document(source_path)
    app = create_app(tmp_path / "collection.sqlite3")
    app.state.collection.add_document(
        str(source_path),
        source_path.name,
        "md",
        indexed_passages,
        checksum=hashlib.sha256(source_path.read_bytes()).hexdigest(),
    )
    passages = app.state.collection.document_passages(app.state.collection.documents()[0]["id"])
    source_path.write_text(original.replace("索引中的命中段落", "修改后的原文段落"), encoding="utf-8")

    with TestClient(app) as client:
        response = client.get(f"/api/source-preview/{passages[1].id}")
        response.raise_for_status()
        preview = response.json()

    assert preview["text_origin"] == "index"
    assert preview["source_verified"] is False
    assert preview["original_file_available"] is True
    assert "文件已变更" in preview["message"]
    assert preview["hit"]["id"] == passages[1].id
    assert preview["hit"]["text"] == "索引中的命中段落"
    assert preview["previous"]["id"] == passages[0].id
    assert preview["next"]["id"] == passages[2].id
    assert "修改后的原文段落" not in json.dumps(preview, ensure_ascii=False)


def test_source_preview_reports_unreadable_original_as_index_snapshot(tmp_path, monkeypatch):
    source_path = tmp_path / "不可读资料.txt"
    source_path.write_text("Indexed source snapshot", encoding="utf-8")
    app = create_app(tmp_path / "collection.sqlite3")
    app.state.collection.add_document(
        str(source_path), "不可读资料", "txt", [("Indexed source snapshot", "Line 1")]
    )
    passage_id = app.state.collection.document_passages(app.state.collection.documents()[0]["id"])[0].id
    original_open = Path.open

    def deny_source_file(path, *args, **kwargs):
        if path == source_path:
            raise PermissionError("permission denied")
        return original_open(path, *args, **kwargs)

    monkeypatch.setattr(Path, "open", deny_source_file)
    with TestClient(app) as client:
        response = client.get(f"/api/source-preview/{passage_id}")

    response.raise_for_status()
    preview = response.json()
    assert preview["original_file_available"] is False
    assert preview["text_origin"] == "index"
    assert "不可读取" in preview["message"]
    assert preview["hit"]["text"] == "Indexed source snapshot"
