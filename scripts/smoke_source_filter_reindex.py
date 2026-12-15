#!/usr/bin/env python3
"""Exercise source filtering and single-document reindexing through the CLI."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
COLLECTION = "source-filter-reindex-smoke"
TARGET_NAME = "current-details.md"
NEIGHBOR_NAME = "neighbor-details.md"
COMMON_TERM = "sourcefiltercommon"
OLD_TERM = "legacytokensaffron"
NEW_TERM = "refreshedtokensaffron"


def run_cli(command: list[str], environment: dict[str, str]) -> str:
    result = subprocess.run(
        [sys.executable, "-m", "local_rag.cli", *command],
        check=True,
        capture_output=True,
        text=True,
        env=environment,
        cwd=ROOT,
    )
    return result.stdout


def ask(
    environment: dict[str, str],
    question: str,
    *filters: str,
) -> dict[str, object]:
    output = run_cli(
        ["ask", COLLECTION, question, "--format", "json", *filters],
        environment,
    )
    return json.loads(output)


def source_titles(answer: dict[str, object]) -> set[str]:
    return {
        str(source["title"])
        for source in answer.get("sources", [])
        if isinstance(source, dict) and source.get("title")
    }


def main() -> None:
    with tempfile.TemporaryDirectory(prefix="local-rag-source-filter-reindex-") as temporary:
        temporary_path = Path(temporary)
        target = temporary_path / TARGET_NAME
        neighbor = temporary_path / NEIGHBOR_NAME
        target.write_text(
            "# Current details\n\n"
            f"This {COMMON_TERM} entry describes {OLD_TERM} for the first indexing pass.\n",
            encoding="utf-8",
        )
        neighbor.write_text(
            "# Neighbor details\n\n"
            f"This {COMMON_TERM} entry describes harborlight for another department.\n",
            encoding="utf-8",
        )

        environment = os.environ.copy()
        environment["LOCAL_RAG_DB"] = str(temporary_path / "collection.sqlite3")
        for key in (
            "LOCAL_RAG_BASE_URL",
            "LOCAL_RAG_MODEL",
            "LOCAL_RAG_API_KEY",
            "OPENAI_BASE_URL",
            "OPENAI_API_BASE",
            "OPENAI_MODEL",
            "OPENAI_API_KEY",
        ):
            environment.pop(key, None)

        run_cli(["collection", "create", COLLECTION], environment)
        for document in (target, neighbor):
            result = json.loads(
                run_cli(["collection", "add", COLLECTION, str(document)], environment)
            )
            if result["imported"] != 1:
                raise RuntimeError(f"资料导入失败：{document.name}：{result}")

        unfiltered = ask(environment, f"What is {COMMON_TERM}?")
        expected_titles = {TARGET_NAME, NEIGHBOR_NAME}
        if source_titles(unfiltered) != expected_titles:
            raise RuntimeError(f"未筛选问答没有命中两份资料：{unfiltered}")

        filtered = ask(environment, f"What is {COMMON_TERM}?", "--source", TARGET_NAME)
        filtered_sources = [source for source in filtered.get("sources", []) if isinstance(source, dict)]
        if (
            source_titles(filtered) != {TARGET_NAME}
            or len(filtered_sources) != 1
            or filtered_sources[0].get("title") != TARGET_NAME
            or filtered_sources[0].get("location") != "Heading: Current details · line 3"
        ):
            raise RuntimeError(f"来源限定没有只返回所选资料：{filtered}")

        target.write_text(
            "# Updated details\n\n"
            f"This {COMMON_TERM} entry describes {NEW_TERM} after the forced reindex.\n",
            encoding="utf-8",
        )
        reindexed = json.loads(
            run_cli(["collection", "reindex", COLLECTION, str(target)], environment)
        )
        if reindexed["imported"] != 1 or reindexed["unchanged"] != 0:
            raise RuntimeError(f"单份资料没有强制重新建立索引：{reindexed}")

        updated = ask(environment, f"What is {NEW_TERM}?")
        updated_sources = [source for source in updated.get("sources", []) if isinstance(source, dict)]
        if not updated_sources or not any(
            source.get("title") == TARGET_NAME and NEW_TERM in str(source.get("excerpt", ""))
            for source in updated_sources
        ):
            raise RuntimeError(f"重新索引后无法检索新内容及其文件名：{updated}")
        citation = next(
            source
            for source in updated_sources
            if source.get("title") == TARGET_NAME and NEW_TERM in str(source.get("excerpt", ""))
        )
        if citation.get("location") != "Heading: Updated details · line 3":
            raise RuntimeError(f"新引用缺少更新后的标题或行号定位：{citation}")

        stale = ask(environment, f"What is {OLD_TERM}?")
        if stale.get("sources"):
            raise RuntimeError(f"重新索引后仍能检索已删除的旧内容：{stale}")

    print("已通过 CLI 验证来源筛选、单份资料重新索引、新旧内容替换及引用文件名和行号定位。")


if __name__ == "__main__":
    main()
