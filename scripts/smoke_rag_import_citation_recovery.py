#!/usr/bin/env python3
"""通过正式入口运行本地导入、检索和引用恢复冒烟验收。

既有真实冒烟实现位于 ``smoke_import_citation_recovery.py``，CI 和恢复
流程均使用该实现。本文件只提供 ``smoke_rag_*`` 可执行别名，确保使用
RAG 专用名称的调用方仍运行同一套真实 CLI 与 HTTP 校验，而不是另一套
更弱的测试夹具。
"""

from __future__ import annotations

import sys
from pathlib import Path


SCRIPT_DIRECTORY = Path(__file__).resolve().parent


def main() -> int:
    if str(SCRIPT_DIRECTORY) not in sys.path:
        sys.path.insert(0, str(SCRIPT_DIRECTORY))

    from smoke_import_citation_recovery import main as smoke_main

    return smoke_main()


if __name__ == "__main__":
    raise SystemExit(main())
