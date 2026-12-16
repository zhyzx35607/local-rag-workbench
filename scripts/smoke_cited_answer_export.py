#!/usr/bin/env python3
"""运行带引用 Markdown 答案卡的真实浏览器验收。"""

from smoke_answer_card_export import main


if __name__ == "__main__":
    raise SystemExit(main(verify_no_citations=True))
