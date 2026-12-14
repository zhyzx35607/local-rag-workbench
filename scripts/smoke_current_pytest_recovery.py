#!/usr/bin/env python3
"""通过真实 CLI 验证批量导入的单文件失败恢复和立即问答。"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
RECOVERY_TOKEN = "currentpytestrecoverymarker"


def run_cli(environment: dict[str, str], *arguments: str) -> str:
    result = subprocess.run(
        [sys.executable, "-m", "local_rag.cli", *arguments],
        cwd=ROOT,
        env=environment,
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode:
        detail = "\n".join(
            part.strip() for part in (result.stdout, result.stderr) if part.strip()
        )
        raise RuntimeError(
            f"命令 {' '.join(arguments)} 执行失败（退出码 {result.returncode}）：\n{detail}"
        )
    return result.stdout


def run_json_cli(environment: dict[str, str], *arguments: str) -> dict[str, object]:
    output = run_cli(environment, *arguments)
    try:
        result = json.loads(output)
    except json.JSONDecodeError as error:
        raise RuntimeError(
            f"命令 {' '.join(arguments)} 未返回有效 JSON：{output}"
        ) from error
    if not isinstance(result, dict):
        raise RuntimeError(
            f"命令 {' '.join(arguments)} 未返回 JSON 对象：{result!r}"
        )
    return result


def clean_model_environment(environment: dict[str, str]) -> None:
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


def verify_import(environment: dict[str, str], folder: Path, marker: Path) -> dict[str, object]:
    result = run_json_cli(environment, "import", str(folder))
    expected_statuses = {
        "01-marker.txt": "added",
        "02-empty.txt": "failed",
        "03-follow-up.md": "added",
    }
    rows = result.get("results")
    if not isinstance(rows, list):
        raise RuntimeError(f"导入结果缺少逐文件 results：{result}")
    statuses = {
        str(row.get("path")): row.get("status")
        for row in rows
        if isinstance(row, dict)
    }
    if statuses != expected_statuses:
        raise RuntimeError(f"逐文件导入状态不符合预期：{statuses!r}，完整结果：{result}")

    expected_counts = {
        "sync": True,
        "added": 2,
        "updated": 0,
        "deleted": 0,
        "imported": 2,
        "unchanged": 0,
        "failed": 1,
        "documents": 2,
    }
    for name, expected in expected_counts.items():
        if result.get(name) != expected:
            raise RuntimeError(
                f"批量导入字段 {name!r} 应为 {expected!r}，实际结果：{result}"
            )

    errors = result.get("errors")
    error_paths = [
        error.get("path")
        for error in errors
        if isinstance(error, dict)
    ] if isinstance(errors, list) else None
    if error_paths != ["02-empty.txt"]:
        raise RuntimeError(f"失败文件记录不符合预期：{errors!r}")
    if not marker.is_file():
        raise RuntimeError(f"测试资料未创建：{marker}")
    return result


def verify_answer(environment: dict[str, str], marker: Path) -> dict[str, object]:
    question = f"What does the {RECOVERY_TOKEN} marker confirm?"
    result = run_json_cli(
        environment,
        "ask",
        "--collection",
        "default",
        "--format",
        "json",
        question,
    )
    answer = result.get("answer")
    if not isinstance(answer, str) or RECOVERY_TOKEN not in answer:
        raise RuntimeError(f"问答未返回导入资料中的可见回答：{result}")

    sources = result.get("sources")
    if not isinstance(sources, list) or not sources:
        raise RuntimeError(f"问答未返回来源：{result}")
    marker_path = marker.resolve()
    matching_sources = []
    for source in sources:
        if not isinstance(source, dict):
            continue
        source_path = source.get("file") or source.get("path")
        document_id = source.get("document_id")
        if (
            source_path
            and Path(str(source_path)).resolve() == marker_path
            and RECOVERY_TOKEN in str(source.get("excerpt", ""))
            and isinstance(document_id, int)
            and document_id > 0
        ):
            matching_sources.append(source)
    if not matching_sources:
        raise RuntimeError(f"问答来源没有指向本次成功导入的文件：{sources}")
    if result.get("collection") != "default":
        raise RuntimeError(f"问答返回了错误的资料集：{result}")
    return result


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="current-pytest-recovery-") as temporary:
        work = Path(temporary)
        folder = work / "batch-input"
        folder.mkdir()
        marker = folder / "01-marker.txt"
        marker.write_text(
            "The currentpytestrecoverymarker confirms that successful files "
            "remain searchable after a sibling import failure.\n",
            encoding="utf-8",
        )
        (folder / "02-empty.txt").touch()
        (folder / "03-follow-up.md").write_text(
            "A second successful file proves processing continues after the failure.\n",
            encoding="utf-8",
        )

        environment = os.environ.copy()
        environment["LOCAL_RAG_DB"] = str(work / "collection.sqlite3")
        clean_model_environment(environment)
        imported = verify_import(environment, folder, marker)
        answer = verify_answer(environment, marker)
        print(
            json.dumps(
                {
                    "import": {
                        "added": imported["added"],
                        "failed": imported["failed"],
                        "documents": imported["documents"],
                    },
                    "answer": answer["answer"],
                    "source": marker.name,
                },
                ensure_ascii=False,
            ),
            flush=True,
        )
    print("通过：真实 CLI 在单文件失败后继续导入，并立即返回可见回答及正确来源。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
