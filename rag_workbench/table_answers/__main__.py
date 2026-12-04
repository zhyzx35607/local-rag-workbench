"""Command-line interface for exact CSV and workbook calculations."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from . import TableAnswerError, answer_table, inspect_table


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m rag_workbench.table_answers", description="Calculate answers from CSV and Excel rows")
    commands = parser.add_subparsers(dest="command", required=True)
    ask = commands.add_parser("ask", help="Answer a table question with SQL and source-row references")
    ask.add_argument("file", type=Path)
    ask.add_argument("--sheet", help="Excel worksheet name")
    ask.add_argument("--question", required=True)
    ask.add_argument("--out", type=Path, help="Directory or .csv file for the result")
    ask.add_argument("--map", action="append", default=[], metavar="ALIAS=COLUMN", help="Map a query term to a source column")
    inspect = commands.add_parser("inspect", help="Show sheet names, columns, and a data preview")
    inspect.add_argument("file", type=Path)
    inspect.add_argument("--sheet", help="Excel worksheet name")
    inspect.add_argument("--limit", type=int, default=10)
    return parser


def main(argv: list[str] | None = None) -> None:
    parser = _parser()
    args = parser.parse_args(argv)
    try:
        if args.command == "inspect":
            print(json.dumps(inspect_table(args.file, args.sheet, args.limit), indent=2, default=str))
            return
        mapping = {}
        for pair in args.map:
            alias, separator, column = pair.partition("=")
            if not separator or not alias.strip() or not column.strip():
                parser.error(f"Invalid column mapping '{pair}'. Use ALIAS=COLUMN.")
            mapping[alias.strip()] = column.strip()
        result = answer_table(args.file, args.question, args.sheet, mapping, args.out)
    except TableAnswerError as error:
        parser.error(str(error))
    if result["status"] == "clarification":
        print(f"Clarification needed: {result['clarification']}")
        raise SystemExit(2)
    print(result["answer"])
    print("\nCalculation")
    print(result["calculation"]["sql"])
    if result["calculation"]["parameters"]:
        print(f"Parameters: {result['calculation']['parameters']}")
    if result["source_rows"]:
        print("Source rows: " + ", ".join(str(item["row"]) for item in result["source_rows"]))
    if result.get("csv_path"):
        print(f"Result CSV: {result['csv_path']}")


if __name__ == "__main__":
    main()
