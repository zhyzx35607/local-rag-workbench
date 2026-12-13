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
