"""Command-line interface for persistent question-set answer runs."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from local_rag.ingest import import_path
from local_rag.storage import Collection
from local_rag.web import database_path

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
        raise ValueError(f"Collection '{name}' does not exist")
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
            raise ValueError(f"Could not import collection documents: {result['errors']}")
        return selected
    return _collection(database, value)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="batch-answers", description="Answer a question set from a managed document collection")
    commands = parser.add_subparsers(dest="command", required=True)

    run_parser = commands.add_parser("run", help="Run a YAML or JSON question set")
    run_parser.add_argument("questions", type=Path, help="Question set file")
    run_parser.add_argument("--collection", required=True, help="Managed collection name or documents directory")
    run_parser.add_argument("--offline", action="store_true", help="Use local extractive answers without a model endpoint")
    run_parser.add_argument("--export", type=Path, help="Write Markdown, CSV, or HTML according to the output extension")

    list_parser = commands.add_parser("list", help="List saved runs for one collection")
    list_parser.add_argument("--collection", required=True, help="Managed collection name")

    rerun_parser = commands.add_parser("rerun", help="Rerun one saved question")
    rerun_parser.add_argument("run_id")
    rerun_parser.add_argument("question", type=int, help="One-based question row number")
    rerun_parser.add_argument("--collection", required=True, help="Managed collection name")
    rerun_parser.add_argument("--offline", action="store_true", help="Use local extractive answers without a model endpoint")
    rerun_parser.add_argument("--export", type=Path, help="Write the updated run as Markdown, CSV, or HTML")

    export_parser = commands.add_parser("export", help="Export a saved run")
    export_parser.add_argument("run_id")
    export_parser.add_argument("--collection", required=True, help="Managed collection name")
    export_parser.add_argument("--format", choices=("md", "markdown", "csv", "html"), required=True)
    export_parser.add_argument("--out", type=Path, required=True)
    return parser


def _write_export(run: dict[str, Any], destination: Path, selected_format: str | None = None) -> None:
    suffix = selected_format or destination.suffix.lower().lstrip(".")
    content = export_run(run, suffix)
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(content, encoding="utf-8")
    print(f"Wrote {destination}")


def _print_run(run: dict[str, Any]) -> None:
    unanswered = 0
    print(f"Run {run['id']} · {run['name']} · collection {run['collection']}")
    for index, item in enumerate(run["items"], start=1):
        print(f"\n{index}. {item['question']}")
        print(item["answer"])
        if item.get("unanswered"):
            unanswered += 1
            print("State: Unanswered")
            continue
        confidence = round(float(item.get("confidence") or 0) * 100)
        print(f"Confidence: {confidence}%")
        for citation_index, source in enumerate(item.get("sources", []), start=1):
            title = source.get("title", "Source")
            location = source.get("location", "Passage")
            page = f" · page {source['page']}" if source.get("page") else ""
            print(f"  [{citation_index}] {title} · {location}{page} · {source.get('url', '')}")
    answered = len(run["items"]) - unanswered
    print(f"\n{answered} answered · {unanswered} unanswered")


def main(argv: list[str] | None = None) -> None:
    parser = _parser()
    args = parser.parse_args(argv)
    database = Collection(database_path())

    try:
        if args.command == "run":
            if not args.questions.is_file():
                raise ValueError(f"Question set file does not exist: {args.questions}")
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
                raise ValueError(f"Batch run '{args.run_id}' was not found")
            _write_export(run, args.out, args.format)
    except (TypeError, ValueError) as error:
        parser.error(str(error))
