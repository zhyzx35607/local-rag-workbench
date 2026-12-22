from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

from local_rag.cli import _parser
from local_rag.ingest import import_path
from local_rag.storage import Collection


ROOT = Path(__file__).resolve().parents[1]


def _run_cli(database: Path, *arguments: str) -> subprocess.CompletedProcess[str]:
    environment = os.environ.copy()
    environment["LOCAL_RAG_DB"] = str(database)
    return subprocess.run(
        [sys.executable, "-m", "local_rag.cli", *arguments],
        capture_output=True,
        cwd=ROOT,
        env=environment,
        text=True,
    )


@pytest.fixture
def search_documents(tmp_path: Path) -> tuple[Path, dict[str, Path]]:
    database = tmp_path / "search-scope.sqlite3"
    collection = Collection(database)
    collection.create_collection("demo")
    documents = {}
    for title, content in (
        ("差旅制度.md", "差旅住宿报销上限为 500 元。"),
        ("旧版差旅制度.md", "差旅住宿报销上限为 300 元。"),
        ("会议室须知.md", "会议室预约需提前一天申请。"),
        ("默认资料.md", "差旅住宿报销上限为 100 元。"),
    ):
        source = tmp_path / title
        source.write_text(content, encoding="utf-8")
        target = collection if title == "默认资料.md" else collection.for_collection("demo")
        import_path(target, source)
        documents[title] = source
    return database, documents


def test_search_parser_accepts_collection_and_repeatable_sources() -> None:
    arguments = _parser().parse_args([
        "search", "差旅", "住宿", "--collection", "demo",
        "--source", "差旅制度.md", "--source", "/tmp/旧版差旅制度.md",
    ])

    assert arguments.query == ["差旅", "住宿"]
    assert arguments.collection == "demo"
    assert arguments.source == ["差旅制度.md", "/tmp/旧版差旅制度.md"]


def test_search_parser_allows_markdown_without_an_output_path() -> None:
    arguments = _parser().parse_args(["search", "差旅", "--markdown"])

    assert arguments.markdown == Path("-")


def test_search_parser_keeps_explicit_markdown_output_path() -> None:
    arguments = _parser().parse_args(["search", "差旅", "--out", "evidence.md"])

    assert arguments.markdown == Path("evidence.md")


def test_search_parser_accepts_chinese_markdown_export_option() -> None:
    arguments = _parser().parse_args(["search", "差旅", "--导出", "evidence.md"])

    assert arguments.markdown == Path("evidence.md")


def test_search_help_describes_collection_and_selected_sources(tmp_path: Path) -> None:
    result = _run_cli(tmp_path / "help.sqlite3", "search", "--help")

    assert result.returncode == 0
    assert "--collection" in result.stdout
    assert "--source" in result.stdout
    assert "--导出" in result.stdout
    assert "默认为 default" in result.stdout
    assert "可重复选择多份资料" in result.stdout
    assert "将本次检索结果及范围导出为 Markdown" in result.stdout
    assert "省略时写入标准输出" in result.stdout


def test_search_limits_results_to_selected_sources(search_documents) -> None:
    database, documents = search_documents
    selected = _run_cli(
        database, "search", "差旅住宿报销上限", "--collection", "demo",
        "--source", "差旅制度.md",
    )

    assert selected.returncode == 0
    assert "检索范围：仅所选 1 份资料（差旅制度.md）" in selected.stdout
    assert "500 元" in selected.stdout
    assert "300 元" not in selected.stdout
    assert "100 元" not in selected.stdout

    combined = _run_cli(
        database, "search", "差旅住宿报销上限", "--collection", "demo",
        "--source", "差旅制度.md", "--source", str(documents["旧版差旅制度.md"]),
    )

    assert combined.returncode == 0
    assert "检索范围：仅所选 2 份资料" in combined.stdout
    assert "500 元" in combined.stdout
    assert "300 元" in combined.stdout
    assert "100 元" not in combined.stdout


def test_search_matches_relative_source_path(search_documents) -> None:
    database, documents = search_documents
    relative_source = os.path.relpath(documents["旧版差旅制度.md"], ROOT)
    result = _run_cli(
        database, "search", "差旅住宿报销上限", "--collection", "demo",
        "--source", relative_source,
    )

    assert result.returncode == 0
    assert "检索范围：仅所选 1 份资料（旧版差旅制度.md）" in result.stdout
    assert "300 元" in result.stdout
    assert "500 元" not in result.stdout


def test_search_matches_literal_tilde_in_document_title(tmp_path: Path) -> None:
    database = tmp_path / "search-scope.sqlite3"
    title = "~ 差旅制度"
    Collection(database).add_document(
        str(tmp_path / "policy.md"), title, "md", [("差旅住宿报销上限为 500 元。", "第 1 段")],
    )

    result = _run_cli(database, "search", "差旅住宿报销上限", "--source", title)

    assert result.returncode == 0, result.stderr
    assert f"检索范围：仅所选 1 份资料（{title}）" in result.stdout
    assert "500 元" in result.stdout


def test_search_selected_source_no_hits_does_not_expand_scope(search_documents) -> None:
    database, _ = search_documents
    result = _run_cli(
        database, "search", "差旅住宿报销上限", "--collection", "demo",
        "--source", "会议室须知.md",
    )

    assert result.returncode == 0
    assert "检索范围：仅所选 1 份资料（会议室须知.md）" in result.stdout
    assert result.stdout.strip().endswith("仅在所选资料中检索，没有匹配的原文片段。")
    assert "500 元" not in result.stdout
    assert "300 元" not in result.stdout
    assert "100 元" not in result.stdout


def test_search_markdown_without_path_writes_only_markdown_to_stdout(search_documents) -> None:
    database, _ = search_documents
    result = _run_cli(
        database, "search", "差旅住宿报销上限", "--collection", "demo",
        "--source", "差旅制度.md", "--markdown",
    )

    assert result.returncode == 0, result.stderr
    assert result.stdout.startswith("# 搜索片段导出\n")
    assert "查询词" in result.stdout
    assert "检索摘录写入" not in result.stdout
    assert "500 元" in result.stdout


def test_search_markdown_path_writes_file_and_prints_chinese_success(search_documents) -> None:
    database, _ = search_documents
    output = database.parent / "exports" / "evidence.md"
    result = _run_cli(
        database, "search", "差旅住宿报销上限", "--collection", "demo",
        "--source", "差旅制度.md", "--markdown", str(output),
    )

    assert result.returncode == 0, result.stderr
    assert output.exists()
    assert output.read_text(encoding="utf-8").startswith("# 搜索片段导出\n")
    assert f"已将检索摘录写入 {output}" in result.stdout
    assert "检索范围：" not in result.stdout


def test_search_without_source_keeps_default_collection_scope(search_documents) -> None:
    database, _ = search_documents
    result = _run_cli(database, "search", "差旅住宿报销上限")

    assert result.returncode == 0
    assert "100 元" in result.stdout
    assert "500 元" not in result.stdout
    assert "300 元" not in result.stdout


def test_search_unknown_source_fails_without_searching_other_documents(search_documents) -> None:
    database, _ = search_documents
    result = _run_cli(
        database, "search", "差旅住宿报销上限", "--collection", "demo",
        "--source", "不存在.md",
    )

    assert result.returncode != 0
    assert "未能唯一匹配一份文档" in result.stderr
    assert result.stdout == ""
