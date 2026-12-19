#!/usr/bin/env python3
"""运行带引用 Markdown 答案卡的真实浏览器端到端冒烟。"""

from smoke_answer_card_export import main as run_answer_card_export_smoke


def main() -> int:
    """验证本地检索结果、对应原文引用及答案卡 Markdown 下载。"""
    return run_answer_card_export_smoke(verify_no_citations=True)


if __name__ == "__main__":
    raise SystemExit(main())
