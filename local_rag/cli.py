"""Command-line entry point for the local RAG workspace."""

from __future__ import annotations

import argparse
import json
import re
import sys
import threading
import webbrowser
from pathlib import Path
from urllib.parse import quote

from rag_workbench.cli_i18n import ChineseArgumentParser as _ChineseArgumentParser
from rag_workbench.folder_import import sync_folder
from rag_workbench.question_source_filters import resolve_document_scope

from .answer import answer_question
from .document_compare import compare_documents
from .faq import build_faq, faq_html, faq_markdown
from .ingest import import_path, reindex_document
from .storage import Collection, passage_json
from .web import create_app, database_path, seed_demo


def _print_answer(result: dict[str, object]) -> None:
    mode = result["mode"]
    label = "模型回答" if mode == "llm" else "摘录回答"
    print(f"{label}:\n{result['answer']}")
    if result.get("notice"):
        print(f"\n{result['notice']}")
    scope = result.get("source_scope")
    if isinstance(scope, dict):
        documents = scope.get("documents", [])
        document_count = scope.get("document_count", len(documents))
        if scope.get("mode") == "all":
            print(f"\n检索范围：整个知识库（{document_count} 份资料）")
        else:
            titles = [document["title"] for document in documents if document.get("title")]
            selected = "、".join(titles) if titles else "无资料"
            print(f"\n检索范围：仅所选 {document_count} 份资料（{selected}）")
        matched_count = len(scope.get("matched_document_ids", []))
        result_count = scope.get("result_count", 0)
        if matched_count:
            print(f"命中来源：{matched_count} 份资料，{result_count} 个原文片段")
        else:
            print("命中来源：当前范围内没有匹配的原文片段")
    for index, source in enumerate(result.get("sources", []), start=1):
        print(f"[{index}] {source['title']} · {source['location']} · {source['url']}")


def _collection(database: Collection, name: str) -> Collection:
    names = {item["name"] for item in database.list_collections()}
    if name not in names:
        raise ValueError(f"资料集“{name}”不存在")
    return database.for_collection(name)


def _parser() -> argparse.ArgumentParser:
    parser = _ChineseArgumentParser(prog="rag-workbench", description="本地资料检索、表格计算与问答工作台")
    commands = parser.add_subparsers(dest="command", required=True)

    serve_parser = commands.add_parser("serve", help="启动浏览器工作台，进行资料问答并查看来源段落")
    serve_parser.add_argument("--demo", action="store_true", help="将内置示例资料导入默认资料集")
    serve_parser.add_argument("--host", default="127.0.0.1", help="监听地址")
    serve_parser.add_argument("--port", type=int, default=8000, help="监听端口")
    serve_parser.add_argument("--no-browser", action="store_true", help="启动后不自动打开浏览器")

    import_parser = commands.add_parser("import", help="导入文档或重新同步目录到默认资料集（移除目录中已删除的资料）")
    import_parser.add_argument("path", type=Path)

    search_parser = commands.add_parser("search", help="在资料集中检索原文片段")
    search_parser.add_argument("query", nargs="+")
    search_parser.add_argument("--collection", help="资料集名称，默认为 default")
    search_parser.add_argument(
        "--source", action="append", default=[],
        help="仅检索指定资料标题或路径，可重复选择多份资料",
    )
    search_parser.add_argument(
        "--markdown", "--out", "--output", "--导出", dest="markdown", nargs="?",
        const=Path("-"), type=Path,
        help="将本次检索结果及范围导出为 Markdown；可指定输出路径，省略时写入标准输出",
    )

    ask_parser = commands.add_parser("ask", help="基于资料集提问并查看引用")
    ask_parser.add_argument("question", nargs="+")
    ask_parser.add_argument("--collection", help="资料集名称")
    ask_parser.add_argument("--format", choices=("text", "json"), default="text", help="输出格式")
    ask_parser.add_argument(
        "--source", action="append", default=[],
        help="仅检索指定资料标题或路径，可重复选择多份资料",
    )
    ask_parser.add_argument("--file", help="仅检索指定文件名或路径")
    ask_parser.add_argument("--type", dest="file_type", help="仅检索指定扩展名，例如 md 或 pdf")
    ask_parser.add_argument("--after", "--modified-after", dest="modified_after", help="仅包含此日期或之后修改的文件（YYYY-MM-DD）")
    ask_parser.add_argument("--before", "--modified-before", dest="modified_before", help="仅包含此日期或之前修改的文件（YYYY-MM-DD）")

    answer_export_parser = commands.add_parser(
        "answer-export",
        help="将已保存的问答结果导出为带引用的 Markdown",
    )
    answer_export_parser.add_argument("session", type=Path, help="问答结果 JSON 文件路径")
    answer_export_parser.add_argument("--answer", type=int, default=1, help="要导出的答案序号，从 1 开始")
    answer_export_parser.add_argument("--out", type=Path, help="Markdown 输出文件；省略时写入标准输出")

    offline_bundle_parser = commands.add_parser(
        "offline-bundle",
        aliases=["offline-export"],
        help="预览或导出离线知识库阅读包",
    )
    offline_bundle_commands = offline_bundle_parser.add_subparsers(
        dest="offline_bundle_command", required=True
    )
    offline_bundle_export = offline_bundle_commands.add_parser(
        "export", help="导出可直接在浏览器打开的离线知识库阅读包"
    )
    offline_bundle_export.add_argument("--collection", default="default", help="资料集名称，默认为 default")
    offline_bundle_export.add_argument("--out", "--output", dest="output", type=Path, help="离线站点输出目录，默认为用户数据目录")
    offline_bundle_export.add_argument("--archive", type=Path, help="压缩包路径，省略时写入输出目录旁的 ZIP 文件")
    offline_bundle_export.add_argument("--title", help="离线站点标题")
    offline_bundle_export.add_argument("--preview", action="store_true", help="只预览内容，不写入文件")

    documents_parser = commands.add_parser("documents", help="列出资料集中的资料编号")
    documents_parser.add_argument("--collection", default="default", help="资料集名称，默认为 default")

    collection_parser = commands.add_parser("collection", help="创建和管理命名资料集")
    collection_commands = collection_parser.add_subparsers(dest="collection_command", required=True)
    collection_commands.add_parser("list", help="以 JSON 列出资料集")
    create_parser = collection_commands.add_parser("create", help="创建空资料集")
    create_parser.add_argument("name")
    add_parser = collection_commands.add_parser("add", help="向资料集导入文档或重新同步目录（移除目录中已删除的资料）")
    add_parser.add_argument("name")
    add_parser.add_argument("path", type=Path)
    reindex_parser = collection_commands.add_parser("reindex", help="强制重新建立单份资料的索引")
    reindex_parser.add_argument("name", help="资料集名称")
    reindex_parser.add_argument("path", type=Path, help="已导入资料的文件路径")
    reindex_parser.add_argument("--ocr", action="store_true", default=None, help="使用 OCR 重新解析 PDF")
    remove_parser = collection_commands.add_parser("remove", help="从资料集中移除一份资料")
    remove_parser.add_argument("name")
    remove_parser.add_argument("path")
    move_parser = collection_commands.add_parser("move", help="将资料移动到另一个资料集")
    move_parser.add_argument("name", help="资料所在的资料集")
    move_parser.add_argument("path", help="资料文件名或完整路径")
    move_parser.add_argument("destination", help="目标资料集名称")
    rename_parser = collection_commands.add_parser("rename", help="重命名资料集")
    rename_parser.add_argument("name")
    rename_parser.add_argument("new_name")
    delete_parser = collection_commands.add_parser("delete", help="删除资料集及其中的资料")
    delete_parser.add_argument("name")

    compare_parser = commands.add_parser("compare", help="对照两份资料中的检索证据")
    compare_parser.add_argument("document_a_id", type=int)
    compare_parser.add_argument("document_b_id", type=int)
    compare_parser.add_argument("question", nargs="+")
    compare_parser.add_argument("--markdown", type=Path, help="将对照结果另存为 Markdown 文件")
    compare_parser.add_argument("--evidence-only", action="store_true", help="仅检索证据，不调用已配置模型")

    source_compare_parser = commands.add_parser(
        "compare-sources",
        aliases=["source-compare"],
        help="按比较维度对照 2 到 4 份资料并查看原文依据",
    )
    source_compare_parser.add_argument("--collection", default="default", help="资料集名称，默认为 default")
    source_compare_parser.add_argument("--document", type=int, action="append", required=True, help="资料编号，可重复指定 2 到 4 份")
    source_compare_parser.add_argument("--question", required=True, help="比较问题")
    source_compare_parser.add_argument("--dimension", action="append", default=[], help="比较维度，可重复指定，例如费用、限制")
    source_compare_parser.add_argument("--markdown", type=Path, help="将含引用的对照表另存为 Markdown")
    source_compare_parser.add_argument("--evidence-only", action="store_true", help="仅检索证据，不调用已配置模型")
    source_compare_parser.add_argument("--format", choices=("text", "json"), default="text", help="输出格式")

    faq_parser = commands.add_parser("faq", help="生成并导出带原文引用的常见问题")
    faq_commands = faq_parser.add_subparsers(dest="faq_command", required=True)
    faq_build_parser = faq_commands.add_parser("build", help="从资料集回答问题并导出常见问题")
    faq_build_parser.add_argument("--collection", required=True, help="要检索的资料集")
    faq_build_parser.add_argument("--questions", type=Path, required=True, help="每行一个问题的 UTF-8 文本文件")
    faq_build_parser.add_argument("--out", type=Path, required=True, help="输出 .html 或 .md 文件")
    faq_build_parser.add_argument("--source", action="append", default=[], help="按资料标题或路径限制范围，可重复选择多份资料")

    study_parser = commands.add_parser("study", help="创建、练习和导出带来源引用的学习卡组")
    study_commands = study_parser.add_subparsers(dest="study_action", required=True)
    study_create = study_commands.add_parser("create", help="根据所选资料生成并保存学习卡组")
    study_create.add_argument("--collection", default="default", help="资料集名称")
    study_create.add_argument("--source", action="append", default=[], required=True, help="资料标题或路径，可重复选择多份资料")
    study_create.add_argument("--topic", required=True, help="学习主题")
    study_create.add_argument("--count", type=int, default=8, help="最多生成的卡片数量（1–20）")

    study_practice = study_commands.add_parser("practice", help="在终端练习已保存的卡组")
    study_practice.add_argument("deck_id", help="已保存卡组的编号")
    study_practice.add_argument("--collection", default="default", help="卡组所在资料集")

    study_export = study_commands.add_parser("export", help="将已保存的卡片导出为 Anki 或 Markdown 格式")
    study_export.add_argument("deck_id", help="已保存卡组的编号")
    study_export.add_argument("--collection", default="default", help="卡组所在资料集")
    study_export.add_argument("--format", choices=("tsv", "markdown"), default="tsv", help="导出格式")
    study_export.add_argument("--out", type=Path, help="输出文件，省略时写入标准输出")

    table_parser = commands.add_parser(
        "table",
        help="对 CSV 或 Excel 工作簿进行精确问答",
        add_help=False,
    )
    table_parser.add_argument("-h", "--help", dest="table_help", action="store_true")
    table_parser.add_argument("table_arguments", nargs=argparse.REMAINDER)

    commands.add_parser(
        "audio-import",
        help="转写本地录音并导入资料集（需安装可选的 audio 依赖）",
    )

    table_query = commands.add_parser(
        "table-query",
        help="筛选 CSV 或 Excel 工作簿并精确计算数值",
    )
    table_query.add_argument("file", type=Path)
    table_query.add_argument("--sheet", help="Excel 工作表名称")
    table_query.add_argument("--operation", choices=("rows", "count", "sum", "avg", "average"), required=True)
    table_query.add_argument("--metric", help="求和或平均值所用的数值列")
    table_query.add_argument("--group-by", help="用于分组的列")
    table_query.add_argument("--filter", action="append", default=[], metavar="列=值", help="筛选行，例如 Region=West 或 Amount>=100")
    table_query.add_argument("--out", type=Path, help="将结果行写入 CSV 文件")
    table_query.add_argument("--format", choices=("text", "json"), default="text", help="输出格式")

    commands.add_parser("batch-answers", help="运行并导出已保存的问题集答案包")

    study_parser = commands.add_parser("study-cards", help="创建或导出带来源引用的学习卡组")
    study_parser.add_argument("action", nargs="?", choices=("create", "export"), default="create")
    study_parser.add_argument("deck_id", nargs="?", help="导出时填写已保存卡组的编号")
    study_parser.add_argument("--collection", default="default", help="资料集名称")
    study_parser.add_argument("--source", action="append", default=[], help="资料标题或路径，可重复选择多份资料")
    study_parser.add_argument("--topic", help="学习主题")
    study_parser.add_argument("--count", type=int, default=8, help="最多生成的卡片数量（1–20）")
    study_parser.add_argument("--format", choices=("tsv", "markdown"), default="tsv", help="导出格式")
    study_parser.add_argument("--out", type=Path, help="导出文件路径")

    return parser


def _read_questions(path: Path) -> list[str]:
    if not path.is_file():
        raise ValueError(f"问题清单文件不存在：{path}")
    questions = []
    for line in path.read_text(encoding="utf-8").splitlines():
        question = line.strip()
        if not question or question.startswith("#"):
            continue
        question = re.sub(r"^(?:[-*]\s+|\d+[.)]\s+)", "", question).strip()
        if question:
            questions.append(question)
    if not questions:
        raise ValueError(f"问题清单中没有找到问题：{path}")
    return questions


def _read_answer_session(path: Path, answer_number: int) -> dict[str, object]:
    try:
        session = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as error:
        raise ValueError(f"已保存的问答会话不存在：{path}") from error
    except json.JSONDecodeError as error:
        raise ValueError(f"已保存的问答会话不是有效 JSON：{path}") from error

    if not isinstance(session, dict):
        raise ValueError("已保存的问答会话必须是 JSON 对象")
    if answer_number < 1:
        raise ValueError("--answer 必须是 1 或更大的数字")

    answers = session.get("answers")
    if isinstance(answers, list):
        if answer_number > len(answers):
            raise ValueError(f"已保存的会话只有 {len(answers)} 个答案，没有答案 {answer_number}")
        answer = answers[answer_number - 1]
        if not isinstance(answer, dict):
            raise ValueError(f"答案 {answer_number} 不是 JSON 对象")
        return {**{key: value for key, value in session.items() if key != "answers"}, **answer}

    if answer_number != 1:
        raise ValueError("单答案会话只支持 --answer 1")
    return session


def _selected_document_ids(collection: Collection, names: list[str]) -> list[int] | None:
    if not names:
        return None

    def resolve_source_path(value: str) -> Path | None:
        try:
            return Path(value).expanduser().resolve()
        except (OSError, RuntimeError, ValueError):
            return None

    documents = collection.documents()
    selected = []
    for name in names:
        source_path = resolve_source_path(name)
        matches = [
            document
            for document in documents
            if (
                document["title"] == name
                or document["path"] == name
                or Path(document["path"]).name == name
                or (source_path is not None and resolve_source_path(document["path"]) == source_path)
            )
        ]
        if len(matches) != 1:
            raise ValueError(f"资料“{name}”未能唯一匹配一份文档")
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
        raise ValueError(f"表格筛选条件无效：{value}。请使用“列=值”或“列为空”。")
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
        print(f"计算：{result['calculation']['operation']}")
    for source in result.get("source_rows", []):
        cells = ", ".join(f"{name}={value}" for name, value in source.get("values", {}).items())
        location = f"{args.sheet} · " if args.sheet else ""
        print(f"来源：{args.file.name} · {location}第 {source['row']} 行 · {cells}")
    if result.get("csv_path"):
        print(f"结果 CSV：{result['csv_path']}")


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
                print(f"已将带引用的答案写入 {args.out}")
            else:
                sys.stdout.write(markdown)
        except (OSError, ValueError, RuntimeError) as error:
            parser.error(str(error))
        return
    database = Collection(database_path())

    try:
        if args.command in {"offline-bundle", "offline-export"} and args.offline_bundle_command == "export":
            from rag_workbench.offline_knowledge_bundle import (
                export_offline_bundle,
                preview_offline_bundle,
            )

            selected = _collection(database, args.collection)
            if args.preview:
                print(json.dumps(preview_offline_bundle(selected), ensure_ascii=False, indent=2, default=str))
                return
            output = args.output
            if output is None:
                safe_name = "".join(
                    character if character.isalnum() or character in "-_" else "_"
                    for character in args.collection
                ).strip("._") or "default"
                output = Path.home() / ".local" / "share" / "local-rag" / "offline-bundles" / safe_name
            result = export_offline_bundle(
                selected,
                output,
                title=args.title,
                archive=args.archive,
            )
            print(f"已生成离线阅读包入口：{result['entrypoint']}")
            if result.get("archive"):
                print(f"压缩包：{result['archive']}")
            print(
                f"包含 {len(result.get('documents', []))} 份文档、"
                f"{len(result.get('bookmarks', []))} 条已保存问答引用。"
            )
            if result.get("external_links"):
                print(f"有 {len(result['external_links'])} 个外部链接无法离线访问。")
            return
        if args.command == "serve":
            if args.demo:
                seeded = seed_demo(database)
                if seeded["imported"]:
                    print(f"已将 {seeded['imported']} 份示例资料导入默认资料集。")
            import uvicorn

            if not args.no_browser:
                browser_host = "127.0.0.1" if args.host in {"0.0.0.0", "::"} else args.host
                url = f"http://{browser_host}:{args.port}"
                threading.Timer(0.8, lambda: webbrowser.open(url)).start()
            uvicorn.run(create_app(), host=args.host, port=args.port)
        elif args.command == "import":
            importer = sync_folder if args.path.expanduser().is_dir() else import_path
            result = importer(database, args.path)
            print(json.dumps(result, indent=2))
        elif args.command == "search":
            query = " ".join(args.query)
            collection = _collection(database, args.collection or "default")
            document_ids = _selected_document_ids(collection, args.source)
            results = collection.search(query, document_ids=document_ids)
            if args.markdown:
                from rag_workbench.search_excerpt_export import render_search_excerpt_markdown

                source_scope = resolve_document_scope(collection, document_ids)
                source_scope = {
                    **source_scope,
                    "collection": collection.collection_name,
                    "matched_document_ids": list(dict.fromkeys(
                        result.document_id
                        for result in results
                        if result.document_id is not None
                    )),
                    "result_count": len(results),
                }
                passages = []
                for result in results:
                    source = passage_json(result, excerpt_limit=len(result.content))
                    source["text"] = result.content
                    source["content"] = result.content
                    passages.append(source)
                try:
                    markdown = render_search_excerpt_markdown(
                        query, source_scope, passages, preserve_order=True
                    )
                    if str(args.markdown) == "-":
                        sys.stdout.write(markdown)
                    else:
                        args.markdown.parent.mkdir(parents=True, exist_ok=True)
                        args.markdown.write_text(markdown, encoding="utf-8")
                except (OSError, ValueError, RuntimeError) as error:
                    parser.error(str(error))
                if str(args.markdown) != "-":
                    print(f"已将检索摘录写入 {args.markdown}")
                return
            if document_ids is not None:
                scope = resolve_document_scope(collection, document_ids)
                titles = "、".join(document["title"] for document in scope["documents"])
                print(f"检索范围：仅所选 {scope['document_count']} 份资料（{titles}）\n")
            for result in results:
                excerpt = result.content[:320].replace("\n", " ")
                print(f"{result.title} · {result.location}\n{excerpt}\n")
            if not results:
                if args.source:
                    print("仅在所选资料中检索，没有匹配的原文片段。")
                else:
                    print("没有匹配的原文片段。")
        elif args.command == "ask":
            collection_name = args.collection or "default"
            question_parts = args.question
            known_collections = {item["name"] for item in database.list_collections()}
            if args.collection is None and len(question_parts) > 1 and question_parts[0] in known_collections:
                collection_name = question_parts[0]
                question_parts = question_parts[1:]
            collection = _collection(database, collection_name)
            document_ids = _selected_document_ids(collection, args.source)
            source_scope = resolve_document_scope(collection, document_ids)
            result = answer_question(
                collection,
                " ".join(question_parts),
                document_ids=document_ids,
                file=args.file,
                file_type=args.file_type,
                modified_after=args.modified_after,
                modified_before=args.modified_before,
            )
            source_scope["matched_document_ids"] = list(dict.fromkeys(
                source["document_id"]
                for source in result.get("sources", [])
                if source.get("document_id") is not None
            ))
            source_scope["result_count"] = len(result.get("sources", []))
            result["source_scope"] = source_scope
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
            documents = _collection(database, args.collection).documents()
            if not documents:
                print("尚无已导入资料，请先导入文件或目录。")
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
                        print(f"[{completed}/{total}] 已处理 {current}", file=sys.stderr, flush=True)

                importer = sync_folder if args.path.expanduser().is_dir() else import_path
                result = importer(
                    _collection(database, args.name), args.path, report_progress
                )
                print(json.dumps(result, indent=2))
            elif args.collection_command == "reindex":
                def report_progress(current: str, completed: int, total: int) -> None:
                    if current:
                        print(f"[{completed}/{total}] 已处理 {current}", file=sys.stderr, flush=True)

                result = reindex_document(
                    _collection(database, args.name), args.path, report_progress, ocr=args.ocr
                )
                print(json.dumps(result, indent=2, ensure_ascii=False))
            elif args.collection_command == "remove":
                result = _collection(database, args.name).remove_document(args.path)
                print(json.dumps(result, indent=2))
            elif args.collection_command == "move":
                from rag_workbench.collections import move_document

                result = move_document(
                    _collection(database, args.name), args.path, args.destination
                )
                print(json.dumps(result, indent=2, ensure_ascii=False))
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
            print(f"对照：{documents['a']['title']} 与 {documents['b']['title']}")
            if result["synthesis"]:
                label = "已配置模型生成" if result["mode"] == "llm" else "证据状态"
                print(f"\n{label}:\n{result['synthesis']}")
            if result.get("notice"):
                print(f"\n{result['notice']}")
            for side_key, label in (("a", "A"), ("b", "B")):
                side = result["sides"][side_key]
                document = side["document"]
                print(f"\n{label} · {document['title']}")
                if not side["has_evidence"]:
                    print("没有找到匹配的证据。")
                    continue
                for index, source in enumerate(side["sources"], start=1):
                    print(f"[{label}{index}] {source['location']} · {source['url']}\n{source['excerpt']}")
            if args.markdown:
                args.markdown.parent.mkdir(parents=True, exist_ok=True)
                args.markdown.write_text(result["markdown"], encoding="utf-8")
                print(f"\nMarkdown 对照结果已写入 {args.markdown}")
        elif args.command in {"compare-sources", "source-compare"}:
            from rag_workbench.source_compare import compare_sources

            if not 2 <= len(set(args.document)) <= 4:
                raise ValueError("请用 --document 指定 2 到 4 份不同资料。")
            collection = _collection(database, args.collection)
            result = compare_sources(
                collection,
                args.document,
                args.question,
                dimensions=args.dimension or None,
                synthesize=not args.evidence_only,
            )
            if args.collection != "default":
                collection_query = f"?collection={quote(args.collection, safe='')}"
                for row in result["rows"]:
                    for cell in row["cells"]:
                        for source in cell["sources"]:
                            source["url"] = f"{source['url']}{collection_query}"
                result["markdown"] = re.sub(
                    r"\]\((/source/[^)]+)\)",
                    rf"](\1{collection_query})",
                    result["markdown"],
                )
            if args.markdown:
                args.markdown.parent.mkdir(parents=True, exist_ok=True)
                args.markdown.write_text(result["markdown"], encoding="utf-8")
            if args.format == "json":
                print(json.dumps(result, ensure_ascii=False, indent=2))
            else:
                mode = "已配置模型生成" if result["mode"] == "llm" else "仅展示检索证据"
                print(f"资料对照：{result['question']}（{mode}）")
                if result.get("notice"):
                    print(f"\n{result['notice']}")
                for row in result["rows"]:
                    print(f"\n## {row['dimension']}")
                    for cell in row["cells"]:
                        print(f"\n### {cell['document_title']}\n{cell['answer']}")
                        for index, source in enumerate(cell["sources"], start=1):
                            print(
                                f"[{index}] {source['location']} · {source['url']}\n"
                                f"{source['excerpt']}"
                            )
                if args.markdown:
                    print(f"\nMarkdown 对照表已写入 {args.markdown}")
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
                raise ValueError("输出文件扩展名必须是 .html、.htm、.md 或 .markdown")
            args.out.parent.mkdir(parents=True, exist_ok=True)
            args.out.write_text(output, encoding="utf-8")
            unanswered = sum(bool(item["unanswered"]) for item in result["items"])
            print(f"已写入 {args.out}，共 {len(result['items'])} 个问题（已回答 {len(result['items']) - unanswered} 个，未回答 {unanswered} 个）。")
        elif args.command == "study":
            from rag_workbench.study_cards import create_deck, export_deck, get_deck, update_card

            study_collection = _collection(database, args.collection)
            if args.study_action == "create":
                selected_documents = _selected_document_ids(study_collection, args.source)
                if not selected_documents:
                    raise ValueError("请至少使用 --source 选择一份资料")
                deck = create_deck(study_collection, args.topic, selected_documents, count=args.count)
                print(json.dumps(deck, ensure_ascii=False, indent=2))
            else:
                deck = get_deck(study_collection, args.deck_id)
                if deck is None:
                    raise ValueError(f"资料集“{args.collection}”中不存在学习卡组“{args.deck_id}”")
                if args.study_action == "export":
                    content, filename, _content_type = export_deck(deck, args.format)
                    if args.out:
                        args.out.parent.mkdir(parents=True, exist_ok=True)
                        args.out.write_text(content, encoding="utf-8", newline="")
                        print(f"已写入 {args.out}（{filename}）")
                    else:
                        sys.stdout.write(content)
                else:
                    active_cards = [card for card in deck["cards"] if card["status"] != "discarded"]
                    if not active_cards:
                        print("此卡组没有可练习的卡片。")
                    known = 0
                    again = 0
                    for index, card in enumerate(active_cards, start=1):
                        print(f"\n第 {index}/{len(active_cards)} 张卡片\n问题：{card['question']}")
                        input("按 Enter 显示答案，或按 Ctrl+C 停止。 ")
                        print(f"答案：{card['answer']}")
                        for source in card["sources"]:
                            print(f"来源：{source['title']} · {source['location']} · {source['url']}")
                        choice = input("标记为 [k]掌握、[a]再练或 [s]跳过？ ").strip().casefold()
                        if choice in {"k", "known"}:
                            saved = update_card(
                                study_collection, deck["id"], card["id"],
                                question=card["question"], answer=card["answer"], status="known",
                            )
                            if saved is None:
                                raise ValueError(f"学习卡片“{card['id']}”已不存在")
                            known += 1
                        elif choice in {"a", "again"}:
                            saved = update_card(
                                study_collection, deck["id"], card["id"],
                                question=card["question"], answer=card["answer"], status="again",
                            )
                            if saved is None:
                                raise ValueError(f"学习卡片“{card['id']}”已不存在")
                            again += 1
                    print(f"\n练习完成 · 已掌握 {known} 张 · 需再练 {again} 张 · 跳过 {len(active_cards) - known - again} 张")
        elif args.command == "study-cards":
            from rag_workbench.study_cards import create_deck, export_deck, get_deck

            study_collection = _collection(database, args.collection)
            if args.action == "create":
                if not args.topic:
                    raise ValueError("创建学习卡组时请提供 --topic")
                selected_documents = _selected_document_ids(study_collection, args.source)
                if not selected_documents:
                    raise ValueError("请至少使用 --source 选择一份资料")
                deck = create_deck(study_collection, args.topic, selected_documents, count=args.count)
            else:
                if not args.deck_id:
                    raise ValueError("导出时请提供已保存的卡组编号")
                deck = get_deck(study_collection, args.deck_id)
                if deck is None:
                    raise ValueError(f"资料集“{args.collection}”中不存在学习卡组“{args.deck_id}”")
                if args.topic or args.source:
                    raise ValueError("--topic 和 --source 仅用于创建卡组")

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
