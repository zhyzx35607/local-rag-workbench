"""Command-line entry point for the local RAG workspace."""

from __future__ import annotations

import argparse
import json
import sys
import threading
import webbrowser
from pathlib import Path

from .answer import answer_question
from .ingest import import_path
from .storage import Collection
from .web import create_app, database_path, seed_demo


def _progress(current: str, completed: int, total: int) -> None:
    if completed:
        print(f"Processed {completed}/{total}: {current}", file=sys.stderr, flush=True)


def _print_answer(result: dict[str, object]) -> None:
    mode = result["mode"]
    label = "LLM answer" if mode == "llm" else "Extractive answer"
    print(f"{label}:\n{result['answer']}")
    if result.get("notice"):
        print(f"\n{result['notice']}")
    for index, source in enumerate(result.get("sources", []), start=1):
        print(f"[{index}] {source['title']} · {source['location']} · {source['url']}")


def _collection(database: Collection, name: str, *, create: bool = False) -> Collection:
    names = {item["name"] for item in database.list_collections()}
    if name not in names:
        if not create:
            raise ValueError(f"Collection '{name}' does not exist")
        database.create_collection(name)
    return database.for_collection(name)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="rag-workbench", description="Local document search and Q&A")
    commands = parser.add_subparsers(dest="command", required=True)

    serve_parser = commands.add_parser("serve", help="Start the browser workspace")
    serve_parser.add_argument("--demo", action="store_true", help="Import bundled sample documents into the default collection")
    serve_parser.add_argument("--host", default="127.0.0.1")
    serve_parser.add_argument("--port", type=int, default=8000)
    serve_parser.add_argument("--no-browser", action="store_true", help="Do not open the browser automatically")

    import_parser = commands.add_parser("import", help="Import a PDF, Markdown, or text file or folder into the default collection")
    import_parser.add_argument("path", type=Path)

    search_parser = commands.add_parser("search", help="Search passages in the default collection")
    search_parser.add_argument("query", nargs="+")

    ask_parser = commands.add_parser("ask", help="Ask about a collection (or the default collection)")
    ask_parser.add_argument("question", nargs="+")
    ask_parser.add_argument("--collection", help="Collection name; the positional form `ask NAME QUESTION` also works")
    ask_parser.add_argument("--format", choices=("text", "json"), default="text")
    ask_parser.add_argument("--file", help="Limit evidence to a filename or path")
    ask_parser.add_argument("--type", dest="file_type", help="Limit evidence to a file extension such as md or pdf")
    ask_parser.add_argument("--after", "--modified-after", dest="modified_after", help="Include files modified on or after this date (YYYY-MM-DD)")
    ask_parser.add_argument("--before", "--modified-before", dest="modified_before", help="Include files modified on or before this date (YYYY-MM-DD)")

    collection_parser = commands.add_parser("collection", help="Manage named document collections")
    collection_commands = collection_parser.add_subparsers(dest="collection_command", required=True)
    collection_commands.add_parser("list", help="List collections")
    create_parser = collection_commands.add_parser("create", help="Create an empty collection")
    create_parser.add_argument("name")
    rename_parser = collection_commands.add_parser("rename", help="Rename a collection")
    rename_parser.add_argument("old_name")
    rename_parser.add_argument("new_name")
    delete_parser = collection_commands.add_parser("delete", help="Delete a collection and its indexed documents")
    delete_parser.add_argument("name")
    add_parser = collection_commands.add_parser("add", help="Import or refresh files in a collection")
    add_parser.add_argument("name")
    add_parser.add_argument("path", type=Path)
    remove_parser = collection_commands.add_parser("remove", help="Remove a document from a collection")
    remove_parser.add_argument("name")
    remove_parser.add_argument("path")
    return parser


def main() -> None:
    parser = _parser()
    args = parser.parse_args()
    database = Collection(database_path())

    try:
        if args.command == "serve":
            if args.demo:
                seeded = seed_demo(database)
                if seeded["imported"]:
                    print(f"Loaded {seeded['imported']} demo documents into the default collection.")
            import uvicorn

            if not args.no_browser:
                browser_host = "127.0.0.1" if args.host in {"0.0.0.0", "::"} else args.host
                url = f"http://{browser_host}:{args.port}"
                threading.Timer(0.8, lambda: webbrowser.open(url)).start()
            uvicorn.run(create_app(), host=args.host, port=args.port)
        elif args.command == "import":
            print(json.dumps(import_path(database, args.path, _progress), indent=2))
        elif args.command == "search":
            query = " ".join(args.query)
            results = database.search(query)
            for result in results:
                excerpt = result.content[:320].replace("\n", " ")
                print(f"{result.title} · {result.location}\n{excerpt}\n")
            if not results:
                print("No matching passages.")
        elif args.command == "ask":
            names = {item["name"] for item in database.list_collections()}
            collection_name = args.collection or "default"
            question_parts = args.question
            if args.collection is None and len(question_parts) > 1 and question_parts[0] in names:
                collection_name = question_parts[0]
                question_parts = question_parts[1:]
            if not question_parts:
                parser.error("ask requires a question")
            selected = database.for_collection(collection_name)
            result = answer_question(
                selected,
                " ".join(question_parts),
                file=args.file,
                file_type=args.file_type,
                modified_after=args.modified_after,
                modified_before=args.modified_before,
            )
            if args.format == "json":
                print(json.dumps(result, indent=2))
            else:
                _print_answer(result)
        elif args.command == "collection":
            if args.collection_command == "list":
                print(json.dumps(database.list_collections(), indent=2))
            elif args.collection_command == "create":
                print(json.dumps(database.create_collection(args.name), indent=2))
            elif args.collection_command == "rename":
                print(json.dumps(database.rename_collection(args.old_name, args.new_name), indent=2))
            elif args.collection_command == "delete":
                database.delete_collection(args.name)
                print(json.dumps({"deleted": args.name}))
            elif args.collection_command == "add":
                selected = _collection(database, args.name, create=True)
                print(json.dumps(import_path(selected, args.path, _progress), indent=2))
            elif args.collection_command == "remove":
                selected = database.for_collection(args.name)
                print(json.dumps(selected.remove_document(args.path), indent=2))
    except ValueError as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
