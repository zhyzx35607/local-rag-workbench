from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest
from fastapi.testclient import TestClient

from local_rag.web import create_app


@pytest.fixture
def client(tmp_path, monkeypatch):
    for name in (
        "LOCAL_RAG_BASE_URL", "LOCAL_RAG_MODEL", "LOCAL_RAG_API_KEY",
        "OPENAI_BASE_URL", "OPENAI_API_BASE", "OPENAI_MODEL", "OPENAI_API_KEY",
    ):
        monkeypatch.delenv(name, raising=False)
    with TestClient(create_app(tmp_path / "knowledge.sqlite3")) as client:
        yield client


def test_compare_keeps_answers_and_clickable_sources_in_selected_collections(client, tmp_path):
    policies = {
        "项目甲 & 共享": "退款政策规定签收后 30 天内可申请退款，5 个工作日内退回。",
        "项目乙": "退款政策规定签收后 7 天内可申请退款，2 个工作日内退回。",
    }
    source = tmp_path / "退款规则.md"
    for name, policy in policies.items():
        assert client.post("/api/collections", json={"name": name}).status_code == 200
        source.write_text(policy, encoding="utf-8")
        imported = client.post("/api/import", json={"path": str(source), "collection": name})
        assert imported.status_code == 200
        assert not imported.json()["errors"]

    selected = list(reversed(policies))
    response = client.post(
        "/api/knowledge-base-compare",
        json={"question": "  退款政策  ", "collections": selected},
    )
    assert response.status_code == 200
    comparison = response.json()
    assert comparison["question"] == "退款政策"
    assert [item["collection"] for item in comparison["results"]] == selected

    for result in comparison["results"]:
        name = result["collection"]
        other = next(item for item in policies if item != name)
        assert policies[name] in result["answer"]
        assert policies[other] not in result["answer"]
        assert result["mode"] == "extractive"
        assert result["sources"]
        for citation in result["sources"]:
            assert citation["collection"] == name
            assert citation["title"] == source.name
            assert citation["location"]
            url = urlsplit(citation["url"])
            assert parse_qs(url.query) == {"collection": [name]}
            original = client.get(citation["url"])
            assert original.status_code == 200
            assert policies[name] in original.text
            assert policies[other] not in original.text
            assert client.get(url.path, params={"collection": other}).status_code == 404

        single = client.post("/api/ask", json={"question": "退款政策", "collection": name})
        assert single.status_code == 200
        assert single.json()["answer"] == result["answer"]
        assert single.json()["sources"] == result["sources"]


def test_compare_supports_default_empty_collections_and_shared_search_filters(client, tmp_path):
    assert client.post("/api/collections", json={"name": "空库"}).status_code == 200
    source = tmp_path / "退款规则.md"
    source.write_text("退款政策规定签收后 14 天内可申请退款。", encoding="utf-8")
    assert client.post("/api/import", json={"path": str(source)}).status_code == 200
    payload = {"question": "退款政策", "collections": ["default", "空库"]}

    response = client.post("/api/knowledge-base-compare", json=payload)
    assert response.status_code == 200
    populated, empty = response.json()["results"]
    assert "14 天" in populated["answer"]
    assert client.get(populated["sources"][0]["url"]).status_code == 200
    assert empty["collection"] == "空库"
    assert empty["sources"] == []
    assert any("\u4e00" <= character <= "\u9fff" for character in empty["answer"])

    filtered = client.post("/api/knowledge-base-compare", json={**payload, "file_type": "pdf"})
    assert filtered.status_code == 200
    assert all(result["sources"] == [] for result in filtered.json()["results"])


def test_compare_answers_natural_chinese_question_from_markdown_body(client):
    examples = Path(__file__).resolve().parents[1] / "examples" / "collections"
    expected = {"项目甲": ("30 天", "5 个工作日"), "项目乙": ("7 天", "2 个工作日")}
    for name in expected:
        assert client.post("/api/collections", json={"name": name}).status_code == 200
        imported = client.post(
            "/api/import", json={"path": str(examples / name), "collection": name},
        )
        assert imported.status_code == 200
        assert not imported.json()["errors"]

    response = client.post(
        "/api/knowledge-base-compare",
        json={"question": "签收后多久可以退款？退款何时到账？", "collections": list(expected)},
    )
    assert response.status_code == 200
    for result in response.json()["results"]:
        assert all(fact in result["answer"] for fact in expected[result["collection"]])
        assert "#" not in result["answer"]
        assert result["sources"]
        assert client.get(result["sources"][0]["url"]).status_code == 200


def test_compare_rejects_invalid_questions_and_collection_selections(client):
    assert client.post("/api/collections", json={"name": "项目甲"}).status_code == 200
    invalid = [
        {"question": " ", "collections": ["default", "项目甲"]},
        {"question": "问" * 2001, "collections": ["default", "项目甲"]},
        {"question": "退款政策", "collections": []},
        {"question": "退款政策", "collections": ["default"]},
        {"question": "退款政策", "collections": ["default", "default"]},
        {"question": "退款政策", "collections": ["default", "不存在的库"]},
    ]
    for payload in invalid:
        response = client.post("/api/knowledge-base-compare", json=payload)
        assert response.status_code == 400
        assert any("\u4e00" <= character <= "\u9fff" for character in response.json()["detail"])
