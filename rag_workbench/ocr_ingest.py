"""Import PDFs with local Tesseract OCR into a named Local RAG collection."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from local_rag.ingest import import_path
from local_rag.storage import Collection
from local_rag.web import database_path


def _progress(current: str, completed: int, total: int) -> None:
    if completed:
        print(f"Processed {completed}/{total}: {current}", file=sys.stderr, flush=True)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m rag_workbench.ocr_ingest",
        description="Import a PDF with local Tesseract OCR",
    )
    commands = parser.add_subparsers(dest="command", required=True)
    ingest = commands.add_parser("ingest", help="OCR PDFs and index recognized page passages")
    ingest.add_argument("path", type=Path, help="PDF file or folder to import")
    ingest.add_argument("--collection", default="default", help="Collection name (created if needed)")
    return parser


def main() -> None:
    parser = _parser()
    args = parser.parse_args()
    database = Collection(database_path())
    names = {item["name"] for item in database.list_collections()}
    if args.collection not in names:
        database.create_collection(args.collection)
    collection = database.for_collection(args.collection)
    try:
        result = import_path(collection, args.path, _progress, ocr=True)
    except ValueError as error:
        parser.error(str(error))
    print(json.dumps(result, indent=2))
    if result["errors"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
