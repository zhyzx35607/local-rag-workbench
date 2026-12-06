"""Command-line interface for persistent question-set answer runs."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from local_rag.ingest import import_path
from local_rag.storage import Collection
from local_rag.web import database_path
from rag_workbench.cli_i18n import ChineseArgumentParser

from .core import (
    export_run,
    get_run,
    list_runs,
    parse_question_set,
    rerun_question,
    run_batch,
)


def _collection(database: Collection, name: str) -> Collection:
    names = {item["name"] for item in database.list_collections()}
    if name not in names:
        raise ValueError(f"资料集“{name}”不存在")
    return database.for_collection(name)


def _run_collection(database: Collection, value: str) -> Collection:
    directory = Path(value).expanduser()
    if directory.is_dir():
        name = directory.name
        names = {item["name"] for item in database.list_collections()}
        if name not in names:
            database.create_collection(name)
        selected = database.for_collection(name)
        result = import_path(selected, directory)
        if result.get("errors"):
            raise ValueError(f"无法导入资料集中的文件：{result['errors']}")
        return selected
    return _collection(database, value)


def _parser() -> argparse.ArgumentParser:
    parser = ChineseArgumentParser(prog="batch-answers", description="根据资料集回答问题清单并保存引用")
    commands = parser.add_subparsers(dest="command", required=True, parser_class=ChineseArgumentParser)

    run_parser = commands.add_parser("run", help="运行 YAML 或 JSON 格式的问题清单")
    run_parser.add_argument("questions", type=Path, help="问题清单文件")
    run_parser.add_argument("--collection", required=True, help="托管资料集名称或资料目录")
    run_parser.add_argument("--offline", action="store_true", help="仅使用本地摘录式回答，不调用模型服务")
    run_parser.add_argument("--export", type=Path, help="根据文件扩展名导出 Markdown、CSV 或 HTML")

    list_parser = commands.add_parser("list", help="列出资料集已保存的运行记录")
    list_parser.add_argument("--collection", required=True, help="托管资料集名称")

    rerun_parser = commands.add_parser("rerun", help="重新回答某条已保存的问题")
    rerun_parser.add_argument("run_id")
    rerun_parser.add_argument("question", type=int, help="问题序号，从 1 开始")
    rerun_parser.add_argument("--collection", required=True, help="托管资料集名称")
    rerun_parser.add_argument("--offline", action="store_true", help="仅使用本地摘录式回答，不调用模型服务")
    rerun_parser.add_argument("--export", type=Path, help="将更新后的记录导出为 Markdown、CSV 或 HTML")

    export_parser = commands.add_parser("export", help="导出已保存的运行记录")
    export_parser.add_argument("run_id", help="运行记录编号")
    export_parser.add_argument("--collection", required=True, help="托管资料集名称")
    export_parser.add_argument("--format", choices=("md", "markdown", "csv", "html"), required=True)
    export_parser.add_argument("--out", type=Path, required=True, help="导出文件路径")
    return parser


def _write_export(run: dict[str, Any], destination: Path, selected_format: str | None = None) -> None:
    suffix = selected_format or destination.suffix.lower().lstrip(".")
    content = export_run(run, suffix)
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(content, encoding="utf-8")
    print(f"已写入 {destination}")


def _print_run(run: dict[str, Any]) -> None:
    unanswered = 0
    print(f"运行记录 {run['id']} · {run['name']} · 资料集 {run['collection']}")
    for index, item in enumerate(run["items"], start=1):
        print(f"\n{index}. {item['question']}")
        print(item["answer"])
        if item.get("unanswered"):
            unanswered += 1
            print("状态：未回答")
            continue
        confidence = round(float(item.get("confidence") or 0) * 100)
        print(f"置信度：{confidence}%")
        for citation_index, source in enumerate(item.get("sources", []), start=1):
            title = source.get("title", "来源")
            location = source.get("location", "原文片段")
            page = f" · 第 {source['page']} 页" if source.get("page") else ""
            print(f"  [{citation_index}] {title} · {location}{page} · {source.get('url', '')}")
    answered = len(run["items"]) - unanswered
    print(f"\n已回答 {answered} 条 · 未回答 {unanswered} 条")


def main(argv: list[str] | None = None) -> None:
    parser = _parser()
    args = parser.parse_args(argv)
    database = Collection(database_path())

    try:
        if args.command == "run":
            if not args.questions.is_file():
                raise ValueError(f"问题清单文件不存在：{args.questions}")
            question_set = parse_question_set(args.questions.read_text(encoding="utf-8"), args.questions.name)
            selected = _run_collection(database, args.collection)
            run = run_batch(selected, question_set["questions"], name=question_set["name"], offline=args.offline)
            _print_run(run)
            if args.export:
                _write_export(run, args.export)
        elif args.command == "list":
            selected = _collection(database, args.collection)
            print(json.dumps(list_runs(selected), indent=2, ensure_ascii=False))
        elif args.command == "rerun":
            selected = _collection(database, args.collection)
            run = rerun_question(selected, args.run_id, args.question - 1, offline=args.offline)
            _print_run(run)
            if args.export:
                _write_export(run, args.export)
        elif args.command == "export":
            selected = _collection(database, args.collection)
            run = get_run(selected, args.run_id)
            if run is None:
                raise ValueError(f"找不到运行记录“{args.run_id}”")
            _write_export(run, args.out, args.format)
    except (TypeError, ValueError) as error:
        parser.error(str(error))
