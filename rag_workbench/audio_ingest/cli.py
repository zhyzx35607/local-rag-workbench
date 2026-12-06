"""Installed entry point for importing and transcribing local recordings."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from local_rag.storage import Collection
from local_rag.web import database_path
from rag_workbench.cli_i18n import ChineseArgumentParser

from . import DEFAULT_MODEL, import_audio


def _parser() -> argparse.ArgumentParser:
    parser = ChineseArgumentParser(
        prog="rag-workbench-audio-import",
        description="转写本地录音，并将带时间戳的语音内容编入资料索引",
    )
    parser.add_argument("path", type=Path, help="本地音频文件")
    parser.add_argument("--collection", default="default", help="资料集名称；不存在时会自动创建")
    parser.add_argument(
        "--model",
        default=None,
        help=f"faster-whisper 模型名称或本地模型目录（默认：{DEFAULT_MODEL}；也可使用 LOCAL_RAG_AUDIO_MODEL 环境变量）",
    )
    parser.add_argument("--device", default="cpu", help="faster-whisper 运行设备（默认：cpu）")
    parser.add_argument("--compute-type", default="int8", help="faster-whisper 计算类型（默认：int8）")
    parser.add_argument("--force", action="store_true", help="重新转写并替换未更改的录音记录")
    return parser


def main(argv: list[str] | None = None) -> None:
    parser = _parser()
    args = parser.parse_args(argv)
    try:
        database = Collection(database_path())
        names = {item["name"] for item in database.list_collections()}
        if args.collection not in names:
            database.create_collection(args.collection)
        result = import_audio(
            database.for_collection(args.collection),
            args.path,
            model_name=args.model,
            device=args.device,
            compute_type=args.compute_type,
            force=args.force,
        )
    except (OSError, ValueError) as error:
        parser.error(str(error))
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
