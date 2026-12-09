from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from fastapi.testclient import TestClient
from local_rag.answer import GenerationConfig
from local_rag.ingest import import_path
from local_rag.storage import Collection
from local_rag.web import create_app
from rag_workbench import comparison_matrices
from rag_workbench.comparison_matrices import core as comparison_matrix_core
from rag_workbench.source_compare import core as source_compare_core


def test_comparison_matrix_api_round_trip_keeps_source_links_in_named_collection(tmp_path):
    app = create_app(tmp_path / "collection.sqlite3")
    client = TestClient(app)
    collection = "vendor-plans"
    assert client.post("/api/collections", json={"name": collection}).status_code == 200

    for filename, statement in (
        ("星桥方案.md", "提供工作日 9:00 至 18:00 客服支持。"),
        ("青禾方案.md", "提供每周七天、每天 24 小时客服支持。"),
    ):
        source = tmp_path / filename
        source.write_text(statement, encoding="utf-8")
        response = client.post(
            "/api/import", json={"path": str(source), "collection": collection}
        )
        assert response.status_code == 200

    selected = app.state.collection.for_collection(collection)
    document_ids = [document["id"] for document in selected.documents()]
    created = client.post(
        "/api/comparison-matrices",
        json={
            "collection": collection,
            "document_ids": document_ids,
            "question": "比较客服支持时间",
            "dimensions": ["客服支持"],
            "synthesize": False,
        },
    )
    assert created.status_code == 200
    matrix_id = created.json()["id"]
    listed = client.get(
        "/api/comparison-matrices", params={"collection": collection}
    ).json()["matrices"]
    assert any(matrix["id"] == matrix_id for matrix in listed)

    detail = client.get(
        f"/api/comparison-matrices/{matrix_id}", params={"collection": collection}
    ).json()
    citation = detail["rows"][0]["cells"][0]["sources"][0]
    assert citation["url"].endswith(f"?collection={collection}")
    source_page = client.get(citation["url"])
    assert source_page.status_code == 200
    assert "客服支持" in source_page.text

    updated = client.patch(
        f"/api/comparison-matrices/{matrix_id}/cells",
        json={
            "collection": collection,
            "dimension_index": 0,
            "document_id": document_ids[0],
            "value": "个人补充客服电话",
        },
    )
    assert updated.status_code == 200
    exported = client.get(
        f"/api/comparison-matrices/{matrix_id}/export",
        params={"collection": collection, "format": "markdown"},
    )
    markdown = exported.text
    assert "个人补充客服电话" in markdown
    assert f"http://testserver{citation['url']}" in markdown


def test_matrix_citations_missing_cells_personal_edits_and_exports(tmp_path, monkeypatch):
    monkeypatch.setattr(source_compare_core, "generation_config", lambda: None)
    database_path = tmp_path / "collection.sqlite3"
    collection = Collection(database_path)
    documents = []
    for name, price, deployment in (
        ("星桥方案.md", "每席每月 128 元", "部署在客户自有机房"),
        ("青禾方案.md", "年度采购价为 3600 元", "部署在供应商托管云端"),
    ):
        source = tmp_path / name
        source.write_text(f"## 价格\n\n{price}。\n\n## 部署方式\n\n{deployment}。", encoding="utf-8")
        import_path(collection, source)
        documents.append(next(document["id"] for document in collection.documents() if document["title"] == name))

    dimensions = ["价格", "部署方式", "服务期限"]
    matrix = comparison_matrices.create_matrix(
        collection,
        documents,
        "请对比这些方案的采购价格、部署方式和服务期限。",
        dimensions,
    )
    rows = {row["dimension"]: row for row in matrix["rows"]}

    assert set(rows) == set(dimensions)
    for dimension in dimensions[:2]:
        assert len(rows[dimension]["cells"]) == 2
        for cell in rows[dimension]["cells"]:
            assert cell["origin"] == "evidence"
            assert cell["sources"]
            for source in cell["sources"]:
                passage = collection.passage(source["id"])
                assert passage is not None
                assert passage.title == cell["document_title"]
                assert source["url"] == f"/source/{passage.id}"

    missing = rows["服务期限"]["cells"]
    assert all(cell["origin"] == "missing" for cell in missing)
    assert all(cell["answer"] == "未找到依据" and not cell["sources"] for cell in missing)

    edited = comparison_matrices.update_cell(
        collection, matrix["id"], 2, documents[0], "服务期限由我补充为 90 天。"
    )
    reopened = comparison_matrices.get_matrix(Collection(database_path), matrix["id"])
    assert edited is not None and reopened is not None
    personal = next(cell for cell in reopened["rows"][2]["cells"] if cell["document_id"] == documents[0])
    assert personal["answer"] == "服务期限由我补充为 90 天。"
    assert personal["origin"] == "personal"
    assert personal["generated_answer"] == "未找到依据"
    assert personal["generated_origin"] == "missing"

    markdown = comparison_matrices.export_markdown(reopened)
    csv_text = comparison_matrices.export_csv(reopened)
    assert "服务期限由我补充为 90 天。" in markdown
    assert "个人补充" in markdown and "[1]" in markdown
    citation = reopened["rows"][0]["cells"][0]["sources"][0]
    expected_link = f"[[1] {citation['title']} · {citation['location']}]({citation['url']})"
    assert expected_link in markdown
    assert "服务期限由我补充为 90 天。" in csv_text
    assert "个人补充" in csv_text and "[1]" in csv_text

    comparison_matrices.update_cell(collection, matrix["id"], 0, documents[0], "价格由我补充。")
    personal_csv = comparison_matrices.export_csv(
        comparison_matrices.get_matrix(collection, matrix["id"])
    )
    assert "个人补充（原生成依据仅供参考，不代表个人补充内容有原文支持）" in personal_csv

    restored = comparison_matrices.update_cell(collection, matrix["id"], 2, documents[0], "")
    assert restored["rows"][2]["cells"][0]["origin"] == "missing"
    assert restored["rows"][2]["cells"][0]["answer"] == "未找到依据"

    evidence_only = comparison_matrices.create_matrix(
        collection, documents, "仅查看价格原文。", ["价格"], synthesize=False
    )
    assert evidence_only["mode"] == "evidence"
    assert "已关闭模型生成" in evidence_only["notice"]
    assert all(cell["origin"] == "evidence" for cell in evidence_only["rows"][0]["cells"])


def test_concurrent_cell_updates_preserve_both_edits(tmp_path, monkeypatch):
    collection = Collection(tmp_path / "collection.sqlite3")
    document_ids = []
    for name, content in (
        ("方案甲.md", "价格为每年 1200 元。"),
        ("方案乙.md", "价格为每年 2400 元。"),
    ):
        source = tmp_path / name
        source.write_text(content, encoding="utf-8")
        import_path(collection, source)
        document_ids.append(
            next(document["id"] for document in collection.documents() if document["title"] == name)
        )

    matrix = comparison_matrices.create_matrix(
        collection,
        document_ids,
        "比较价格",
        dimensions=["价格"],
        synthesize=False,
    )
    original_now = comparison_matrix_core._now
    both_reads_complete = Barrier(2)

    def synchronized_now():
        both_reads_complete.wait(timeout=10)
        return original_now()

    monkeypatch.setattr(comparison_matrix_core, "_now", synchronized_now)

    with ThreadPoolExecutor(max_workers=2) as executor:
        updates = [
            executor.submit(
                comparison_matrices.update_cell,
                collection,
                matrix["id"],
                0,
                document_id,
                value,
            )
            for document_id, value in zip(document_ids, ("甲方案补充", "乙方案补充"))
        ]
        for update in updates:
            assert update.result(timeout=15) is not None

    saved = comparison_matrices.get_matrix(collection, matrix["id"])
    assert saved is not None
    answers = {
        cell["document_id"]: cell["answer"]
        for cell in saved["rows"][0]["cells"]
    }
    assert answers == dict(zip(document_ids, ("甲方案补充", "乙方案补充")))


def test_unverified_model_answer_does_not_keep_retrieved_sources(tmp_path, monkeypatch):
    collection = Collection(tmp_path / "collection.sqlite3")
    source = tmp_path / "价格方案.md"
    other_source = tmp_path / "部署方案.md"
    source.write_text("## 价格\n\n标准版每年采购价为 18000 元。", encoding="utf-8")
    other_source.write_text("支持本地部署。", encoding="utf-8")
    import_path(collection, source)
    import_path(collection, other_source)
    document_ids = [document["id"] for document in collection.documents()]
    document_id = document_ids[0]

    def model_response(config, question, dimensions, selected, evidence):
        assert evidence["价格"][document_id]
        return {
            "rows": [
                {
                    "dimension": "价格",
                    "cells": [
                        {
                            "document_id": document_id,
                            "answer": "未找到依据",
                            "source_ids": [],
                        }
                    ],
                }
            ]
        }

    monkeypatch.setattr(
        source_compare_core, "generation_config", lambda: GenerationConfig("", "", None)
    )
    monkeypatch.setattr(source_compare_core, "_request_model", model_response)
    matrix = comparison_matrices.create_matrix(
        collection, document_ids, "比较价格", ["价格"]
    )
    cell = matrix["rows"][0]["cells"][0]

    assert cell["has_evidence"] is True
    assert cell["answer"] == "未找到依据"
    assert cell["origin"] == "missing"
    assert cell["sources"] == []


def test_annual_price_and_undisclosed_term_do_not_support_invented_duration(tmp_path, monkeypatch):
    collection = Collection(tmp_path / "collection.sqlite3")
    documents = []
    for name, text in (
        ("未披露期限.md", "年度价格 18000 元，合同期限未披露。"),
        ("明确期限.md", "年度价格 18000 元，合同期限为一年。"),
        ("模型期限不符.md", "合同期限为一年。"),
        ("复合期限.md", "合同期限为一年六个月。"),
    ):
        source = tmp_path / name
        source.write_text(text, encoding="utf-8")
        import_path(collection, source)
        documents.append(next(document["id"] for document in collection.documents() if document["title"] == name))

    def model_response(config, question, dimensions, selected, evidence):
        assert all(evidence["服务期限"][document_id] for document_id in documents)
        answers = {
            documents[0]: "服务期限为一年",
            documents[1]: "服务期限为十二个月",
            documents[2]: "服务期限为十年",
            documents[3]: "服务期限为18个月",
        }
        return {"rows": [{"dimension": "服务期限", "cells": [
            {"document_id": document_id, "answer": answers[document_id], "source_ids": [
                passage.id for passage in evidence["服务期限"][document_id]
            ]} for document_id in documents
        ]}]}

    monkeypatch.setattr(source_compare_core, "generation_config", lambda: GenerationConfig("", "", None))
    monkeypatch.setattr(source_compare_core, "_request_model", model_response)
    matrix = comparison_matrices.create_matrix(collection, documents, "比较服务期限", ["服务期限"])
    missing, supported, mismatch, compound = matrix["rows"][0]["cells"]
    assert missing["answer"] == "未找到依据" and missing["origin"] == "missing"
    assert not missing["sources"]
    assert supported["answer"] == "服务期限为十二个月" and supported["origin"] == "source"
    assert mismatch["answer"] == "未找到依据" and mismatch["origin"] == "missing"
    assert not mismatch["sources"]
    assert compound["answer"] == "服务期限为18个月" and compound["origin"] == "source"
