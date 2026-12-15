from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SAMPLE_DIRECTORY = ROOT / "examples" / "docs"


def _run_cli(database: Path, *arguments: str) -> dict:
    environment = os.environ.copy()
    environment["LOCAL_RAG_DB"] = str(database)
    for name in (
        "LOCAL_RAG_BASE_URL",
        "LOCAL_RAG_MODEL",
        "LOCAL_RAG_API_KEY",
        "OPENAI_BASE_URL",
        "OPENAI_API_BASE",
        "OPENAI_MODEL",
        "OPENAI_API_KEY",
    ):
        environment.pop(name, None)

    result = subprocess.run(
        [sys.executable, "-m", "local_rag.cli", *arguments],
        capture_output=True,
        check=True,
        cwd=ROOT,
        env=environment,
        text=True,
    )
    return json.loads(result.stdout)


def test_readme_chinese_refund_question_returns_chinese_citation(tmp_path: Path) -> None:
    database = tmp_path / "refund-policy.sqlite3"
    imported = _run_cli(
        database,
        "collection",
        "add",
        "demo",
        str(SAMPLE_DIRECTORY),
    )

    assert imported["imported"] == 1
    assert imported["errors"] == []

    answer = _run_cli(
        database,
        "ask",
        "退款规则是什么？",
        "--collection",
        "demo",
        "--format",
        "json",
    )

    assert "30 天内" in answer["answer"]
    assert any(
        source["title"] == "refund-policy.md"
        and "30 天内" in source["excerpt"]
        for source in answer["sources"]
    )


def test_cli_ask_limits_sources_to_selected_documents(tmp_path: Path) -> None:
    database = tmp_path / "document-scope.sqlite3"
    documents = tmp_path / "documents"
    documents.mkdir()
    (documents / "差旅制度.md").write_text(
        "差旅住宿每日报销上限为 500 元。", encoding="utf-8"
    )
    (documents / "会议室须知.md").write_text(
        "会议室预约需提前一天申请。", encoding="utf-8"
    )
    imported = _run_cli(database, "collection", "add", "demo", str(documents))
    assert imported["imported"] == 2

    answer = _run_cli(
        database,
        "ask",
        "差旅住宿报销上限是多少？",
        "--collection",
        "demo",
        "--source",
        "差旅制度.md",
        "--format",
        "json",
    )

    assert "500 元" in answer["answer"]
    assert answer["source_scope"]["mode"] == "selected"
    assert answer["source_scope"]["document_count"] == 1
    assert answer["source_scope"]["matched_document_ids"] == [answer["sources"][0]["document_id"]]
    assert answer["source_scope"]["result_count"] == len(answer["sources"]) > 0
    assert {source["title"] for source in answer["sources"]} == {"差旅制度.md"}

    unmatched = _run_cli(
        database,
        "ask",
        "差旅住宿报销上限是多少？",
        "--collection",
        "demo",
        "--source",
        "会议室须知.md",
        "--format",
        "json",
    )

    assert "选定资料范围内未找到匹配内容" in unmatched["answer"]
    assert unmatched["sources"] == []
    assert unmatched["source_scope"]["matched_document_ids"] == []
    assert unmatched["source_scope"]["result_count"] == 0


def test_cli_reindex_replaces_passages_and_preserves_document_id(tmp_path: Path) -> None:
    from local_rag.storage import Collection

    database = tmp_path / "reindex.sqlite3"
    source = tmp_path / "reindexable.md"
    source.write_text("The old policy requires a cobalt receipt code.", encoding="utf-8")
    imported = _run_cli(database, "collection", "add", "demo", str(source))
    assert imported["imported"] == 1

    collection = Collection(database).for_collection("demo")
    before = collection.document_record(source)
    assert before is not None
    old_document_id = before["id"]
    assert collection.search("cobalt receipt")

    source.write_text("The revised policy requires a verdant approval token.", encoding="utf-8")
    reindexed = _run_cli(
        database, "collection", "reindex", "demo", str(source)
    )

    assert reindexed["imported"] == 1
    assert reindexed["unchanged"] == 0
    assert reindexed["errors"] == []
    restored_collection = Collection(database).for_collection("demo")
    after = restored_collection.document_record(source)
    assert after is not None
    assert after["id"] == old_document_id
    passages = restored_collection.document_passages(old_document_id)
    assert len(passages) == 1
    assert "verdant approval token" in passages[0].content
    assert restored_collection.search("cobalt receipt") == []
    assert restored_collection.search("verdant approval")
