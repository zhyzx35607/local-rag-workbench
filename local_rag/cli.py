"""Command-line entry point for the local RAG workspace."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import threading
import webbrowser

from .answer import answer_question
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


def main() -> None:
    parser = argparse.ArgumentParser(prog="local-rag", description="Local document search and Q&A")
    commands = parser.add_subparsers(dest="command", required=True)

    serve_parser = commands.add_parser("serve", help="Start the browser workspace")
    serve_parser.add_argument("--demo", action="store_true", help="Import the bundled sample collection when empty")
    serve_parser.add_argument("--host", default="127.0.0.1")
    serve_parser.add_argument("--port", type=int, default=8000)
    serve_parser.add_argument("--no-browser", action="store_true", help="Do not open the browser automatically")

    import_parser = commands.add_parser("import", help="Import a PDF, Markdown, or text file or folder")
    import_parser.add_argument("path", type=Path)

    search_parser = commands.add_parser("search", help="Search indexed passages")
    search_parser.add_argument("query", nargs="+")

    ask_parser = commands.add_parser("ask", help="Ask a question about indexed documents")
    ask_parser.add_argument("question", nargs="+")

    args = parser.parse_args()
    collection = Collection(database_path())

    if args.command == "serve":
        if args.demo:
            seeded = seed_demo(collection)
            if seeded["imported"]:
                print(f"Loaded {seeded['imported']} demo documents into the local collection.")
        import uvicorn

        if not args.no_browser:
            browser_host = "127.0.0.1" if args.host in {"0.0.0.0", "::"} else args.host
            url = f"http://{browser_host}:{args.port}"
            threading.Timer(0.8, lambda: webbrowser.open(url)).start()
        uvicorn.run(create_app(), host=args.host, port=args.port)
    elif args.command == "import":
        result = import_path(collection, args.path)
        print(json.dumps(result, indent=2))
    elif args.command == "search":
        query = " ".join(args.query)
        results = collection.search(query)
        for result in results:
            excerpt = result.content[:320].replace("\n", " ")
            print(f"{result.title} · {result.location}\n{excerpt}\n")
        if not results:
            print("No matching passages.")
    elif args.command == "ask":
        _print_answer(answer_question(collection, " ".join(args.question)))


if __name__ == "__main__":
    main()
