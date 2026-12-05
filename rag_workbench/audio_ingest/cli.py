"""Installed entry point for importing and transcribing local recordings."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from local_rag.storage import Collection
from local_rag.web import database_path

from . import DEFAULT_MODEL, import_audio


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="rag-workbench-audio-import",
        description="Transcribe a local recording and index its timestamped speech",
    )
    parser.add_argument("path", type=Path, help="Local audio recording")
    parser.add_argument("--collection", default="default", help="Collection name (created if missing)")
    parser.add_argument(
        "--model",
        default=None,
        help=f"faster-whisper model name or local model directory (default: {DEFAULT_MODEL}; LOCAL_RAG_AUDIO_MODEL also works)",
    )
    parser.add_argument("--device", default="cpu", help="faster-whisper device (default: cpu)")
    parser.add_argument("--compute-type", default="int8", help="faster-whisper compute type (default: int8)")
    parser.add_argument("--force", action="store_true", help="Transcribe and replace an unchanged recording")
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
