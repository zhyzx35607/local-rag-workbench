"""Command-line entry point for the local RAG workspace."""

from __future__ import annotations

import argparse
import json
import re
import sys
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
    parser = argparse.ArgumentParser(prog="rag-workbench", description="Local document search, exact table calculations, and Q&A")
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

    ask_parser = commands.add_parser("ask", help="Ask about a collection")
    ask_parser.add_argument("question", nargs="+")
    ask_parser.add_argument("--collection", help="Collection name")
    ask_parser.add_argument("--format", choices=("text", "json"), default="text")
    ask_parser.add_argument("--file", help="Limit evidence to a filename or path")
    ask_parser.add_argument("--type", dest="file_type", help="Limit evidence to a file extension such as md or pdf")
    ask_parser.add_argument("--after", "--modified-after", dest="modified_after", help="Include files modified on or after this date (YYYY-MM-DD)")
    ask_parser.add_argument("--before", "--modified-before", dest="modified_before", help="Include files modified on or before this date (YYYY-MM-DD)")

    answer_export_parser = commands.add_parser(
        "answer-export", help="Export an answer saved as JSON to a cited Markdown note"
    )
    answer_export_parser.add_argument("session", type=Path, help="JSON answer or saved session from `ask --format json`")
    answer_export_parser.add_argument("--answer", type=int, default=1, help="One-based answer number when the session contains an answers list")
    answer_export_parser.add_argument("--out", type=Path, help="Output Markdown file; omit to write to stdout")

    commands.add_parser("documents", help="List indexed document identifiers")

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
    compare_parser.add_argument("--markdown", type=Path, help="Write the comparison as Markdown")
    compare_parser.add_argument("--evidence-only", action="store_true", help="Skip configured-model synthesis")

    faq_parser = commands.add_parser("faq", help="Build and export an evidence-linked FAQ")
    faq_commands = faq_parser.add_subparsers(dest="faq_command", required=True)
    faq_build_parser = faq_commands.add_parser("build", help="Answer questions from a collection and export an FAQ")
    faq_build_parser.add_argument("--collection", required=True, help="Collection to search")
    faq_build_parser.add_argument("--questions", type=Path, required=True, help="UTF-8 text file with one question per line")
    faq_build_parser.add_argument("--out", type=Path, required=True, help="Output .html or .md file")
    faq_build_parser.add_argument("--source", action="append", default=[], help="Limit evidence to a document title or path; repeat to select multiple documents")

    study_parser = commands.add_parser("study", help="Create, practice, and export source-linked study decks")
    study_commands = study_parser.add_subparsers(dest="study_action", required=True)
    study_create = study_commands.add_parser("create", help="Generate a saved deck from selected documents")
    study_create.add_argument("--collection", default="default", help="Collection to study")
    study_create.add_argument("--source", action="append", default=[], required=True, help="Selected document title or path; repeat to select multiple documents")
    study_create.add_argument("--topic", required=True, help="Topic to turn into study cards")
    study_create.add_argument("--count", type=int, default=8, help="Maximum cards to generate (1-20)")

    study_practice = study_commands.add_parser("practice", help="Practice a saved deck in the terminal")
    study_practice.add_argument("deck_id", help="Saved deck ID")
    study_practice.add_argument("--collection", default="default", help="Collection containing the deck")

    study_export = study_commands.add_parser("export", help="Export saved cards for Anki or Markdown")
    study_export.add_argument("deck_id", help="Saved deck ID")
    study_export.add_argument("--collection", default="default", help="Collection containing the deck")
    study_export.add_argument("--format", choices=("tsv", "markdown"), default="tsv")
    study_export.add_argument("--out", type=Path, help="Output file; omit to write the export to stdout")

    table_parser = commands.add_parser(
        "table",
        help="Ask exact questions about a CSV or Excel workbook",
        add_help=False,
    )
    table_parser.add_argument("-h", "--help", dest="table_help", action="store_true")
    table_parser.add_argument("table_arguments", nargs=argparse.REMAINDER)

    commands.add_parser(
        "audio-import",
        help="Transcribe a local audio recording into a collection (optional audio extra)",
    )

    table_query = commands.add_parser(
        "table-query",
        help="Filter and calculate exact values from a CSV or Excel workbook",
    )
    table_query.add_argument("file", type=Path)
    table_query.add_argument("--sheet", help="Excel worksheet name")
    table_query.add_argument("--operation", choices=("rows", "count", "sum", "avg", "average"), required=True)
    table_query.add_argument("--metric", help="Numeric column for sum or average")
    table_query.add_argument("--group-by", help="Column to group the result by")
    table_query.add_argument("--filter", action="append", default=[], metavar="COLUMN=VALUE", help="Filter rows, for example Region=West or Amount>=100")
    table_query.add_argument("--out", type=Path, help="Write result rows to a CSV file")
    table_query.add_argument("--format", choices=("text", "json"), default="text")

    commands.add_parser("batch-answers", help="Run and export saved question-set answer packs")

    study_parser = commands.add_parser("study-cards", help="Create or export a source-linked study deck")
    study_parser.add_argument("action", nargs="?", choices=("create", "export"), default="create")
    study_parser.add_argument("deck_id", nargs="?", help="Saved deck ID when exporting")
    study_parser.add_argument("--collection", default="default", help="Collection to study")
    study_parser.add_argument("--source", action="append", default=[], help="Selected document title or path; repeat to select multiple documents")
    study_parser.add_argument("--topic", help="Topic to turn into study cards")
    study_parser.add_argument("--count", type=int, default=8, help="Maximum cards to generate (1-20)")
    study_parser.add_argument("--format", choices=("tsv", "markdown"), default="tsv")
    study_parser.add_argument("--out", type=Path, help="Write the export to this file")

    return parser


def _read_questions(path: Path) -> list[str]:
    if not path.is_file():
        raise ValueError(f"Questions file does not exist: {path}")
    questions = []
    for line in path.read_text(encoding="utf-8").splitlines():
        question = line.strip()
        if not question or question.startswith("#"):
            continue
        question = re.sub(r"^(?:[-*]\s+|\d+[.)]\s+)", "", question).strip()
        if question:
            questions.append(question)
    if not questions:
        raise ValueError(f"No questions found in {path}")
    return questions


def _read_answer_session(path: Path, answer_number: int) -> dict[str, object]:
    try:
        session = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as error:
        raise ValueError(f"Saved answer session does not exist: {path}") from error
    except json.JSONDecodeError as error:
        raise ValueError(f"Saved answer session is not valid JSON: {path}") from error

    if not isinstance(session, dict):
        raise ValueError("Saved answer session must be a JSON object")
    if answer_number < 1:
        raise ValueError("--answer must be 1 or greater")

    answers = session.get("answers")
    if isinstance(answers, list):
        if answer_number > len(answers):
            raise ValueError(f"Saved session has {len(answers)} answers, not answer {answer_number}")
        answer = answers[answer_number - 1]
        if not isinstance(answer, dict):
            raise ValueError(f"Answer {answer_number} is not a JSON object")
        return {**{key: value for key, value in session.items() if key != "answers"}, **answer}

    if answer_number != 1:
        raise ValueError("A single-answer session only supports --answer 1")
    return session


def _selected_document_ids(collection: Collection, names: list[str]) -> list[int] | None:
    if not names:
        return None
    documents = collection.documents()
    selected = []
    for name in names:
        matches = [
            document
            for document in documents
            if document["title"] == name or document["path"] == name or Path(document["path"]).name == name
        ]
        if len(matches) != 1:
            raise ValueError(f"Source '{name}' did not match exactly one document")
        document_id = int(matches[0]["id"])
        if document_id not in selected:
            selected.append(document_id)
    return selected


def _table_filter(value: str) -> dict[str, object]:
    blank_match = re.fullmatch(r"\s*(.+?)\s+is\s+(not\s+)?blank\s*", value, re.IGNORECASE)
    if blank_match:
        return {
            "column": blank_match.group(1).strip(),
            "operator": "is not blank" if blank_match.group(2) else "is blank",
            "value": None,
        }
    match = re.fullmatch(r"\s*(.+?)\s*(>=|<=|!=|<>|=|>|<)\s*(.*?)\s*", value)
    if not match or not match.group(3):
        raise ValueError(f"Invalid table filter '{value}'. Use COLUMN=VALUE or COLUMN is blank.")
    return {"column": match.group(1).strip(), "operator": match.group(2), "value": match.group(3).strip()}


def _run_table_query(args: argparse.Namespace, parser: argparse.ArgumentParser) -> None:
    from rag_workbench.table_answers import TableAnswerError, calculate_table

    try:
        filters = [_table_filter(value) for value in args.filter]
        operation = "avg" if args.operation == "average" else args.operation
        result = calculate_table(
            args.file,
            sheet=args.sheet,
            operation=operation,
            metric=args.metric,
            group_by=args.group_by,
            filters=filters,
            out=args.out,
        )
    except (TableAnswerError, ValueError) as error:
        parser.error(str(error))
    if args.format == "json":
        print(json.dumps(result, indent=2, ensure_ascii=False, default=str))
        return
    print(result["answer"])
    if result.get("calculation"):
        print(f"Calculation: {result['calculation']['operation']}")
    for source in result.get("source_rows", []):
        cells = ", ".join(f"{name}={value}" for name, value in source.get("values", {}).items())
        location = f"{args.sheet} · " if args.sheet else ""
        print(f"Source: {args.file.name} · {location}row {source['row']} · {cells}")
    if result.get("csv_path"):
        print(f"Result CSV: {result['csv_path']}")


def main(argv: list[str] | None = None) -> None:
    arguments = list(argv) if argv is not None else sys.argv[1:]
    if arguments and arguments[0] == "batch-answers":
        from rag_workbench.batch_answers.cli import main as batch_answers_main

        batch_answers_main(arguments[1:])
        return
    if arguments and arguments[0] == "audio-import":
        from rag_workbench.audio_ingest.cli import main as audio_import_main

        audio_import_main(arguments[1:])
        return

    parser = _parser()
    args = parser.parse_args(arguments)
    if args.command == "table-query":
        _run_table_query(args, parser)
        return
    if args.command == "table":
        from rag_workbench.table_answers.__main__ import main as table_main

        table_arguments = ["--help"] if args.table_help else args.table_arguments
        table_main(table_arguments)
        return
    if args.command == "answer-export":
        from rag_workbench.answer_export.core import render_answer_markdown

        try:
            answer = _read_answer_session(args.session, args.answer)
            markdown = render_answer_markdown(answer)
            if args.out:
                args.out.parent.mkdir(parents=True, exist_ok=True)
                args.out.write_text(markdown, encoding="utf-8")
                print(f"Wrote cited answer to {args.out}")
            else:
                sys.stdout.write(markdown)
        except (OSError, ValueError, RuntimeError) as error:
            parser.error(str(error))
        return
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
            result = import_path(database, args.path)
            print(json.dumps(result, indent=2))
        elif args.command == "search":
            query = " ".join(args.query)
            results = database.search(query)
            for result in results:
                excerpt = result.content[:320].replace("\n", " ")
                print(f"{result.title} · {result.location}\n{excerpt}\n")
            if not results:
                print("No matching passages.")
        elif args.command == "ask":
            collection_name = args.collection or "default"
            question_parts = args.question
            known_collections = {item["name"] for item in database.list_collections()}
            if args.collection is None and len(question_parts) > 1 and question_parts[0] in known_collections:
                collection_name = question_parts[0]
                question_parts = question_parts[1:]
            collection = _collection(database, collection_name)
            result = answer_question(
                collection,
                " ".join(question_parts),
                file=args.file,
                file_type=args.file_type,
                modified_after=args.modified_after,
                modified_before=args.modified_before,
            )
            if args.format == "json":
                session = {
                    **result,
                    "question": " ".join(question_parts),
                    "collection": collection_name,
                }
                print(json.dumps(session, indent=2))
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

                def report_progress(current: str, completed: int, total: int) -> None:
                    if current:
                        print(f"[{completed}/{total}] Processed {current}", file=sys.stderr, flush=True)

                result = import_path(
                    _collection(database, args.name), args.path, report_progress
                )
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
                    print(f"[{label}{index}] {source['location']} · {source['url']}\n{source['excerpt']}")
            if args.markdown:
                args.markdown.parent.mkdir(parents=True, exist_ok=True)
                args.markdown.write_text(result["markdown"], encoding="utf-8")
                print(f"\nMarkdown comparison written to {args.markdown}")
        elif args.command == "faq" and args.faq_command == "build":
            collection = _collection(database, args.collection)
            questions = _read_questions(args.questions)
            selected_documents = _selected_document_ids(collection, args.source)
            result = build_faq(collection, questions, selected_documents)
            suffix = args.out.suffix.lower()
            if suffix in {".md", ".markdown"}:
                output = faq_markdown(result["items"], result["collection"])
            elif suffix in {".html", ".htm"}:
                output = faq_html(result["items"], result["collection"])
            else:
                raise ValueError("Output file must end in .html, .htm, .md, or .markdown")
            args.out.parent.mkdir(parents=True, exist_ok=True)
            args.out.write_text(output, encoding="utf-8")
            unanswered = sum(bool(item["unanswered"]) for item in result["items"])
            print(f"Wrote {args.out} with {len(result['items'])} questions ({len(result['items']) - unanswered} answered, {unanswered} unanswered).")
        elif args.command == "study":
            from rag_workbench.study_cards import create_deck, export_deck, get_deck, update_card

            study_collection = _collection(database, args.collection)
            if args.study_action == "create":
                selected_documents = _selected_document_ids(study_collection, args.source)
                if not selected_documents:
                    raise ValueError("Select at least one document with --source")
                deck = create_deck(study_collection, args.topic, selected_documents, count=args.count)
                print(json.dumps(deck, ensure_ascii=False, indent=2))
            else:
                deck = get_deck(study_collection, args.deck_id)
                if deck is None:
                    raise ValueError(f"Study deck '{args.deck_id}' does not exist in collection '{args.collection}'")
                if args.study_action == "export":
                    content, filename, _content_type = export_deck(deck, args.format)
                    if args.out:
                        args.out.parent.mkdir(parents=True, exist_ok=True)
                        args.out.write_text(content, encoding="utf-8", newline="")
                        print(f"Wrote {args.out} ({filename})")
                    else:
                        sys.stdout.write(content)
                else:
                    active_cards = [card for card in deck["cards"] if card["status"] != "discarded"]
                    if not active_cards:
                        print("This deck has no active cards to practice.")
                    known = 0
                    again = 0
                    for index, card in enumerate(active_cards, start=1):
                        print(f"\nCard {index} of {len(active_cards)}\nQ: {card['question']}")
                        input("Press Enter to reveal the answer, or Ctrl+C to stop. ")
                        print(f"A: {card['answer']}")
                        for source in card["sources"]:
                            print(f"Source: {source['title']} · {source['location']} · {source['url']}")
                        choice = input("Mark [k]nown, [a]gain, or [s]kip? ").strip().casefold()
                        if choice in {"k", "known"}:
                            saved = update_card(
                                study_collection, deck["id"], card["id"],
                                question=card["question"], answer=card["answer"], status="known",
                            )
                            if saved is None:
                                raise ValueError(f"Study card '{card['id']}' no longer exists")
                            known += 1
                        elif choice in {"a", "again"}:
                            saved = update_card(
                                study_collection, deck["id"], card["id"],
                                question=card["question"], answer=card["answer"], status="again",
                            )
                            if saved is None:
                                raise ValueError(f"Study card '{card['id']}' no longer exists")
                            again += 1
                    print(f"\nPractice complete · {known} known · {again} to review again · {len(active_cards) - known - again} skipped")
        elif args.command == "study-cards":
            from rag_workbench.study_cards import create_deck, export_deck, get_deck

            study_collection = _collection(database, args.collection)
            if args.action == "create":
                if not args.topic:
                    raise ValueError("Provide --topic when creating a study deck")
                selected_documents = _selected_document_ids(study_collection, args.source)
                if not selected_documents:
                    raise ValueError("Select at least one document with --source")
                deck = create_deck(study_collection, args.topic, selected_documents, count=args.count)
            else:
                if not args.deck_id:
                    raise ValueError("Provide a saved deck ID to export")
                deck = get_deck(study_collection, args.deck_id)
                if deck is None:
                    raise ValueError(f"Study deck '{args.deck_id}' does not exist in collection '{args.collection}'")
                if args.topic or args.source:
                    raise ValueError("--topic and --source are only used when creating a deck")

            if args.out:
                content, filename, _content_type = export_deck(deck, args.format)
                args.out.parent.mkdir(parents=True, exist_ok=True)
                args.out.write_text(content, encoding="utf-8")
                print(json.dumps({
                    "deck_id": deck["id"],
                    "topic": deck["topic"],
                    "cards": len(deck["cards"]),
                    "format": args.format,
                    "out": str(args.out),
                    "filename": filename,
                }, indent=2))
            else:
                print(json.dumps(deck, ensure_ascii=False, indent=2))
    except (ValueError, RuntimeError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
