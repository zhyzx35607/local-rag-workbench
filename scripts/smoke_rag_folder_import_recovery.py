#!/usr/bin/env python3
"""运行真实工作台文件夹导入、检索和引用验收。"""

from __future__ import annotations

import sys
from pathlib import Path


SCRIPT_DIRECTORY = Path(__file__).resolve().parent


def main() -> int:
    if str(SCRIPT_DIRECTORY.parent) not in sys.path:
        sys.path.insert(0, str(SCRIPT_DIRECTORY.parent))

    from rag_workbench.cli_i18n import ChineseArgumentParser

    parser = ChineseArgumentParser(
        description="启动真实工作台与 Chromium，验收文件夹导入、离线问答和引用原文。",
        epilog="需要 Chromium、OCR 依赖及 Tesseract 英文和简体中文语言包。验收记录保留在输出的临时目录。",
    )
    parser.parse_args()

    if str(SCRIPT_DIRECTORY) not in sys.path:
        sys.path.insert(0, str(SCRIPT_DIRECTORY))

    from smoke_folder_import import main as smoke_main

    return smoke_main()


if __name__ == "__main__":
    raise SystemExit(main())
