from fastapi.testclient import TestClient

from local_rag.ingest import import_path
from rag_workbench.obsidian_import import import_vault
from local_rag.web import create_app


def test_imported_vault_note_is_searchable_and_citation_opens_full_original(tmp_path):
    vault = tmp_path / "巡护知识库"
    note = vault / "海岸线" / "半岛巡护笔记.md"
    note.parent.mkdir(parents=True)
    original = "---\ntags:\n  - 巡护/天气\n---\n# 半岛巡护笔记\n\n海岸步道在暴雨后须关闭 3 小时，巡护员确认潮位恢复后再开放。\n"
    note.write_text(original, encoding="utf-8")
    app = create_app(tmp_path / "collection.sqlite3")
    import_vault(app.state.collection, vault)
    document = app.state.collection.document_record(note)
    assert document["metadata"]["folder"] == "海岸线"
    assert document["metadata"]["tags"] == ["巡护/天气"]

    with TestClient(app) as client:
        results = client.get("/api/search", params={"q": "暴雨后关闭"}).json()["results"]
        assert len(results) == 1
        assert results[0]["title"] == note.stem
        assert results[0]["url"].startswith("/source/")

        source = client.get(results[0]["url"])
        assert source.status_code == 200
        assert "打开完整原文" in source.text
        assert "source-original" in source.text
        assert "巡护/天气" in source.text
        assert "关闭 3 小时" in source.text

    note.write_text(original + "\n补充说明：巡护前检查沿岸警示牌。\n", encoding="utf-8")
    import_path(app.state.collection, note)
    updated = app.state.collection.document_record(note)
    assert updated["metadata"]["folder"] == "海岸线"
    assert updated["metadata"]["tags"] == ["巡护/天气"]
