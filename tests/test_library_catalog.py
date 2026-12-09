from fastapi.testclient import TestClient

from local_rag.ingest import import_path
from local_rag.web import create_app


def test_collection_catalog_exports_offline_html_with_search_and_sources(tmp_path):
    source = tmp_path / "花园养护指南.md"
    source.write_text(
        "# 花园养护指南\n\n每周为番茄深层浇水，并在清晨检查土壤湿度。\n",
        encoding="utf-8",
    )
    app = create_app(tmp_path / "collection.sqlite3")
    app.state.collection.create_collection("示例资料")
    import_path(app.state.collection.for_collection("示例资料"), source)

    response = TestClient(app).get(
        "/api/documents/catalog/export", params={"collection": "示例资料"}
    )

    page = response.text
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/html")
    assert "attachment" in response.headers["content-disposition"]
    assert "花园养护指南" in page
    assert "每周为番茄深层浇水" in page
    assert "查看来源信息" in page and "来源链接" in page
    assert "/source/" in page and "collection=%E7%A4%BA%E4%BE%8B%E8%B5%84%E6%96%99" in page
    assert 'id="search"' in page and "按标题筛选" in page
    assert "addEventListener('input'" in page and "<script src=" not in page
