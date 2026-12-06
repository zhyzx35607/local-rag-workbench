"""Command-line interface for exact CSV and workbook calculations."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from rag_workbench.cli_i18n import ChineseArgumentParser
from . import TableAnswerError, answer_table, inspect_table


def _parser() -> argparse.ArgumentParser:
    parser = ChineseArgumentParser(prog="python -m rag_workbench.table_answers", description="根据 CSV 和 Excel 表格数据计算答案")
    commands = parser.add_subparsers(dest="command", required=True, parser_class=ChineseArgumentParser)
    ask = commands.add_parser("ask", help="回答表格问题并显示 SQL 和来源行")
    ask.add_argument("file", type=Path, help="CSV 或 Excel 文件路径")
    ask.add_argument("--sheet", help="Excel 工作表名称")
    ask.add_argument("--question", required=True, help="要回答的问题")
    ask.add_argument("--out", type=Path, help="结果目录或 .csv 文件路径")
    ask.add_argument("--map", action="append", default=[], metavar="ALIAS=COLUMN", help="将查询词映射到来源列")
    inspect = commands.add_parser("inspect", help="查看工作表名称、列名和数据预览")
    inspect.add_argument("file", type=Path, help="CSV 或 Excel 文件路径")
    inspect.add_argument("--sheet", help="Excel 工作表名称")
    inspect.add_argument("--limit", type=int, default=10, help="预览行数（默认：10）")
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
                parser.error(f"列映射格式无效：{pair}。请使用 ALIAS=COLUMN。")
            mapping[alias.strip()] = column.strip()
        result = answer_table(args.file, args.question, args.sheet, mapping, args.out)
    except TableAnswerError as error:
        parser.error(str(error))
    if result["status"] == "clarification":
        print(f"需要补充信息：{result['clarification']}")
        raise SystemExit(2)
    print(result["answer"])
    print("\n计算过程")
    print(result["calculation"]["sql"])
    if result["calculation"]["parameters"]:
        print(f"参数：{result['calculation']['parameters']}")
    if result["source_rows"]:
        print("来源行：" + ", ".join(str(item["row"]) for item in result["source_rows"]))
    if result.get("csv_path"):
        print(f"结果 CSV：{result['csv_path']}")


if __name__ == "__main__":
    main()
