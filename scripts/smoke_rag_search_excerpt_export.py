#!/usr/bin/env python3
"""通过正式 CLI 验证限定检索结果的 Markdown 证据导出。"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "examples" / "question_source_filters"
COLLECTION = "限定检索证据 Markdown 导出冒烟"
QUERY = "住宿报销上限"
SELECTED = "差旅报销制度_2025版.md"
OLD = "差旅报销制度_2024版.md"
MEETING = "会议室使用须知.md"
SELECTED_MARKDOWN = SELECTED.replace("_", r"\_")
OLD_MARKDOWN = OLD.replace("_", r"\_")
MEETING_MARKDOWN = MEETING.replace("_", r"\_")


def run_cli(environment: dict[str, str], *arguments: str) -> subprocess.CompletedProcess[str]:
    result = subprocess.run(
        [sys.executable, "-m", "local_rag.cli", *arguments],
        cwd=ROOT,
        env=environment,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=120,
    )
    if result.returncode:
        raise RuntimeError(
            "CLI 执行失败："
            f"\n$ {' '.join([sys.executable, '-m', 'local_rag.cli', *arguments])}"
            f"\nstdout:\n{result.stdout}\nstderr:\n{result.stderr}"
        )
    return result


def verify_documents(environment: dict[str, str]) -> None:
    listed = run_cli(
        environment,
        "documents",
        "--collection",
        COLLECTION,
    )
    documents: dict[str, int] = {}
    for line in listed.stdout.splitlines():
        document_id, title, path = line.split("\t", 2)
        assert int(document_id) > 0, line
        assert title not in documents, line
        assert Path(path).resolve() == (FIXTURES / title).resolve(), line
        documents[title] = int(document_id)
    assert set(documents) == {SELECTED, OLD, MEETING}, documents


def verify_selected_file_export(environment: dict[str, str], output: Path) -> None:
    result = run_cli(
        environment,
        "search",
        QUERY,
        "--collection",
        COLLECTION,
        "--source",
        SELECTED,
        "--markdown",
        str(output),
    )
    assert output.exists(), output
    assert result.stdout.strip() == f"已将检索摘录写入 {output}", result.stdout
    assert "检索范围" not in result.stdout, result.stdout

    markdown = output.read_text(encoding="utf-8")
    for expected in (
        "# 搜索片段导出",
        f"**查询词：** {QUERY}",
        "范围：已选择的资料",
        "文档数：1",
        SELECTED_MARKDOWN,
        "- 定位：",
        "#### 命中原文",
        "```",
        "500 元",
        "/source/",
    ):
        assert expected in markdown, expected
    for unexpected in ("300 元", OLD_MARKDOWN, MEETING_MARKDOWN):
        assert unexpected not in markdown, unexpected


def verify_stdout_export(environment: dict[str, str]) -> None:
    result = run_cli(
        environment,
        "search",
        QUERY,
        "--collection",
        COLLECTION,
        "--source",
        SELECTED,
        "--markdown",
    )
    assert result.stdout.startswith("# 搜索片段导出\n"), result.stdout
    for expected in (QUERY, "范围：已选择的资料", "文档数：1", "500 元"):
        assert expected in result.stdout, expected
    assert "已将检索摘录写入" not in result.stdout, result.stdout


def verify_empty_selected_export(environment: dict[str, str], output: Path) -> None:
    result = run_cli(
        environment,
        "search",
        QUERY,
        "--collection",
        COLLECTION,
        "--source",
        MEETING,
        "--markdown",
        str(output),
    )
    assert output.exists(), output
    assert result.stdout.strip() == f"已将检索摘录写入 {output}", result.stdout

    markdown = output.read_text(encoding="utf-8")
    for expected in (
        "范围：已选择的资料",
        "文档数：1",
        MEETING_MARKDOWN,
        "## 命中片段（0）",
        "当前检索范围内没有匹配的原文片段。",
    ):
        assert expected in markdown, expected
    for unexpected in (SELECTED_MARKDOWN, OLD_MARKDOWN, "500 元", "300 元"):
        assert unexpected not in markdown, unexpected


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="smoke-rag-search-excerpt-export-") as temporary:
        work = Path(temporary)
        environment = os.environ.copy()
        environment["LOCAL_RAG_DB"] = str(work / "workbench.sqlite3")

        created = json.loads(run_cli(environment, "collection", "create", COLLECTION).stdout)
        assert created["name"] == COLLECTION, created
        imported = json.loads(
            run_cli(environment, "collection", "add", COLLECTION, str(FIXTURES)).stdout
        )
        assert imported.get("imported") == 3, imported
        assert not imported.get("errors"), imported
        verify_documents(environment)
        verify_selected_file_export(environment, work / "selected.md")
        verify_stdout_export(environment)
        verify_empty_selected_export(environment, work / "empty.md")

    print("通过：真实 CLI 验证限定资料 Markdown 导出、标准输出导出和限定范围零命中。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
