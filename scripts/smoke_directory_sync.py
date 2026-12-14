#!/usr/bin/env python3
"""Use the real CLI to verify directory sync and collection isolation offline."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
COLLECTION = "目录同步冒烟验证"
OLD_TOKEN = "quartzfalconinitial"
NEW_TOKEN = "cobaltorbitrevised"
REMOVED_TOKEN = "saffronbadgerremoved"
UNCHANGED_TOKEN = "cedarmeadowsteady"
ADDED_TOKEN = "indigocraneadded"
OUTSIDE_TOKEN = "silverotteroutside"
DEFAULT_OLD_TOKEN = "ambertulipdefaultold"
DEFAULT_NEW_TOKEN = "violetotterdefaultnew"
DEFAULT_REMOVED_TOKEN = "bronzeherondefaultremoved"


def cli_command() -> list[str]:
    return [sys.executable, "-m", "local_rag.cli"]


def run_cli(environment: dict[str, str], *arguments: str) -> str:
    result = subprocess.run(
        [*cli_command(), *arguments],
        cwd=ROOT,
        env=environment,
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode:
        detail = "\n".join(part.strip() for part in (result.stdout, result.stderr) if part.strip())
        raise RuntimeError(f"命令 {' '.join(arguments)} 执行失败：{detail}")
    return result.stdout


def run_json_cli(environment: dict[str, str], *arguments: str) -> dict[str, object]:
    output = run_cli(environment, *arguments)
    try:
        result = json.loads(output)
    except json.JSONDecodeError as error:
        raise RuntimeError(f"命令 {' '.join(arguments)} 未返回有效 JSON：{output}") from error
    if not isinstance(result, dict):
        raise RuntimeError(f"命令 {' '.join(arguments)} 未返回 JSON 对象：{result!r}")
    return result


def check_counts(result: dict[str, object], stage: str, **expected: int) -> None:
    errors = result.get("errors")
    if errors or result.get("failed", 0):
        raise RuntimeError(f"{stage}存在失败文件：{result}")
    for name, count in expected.items():
        if result.get(name) != count:
            raise RuntimeError(f"{stage}的 {name} 应为 {count}：{result}")
    print(json.dumps({"stage": stage, **result}, ensure_ascii=False), flush=True)


def sync_directory(
    environment: dict[str, str],
    folder: Path,
    stage: str,
    **expected: int,
) -> None:
    result = run_json_cli(environment, "collection", "add", COLLECTION, str(folder))
    check_counts(result, stage, **expected)


def check_import(environment: dict[str, str], path: Path, stage: str) -> None:
    result = run_json_cli(environment, "import", str(path))
    check_counts(result, stage, imported=1, documents=1)


def check_search(
    environment: dict[str, str],
    token: str,
    path: Path | None,
    *,
    collection: str = COLLECTION,
) -> None:
    result = run_json_cli(
        environment,
        "ask",
        "--collection",
        collection,
        "--format",
        "json",
        token,
    )
    sources = result.get("sources")
    if not isinstance(sources, list):
        raise RuntimeError(f"检索没有返回来源列表：{result}")
    if path is None:
        if sources:
            raise RuntimeError(f"{collection} 中的旧内容仍能检索：{token}: {sources}")
        return
    expected_path = path.resolve()
    if not any(
        isinstance(source, dict)
        and Path(str(source.get("file", ""))).resolve() == expected_path
        and token in str(source.get("excerpt", ""))
        and source.get("collection") == collection
        for source in sources
    ):
        raise RuntimeError(f"{collection} 中没有命中 {path.name} 的实际内容 {token}：{sources}")


def verify_sync(environment: dict[str, str], work: Path) -> None:
    folder = work / "同步资料"
    nested = folder / "子目录"
    nested.mkdir(parents=True)
    updated = folder / "更新须知.md"
    removed = nested / "待删除.txt"
    unchanged = folder / "保持不变.txt"
    added = nested / "新增资料.md"
    outside = work / "同步资料-外部" / "独立资料.md"
    outside.parent.mkdir()
    updated.write_text(f"# 更新须知\n\nThe original access code is {OLD_TOKEN}.\n", encoding="utf-8")
    removed.write_text(f"The retired access code is {REMOVED_TOKEN}.\n", encoding="utf-8")
    unchanged.write_text(f"The stable access code is {UNCHANGED_TOKEN}.\n", encoding="utf-8")
    outside.write_text(f"# 独立资料\n\nThe independent access code is {OUTSIDE_TOKEN}.\n", encoding="utf-8")

    check_import(environment, removed, "导入其他知识库资料")
    imported_outside = run_json_cli(environment, "collection", "add", COLLECTION, str(outside))
    check_counts(imported_outside, "导入同步目录外资料", imported=1, documents=1)

    sync_directory(
        environment,
        folder,
        "首次同步",
        added=3,
        updated=0,
        deleted=0,
        imported=3,
        unchanged=0,
        removed=0,
        documents=4,
    )
    for token, path in (
        (OLD_TOKEN, updated),
        (REMOVED_TOKEN, removed),
        (UNCHANGED_TOKEN, unchanged),
    ):
        check_search(environment, token, path)
    check_search(environment, REMOVED_TOKEN, removed, collection="default")

    updated.write_text(
        f"# 更新须知\n\nThe replacement access code is {NEW_TOKEN}.\n",
        encoding="utf-8",
    )
    removed.unlink()
    added.write_text(
        f"# 新增资料\n\nThe new access code is {ADDED_TOKEN}.\n",
        encoding="utf-8",
    )
    sync_directory(
        environment,
        folder,
        "新增、修改与删除后同步",
        added=1,
        updated=1,
        deleted=1,
        imported=2,
        unchanged=1,
        removed=1,
        documents=4,
    )
    check_search(environment, NEW_TOKEN, updated)
    check_search(environment, ADDED_TOKEN, added)
    check_search(environment, UNCHANGED_TOKEN, unchanged)
    check_search(environment, OLD_TOKEN, None)
    check_search(environment, REMOVED_TOKEN, None)
    check_search(environment, OUTSIDE_TOKEN, outside)
    check_search(environment, REMOVED_TOKEN, removed, collection="default")

    sync_directory(
        environment,
        folder,
        "变更后重复同步",
        added=0,
        updated=0,
        deleted=0,
        imported=0,
        unchanged=3,
        removed=0,
        documents=4,
    )

    for path in (updated, unchanged, added):
        path.unlink()
    sync_directory(
        environment,
        folder,
        "清空目录后同步",
        added=0,
        updated=0,
        deleted=3,
        imported=0,
        unchanged=0,
        removed=3,
        documents=1,
    )
    sync_directory(
        environment,
        folder,
        "空目录重复同步",
        added=0,
        updated=0,
        deleted=0,
        imported=0,
        unchanged=0,
        removed=0,
        documents=1,
    )
    for token in (OLD_TOKEN, NEW_TOKEN, REMOVED_TOKEN, UNCHANGED_TOKEN, ADDED_TOKEN):
        check_search(environment, token, None)
    check_search(environment, OUTSIDE_TOKEN, outside)
    check_search(environment, REMOVED_TOKEN, removed, collection="default")


def verify_default_directory_import(environment: dict[str, str], work: Path) -> None:
    folder = work / "默认资料集目录"
    folder.mkdir()
    revised = folder / "更新资料.md"
    retired = folder / "删除资料.txt"
    revised.write_text(f"The first revision marker is {DEFAULT_OLD_TOKEN}.\n", encoding="utf-8")
    retired.write_text(f"The retired marker is {DEFAULT_REMOVED_TOKEN}.\n", encoding="utf-8")

    first = run_json_cli(environment, "import", str(folder))
    check_counts(first, "默认资料集首次目录导入", imported=2, documents=3)
    check_search(environment, DEFAULT_OLD_TOKEN, revised, collection="default")
    check_search(environment, DEFAULT_REMOVED_TOKEN, retired, collection="default")

    revised.write_text(f"The replacement revision marker is {DEFAULT_NEW_TOKEN}.\n", encoding="utf-8")
    retired.unlink()
    result = run_json_cli(environment, "import", str(folder))
    check_counts(
        result,
        "默认资料集目录更新与删除",
        added=0,
        updated=1,
        deleted=1,
        imported=1,
        unchanged=0,
        removed=1,
        documents=2,
    )
    check_search(environment, DEFAULT_NEW_TOKEN, revised, collection="default")
    check_search(environment, DEFAULT_OLD_TOKEN, None, collection="default")
    check_search(environment, DEFAULT_REMOVED_TOKEN, None, collection="default")

    repeated = run_json_cli(environment, "import", str(folder))
    check_counts(
        repeated,
        "默认资料集目录重复导入",
        added=0,
        updated=0,
        deleted=0,
        imported=0,
        unchanged=1,
        removed=0,
        documents=2,
    )
    check_search(environment, DEFAULT_NEW_TOKEN, revised, collection="default")
    check_search(environment, DEFAULT_OLD_TOKEN, None, collection="default")
    check_search(environment, DEFAULT_REMOVED_TOKEN, None, collection="default")


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="directory-sync-smoke-") as temporary:
        work = Path(temporary)
        environment = os.environ.copy()
        environment["LOCAL_RAG_DB"] = str(work / "collection.sqlite3")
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
        verify_sync(environment, work)
        verify_default_directory_import(environment, work)
    print("通过：真实 CLI 目录同步、重复跳过、内容更新、删除清理及目录和资料集隔离。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
