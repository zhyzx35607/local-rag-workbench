"""Import PDFs with local Tesseract OCR into a named Local RAG collection."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from local_rag.ingest import import_path
from local_rag.storage import Collection
from local_rag.web import database_path
from rag_workbench.cli_i18n import ChineseArgumentParser


def _progress(current: str, completed: int, total: int) -> None:
    if completed:
        print(f"已处理 {completed}/{total}：{current}", file=sys.stderr, flush=True)


def _page_progress(current: str, page: int, total: int, searchable: int, ocr_pages: int) -> None:
    print(
        f"识别页数 {page}/{total}，可搜索 {searchable} 页（OCR 处理 {ocr_pages} 页）：{current}",
        file=sys.stderr,
        flush=True,
    )


def _parser() -> argparse.ArgumentParser:
    parser = ChineseArgumentParser(
        prog="python -m rag_workbench.ocr_ingest",
        description="使用本地 Tesseract OCR 导入 PDF",
    )
    commands = parser.add_subparsers(dest="command", required=True, parser_class=ChineseArgumentParser)
    ingest = commands.add_parser("ingest", help="使用本地中英 OCR 识别扫描 PDF 并将文字写入索引")
    ingest.add_argument("path", metavar="路径", type=Path, help="要导入的 PDF 文件或目录")
    ingest.add_argument(
        "--collection", metavar="资料集", default="default", help="资料集名称；不存在时会自动创建"
    )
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
        result = import_path(collection, args.path, _progress, ocr=True, on_page_progress=_page_progress)
    except ValueError as error:
        parser.error(str(error))
    print(json.dumps(result, indent=2))
    if result["errors"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
