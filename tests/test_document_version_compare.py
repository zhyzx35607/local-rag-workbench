from fastapi.testclient import TestClient

from local_rag.ingest import import_path
from local_rag.web import create_app


def test_imported_versions_compare_by_section_export_sources_and_report_identical_text(tmp_path):
    old_path = tmp_path / "设备巡检说明-旧版.md"
    new_path = tmp_path / "设备巡检说明-新版.md"
    old_path.write_text(
        "# 巡检概览\n\n每班检查设备运行状态。\n\n"
        "## 人工巡检\n\n值班人员每小时填写纸质记录。\n\n"
        "## 告警通知\n\n异常情况通过邮件通知负责人。\n",
        encoding="utf-8",
    )
    new_path.write_text(
        "# 巡检概览\n\n每班检查设备运行状态。\n\n"
        "## 移动端提醒\n\n巡检人员可在移动端接收待办提醒。\n\n"
        "## 告警通知\n\n异常情况通过企业微信通知负责人。\n",
        encoding="utf-8",
    )
    app = create_app(tmp_path / "collection.sqlite3")
    collection = app.state.collection
    import_path(collection, old_path)
    import_path(collection, new_path)
    documents = {item["title"]: item for item in collection.documents()}
    client = TestClient(app)
    request = {
        "document_a_id": documents[old_path.name]["id"],
        "document_b_id": documents[new_path.name]["id"],
    }

    response = client.post("/api/document-compare", json=request)

    assert response.status_code == 200
    result = response.json()
    sections = {section["title"].split(" › ")[-1]: section for section in result["sections"]}
    assert sections["人工巡检"]["status"] == "removed"
    assert sections["移动端提醒"]["status"] == "added"
    assert sections["告警通知"]["status"] == "changed"
    assert sections["告警通知"]["changes"][0]["kind"] == "修改"
    assert sections["告警通知"]["changes"][0]["before_url"].startswith("/source/")
    assert sections["告警通知"]["changes"][0]["after_url"].startswith("/source/")
    old_source = client.get(sections["告警通知"]["changes"][0]["before_url"])
    new_source = client.get(sections["告警通知"]["changes"][0]["after_url"])
    assert old_source.status_code == new_source.status_code == 200
    assert "异常情况通过邮件通知负责人" in old_source.text
    assert "异常情况通过企业微信通知负责人" in new_source.text
    assert "比较文档版本" in client.get("/").text
    assert "异常情况通过邮件通知负责人" in result["markdown"]
    assert "异常情况通过企业微信通知负责人" in result["markdown"]

    unchanged = client.post(
        "/api/document-compare",
        json={"document_a_id": request["document_a_id"], "document_b_id": request["document_a_id"]},
    ).json()
    assert unchanged["has_changes"] is False
    assert all(section["status"] == "unchanged" for section in unchanged["sections"])
    assert "未发现文本变化" in unchanged["markdown"]
