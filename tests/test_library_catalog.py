import re
from html import escape, unescape
from urllib.parse import parse_qs, urlsplit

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
    assert "花园养护指南.md ·" in page
    assert "花园养护指南.md</code>" in page
    assert "查看来源信息" in page and "来源链接" in page
    assert "/source/" in page and "collection=%E7%A4%BA%E4%BE%8B%E8%B5%84%E6%96%99" in page
    assert 'id="search"' in page and "按标题筛选" in page
    assert "addEventListener('input'" in page and "<script src=" not in page


def test_catalog_keeps_same_named_documents_and_source_links_in_their_collection(tmp_path):
    app = create_app(tmp_path / "collection.sqlite3")
    source = tmp_path / "退款规则.md"
    samples = {
        "项目甲 & 共享": "项目甲签收后 30 天内可申请退款。",
        "项目乙": "项目乙签收后 7 天内可申请退款。",
    }
    for name, summary in samples.items():
        app.state.collection.create_collection(name)
        source.write_text(f"# 退款规则\n\n{summary}\n", encoding="utf-8")
        import_path(app.state.collection.for_collection(name), source)

    with TestClient(app) as client:
        for name, summary in samples.items():
            other_name = next(item for item in samples if item != name)
            documents = client.get("/api/documents", params={"collection": name})
            assert documents.status_code == 200
            entries = documents.json()["documents"]
            assert len(entries) == 1
            assert entries[0]["title"] == source.name
            assert summary in entries[0]["summary"]
            assert samples[other_name] not in entries[0]["summary"]

            exported = client.get(
                "/api/documents/catalog/export", params={"collection": name}
            )
            assert exported.status_code == 200
            assert summary in exported.text
            assert samples[other_name] not in exported.text
            links = re.findall(r'href="([^"]+)"', exported.text)
            assert len(links) == 1
            source_url = unescape(links[0])
            parsed = urlsplit(source_url)
            assert (parsed.scheme, parsed.netloc) == ("http", "testserver")
            assert parse_qs(parsed.query) == {"collection": [name]}
            assert entries[0]["source_url"] == f"{parsed.path}?{parsed.query}"

            original = client.get(source_url)
            assert original.status_code == 200
            assert summary in original.text
            assert samples[other_name] not in original.text
            assert client.get(
                parsed.path, params={"collection": other_name}
            ).status_code == 404


def test_catalog_preserves_long_chinese_summary_in_list_and_export(tmp_path):
    source = tmp_path / "中文资料.md"
    paragraph = "资料说明 # " + "知识库资料可以整理为独立目录供离线分享。" * 50
    source.write_text(f"# 中文资料\n\n{paragraph}\n", encoding="utf-8")
    app = create_app(tmp_path / "collection.sqlite3")
    import_path(app.state.collection, source)

    with TestClient(app) as client:
        listed = client.get("/api/documents")
        assert listed.status_code == 200
        summary = listed.json()["documents"][0]["summary"]
        assert summary == paragraph[:800] + "…"

        exported = client.get("/api/documents/catalog/export")
        assert exported.status_code == 200
        assert f"<p>{escape(summary)}</p>" in exported.text
