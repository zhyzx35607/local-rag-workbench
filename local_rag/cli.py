"""Command-line entry point for the local RAG workspace."""

from __future__ import annotations

import argparse
import json
import re
import threading
import webbrowser
from pathlib import Path

from .answer import answer_question
from .document_compare import compare_documents
from .faq import build_faq, faq_html, faq_markdown
from .ingest import import_path
from .storage import Collection
from .web import create_app, database_path, seed_demo


def _print_answer(result: dict[str, object]) -> None:
    mode = result["mode"]
    label = "LLM answer" if mode == "llm" else "Extractive answer"
    print(f"{label}:\n{result['answer']}")
    if result.get("notice"):
        print(f"\n{result['notice']}")
    for index, source in enumerate(result.get("sources", []), start=1):
        print(f"[{index}] {source['title']} · {source['location']} · {source['url']}")


def _collection(database: Collection, name: str) -> Collection:
    names = {item["name"] for item in database.list_collections()}
    if name not in names:
        raise ValueError(f"Collection '{name}' does not exist")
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
    import_parser.add_argument("--collection", default="default", help="Collection name")

    search_parser = commands.add_parser("search", help="Search passages in the default collection")
    search_parser.add_argument("query", nargs="+")
    search_parser.add_argument("--collection", default="default", help="Collection name")

    ask_parser = commands.add_parser("ask", help="Ask about a collection")
    ask_parser.add_argument("question", nargs="+")
    ask_parser.add_argument("--collection", help="Collection name")
    ask_parser.add_argument("--format", choices=("text", "json"), default="text")
    ask_parser.add_argument("--file", help="Limit evidence to a filename or path")
    ask_parser.add_argument("--type", dest="file_type", help="Limit evidence to a file extension such as md or pdf")
    ask_parser.add_argument("--after", "--modified-after", dest="modified_after", help="Include files modified on or after this date (YYYY-MM-DD)")
    ask_parser.add_argument("--before", "--modified-before", dest="modified_before", help="Include files modified on or before this date (YYYY-MM-DD)")

    documents_parser = commands.add_parser("documents", help="List indexed document identifiers")
    documents_parser.add_argument("--collection", default="default", help="Collection name")

    collection_parser = commands.add_parser("collection", help="Create and manage named collections")
    collection_commands = collection_parser.add_subparsers(dest="collection_command", required=True)
    collection_commands.add_parser("list", help="List collections as JSON")
    create_parser = collection_commands.add_parser("create", help="Create an empty collection")
    create_parser.add_argument("name")
    add_parser = collection_commands.add_parser("add", help="Import or update documents in a collection")
    add_parser.add_argument("name")
    add_parser.add_argument("path", type=Path)
    remove_parser = collection_commands.add_parser("remove", help="Remove one document from a collection")
    remove_parser.add_argument("name")
    remove_parser.add_argument("path")
    rename_parser = collection_commands.add_parser("rename", help="Rename a collection")
    rename_parser.add_argument("name")
    rename_parser.add_argument("new_name")
    delete_parser = collection_commands.add_parser("delete", help="Delete a collection and its documents")
    delete_parser.add_argument("name")

    compare_parser = commands.add_parser("compare", help="Compare evidence from two indexed documents")
    compare_parser.add_argument("document_a_id", type=int)
    compare_parser.add_argument("document_b_id", type=int)
    compare_parser.add_argument("question", nargs="+")
    compare_parser.add_argument("--collection", default="default", help="Collection name")
    compare_parser.add_argument("--markdown", type=Path, help="Write the comparison as Markdown")
    compare_parser.add_argument("--evidence-only", action="store_true", help="Skip configured-model synthesis")

    collection_parser = commands.add_parser("collection", help="Manage named collections")
    collection_commands = collection_parser.add_subparsers(dest="collection_action", required=True)
    collection_commands.add_parser("list", help="List collections as JSON")
    create_collection = collection_commands.add_parser("create", help="Create an empty collection")
    create_collection.add_argument("name")
    add_to_collection = collection_commands.add_parser("add", help="Import files into a collection")
    add_to_collection.add_argument("name")
    add_to_collection.add_argument("path", type=Path)
    remove_from_collection = collection_commands.add_parser("remove", help="Remove a document from a collection")
    remove_from_collection.add_argument("name")
    remove_from_collection.add_argument("path")
    rename_collection = collection_commands.add_parser("rename", help="Rename a collection")
    rename_collection.add_argument("name")
    rename_collection.add_argument("new_name")
    delete_collection = collection_commands.add_parser("delete", help="Delete a collection")
    delete_collection.add_argument("name")

    return parser


def main() -> None:
    parser = _parser()
    args = parser.parse_args()
    database = Collection(database_path())

    if args.command == "collection":
        try:
            if args.collection_action == "list":
                print(json.dumps(database.list_collections(), indent=2))
            elif args.collection_action == "create":
                print(json.dumps(database.create_collection(args.name), indent=2))
            elif args.collection_action == "add":
                selected = _collection(database, args.name, create=True)
                print(json.dumps(import_path(selected, args.path, _progress), indent=2))
            elif args.collection_action == "remove":
                selected = _collection(database, args.name)
                print(json.dumps(selected.remove_document(args.path), indent=2))
            elif args.collection_action == "rename":
                print(json.dumps(database.rename_collection(args.name, args.new_name), indent=2))
            elif args.collection_action == "delete":
                database.delete_collection(args.name)
                print(json.dumps({"deleted": args.name}, indent=2))
        except ValueError as error:
            parser.error(str(error))
        return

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
        return

    name = getattr(args, "collection", None) or "default"
    if args.command == "ask" and not getattr(args, "collection", None):
        names = {item["name"] for item in database.list_collections()}
        if len(args.question) > 1 and args.question[0] in names:
            name = args.question.pop(0)
    try:
        collection = _collection(database, name, create=args.command == "import")
        if args.command == "import":
            result = import_path(collection, args.path, _progress)
            print(json.dumps(result, indent=2))
        elif args.command == "search":
            results = collection.search(" ".join(args.query))
            for result in results:
                excerpt = result.content[:320].replace("\n", " ")
                print(f"{result.title} · {result.location}\n{excerpt}\n")
            if not results:
                print("No matching passages.")
        elif args.command == "ask":
            _print_answer(
                answer_question(
                    collection,
                    " ".join(args.question),
                    file=args.file,
                    file_type=args.file_type,
                    modified_after=args.modified_after,
                    modified_before=args.modified_before,
                )
            )
        elif args.command == "documents":
            documents = collection.documents()
            if not documents:
                print("No indexed documents. Import a file or folder first.")
            for document in documents:
                print(f"{document['id']}\t{document['title']}\t{document['path']}")
        elif args.command == "compare":
            result = compare_documents(
                collection,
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
        elif args.command == "documents":
            documents = database.documents()
            if not documents:
                print("No indexed documents. Import a file or folder first.")
            for document in documents:
                print(f"{document['id']}\t{document['title']}\t{document['path']}")
        elif args.command == "collection":
            if args.collection_command == "list":
                print(json.dumps(database.list_collections(), indent=2))
            elif args.collection_command == "create":
                print(json.dumps(database.create_collection(args.name), indent=2))
            elif args.collection_command == "add":
                names = {item["name"] for item in database.list_collections()}
                if args.name not in names:
                    database.create_collection(args.name)
                result = import_path(_collection(database, args.name), args.path)
                print(json.dumps(result, indent=2))
            elif args.collection_command == "remove":
                result = _collection(database, args.name).remove_document(args.path)
                print(json.dumps(result, indent=2))
            elif args.collection_command == "rename":
                print(json.dumps(database.rename_collection(args.name, args.new_name), indent=2))
            elif args.collection_command == "delete":
                database.delete_collection(args.name)
                print(json.dumps({"deleted": args.name}, indent=2))
        elif args.command == "compare":
            result = compare_documents(
                database,
                args.document_a_id,
                args.document_b_id,
                " ".join(args.question),
                synthesize=not args.evidence_only,
            )
            documents = result["documents"]
            print(f"Comparing {documents['a']['title']} with {documents['b']['title']}")
            if result["synthesis"]:
                label = "Configured-model synthesis" if result["mode"] == "llm" else "Evidence status"
                print(f"\n{label}:\n{result['synthesis']}")
            if result.get("notice"):
                print(f"\n{result['notice']}")
            for side_key, label in (("a", "A"), ("b", "B")):
                side = result["sides"][side_key]
                document = side["document"]
                print(f"\n{label} · {document['title']}")
                if not side["has_evidence"]:
                    print("No matching evidence found.")
                    continue
                for index, source in enumerate(side["sources"], start=1):
                    print(
                        f"[{label}{index}] {source['location']} · {source['url']}\n"
                        f"{source['excerpt']}"
                    )
            if args.markdown:
                args.markdown.parent.mkdir(parents=True, exist_ok=True)
                args.markdown.write_text(result["markdown"], encoding="utf-8")
                print(f"\nMarkdown comparison written to {args.markdown}")
    except ValueError as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
