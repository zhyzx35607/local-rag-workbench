#!/usr/bin/env python3
"""通过真实网页入口验证带引用答案卡的预览、下载和出处。"""

from __future__ import annotations

from pathlib import Path

from smoke_answer_card_export import main as run_answer_card_export_smoke


ROOT = Path(__file__).resolve().parents[1]
SAMPLE = ROOT / "examples" / "answer_export" / "退款须知.md"
COLLECTION = "带引用答案卡冒烟验证"
QUESTION = "未拆封商品购买后多少天内可以申请退款？"
EXPECTED_LOCATION = "Heading: 退款须知 › 申请期限 · line 5"
EXPECTED_EXCERPT = "未拆封商品自购买之日起 30 天内可申请退款。退货前请保留订单号并联系客服。"


def main() -> int:
    """用仓库中的真实样例资料完成一次带引用答案卡导出。"""
    return run_answer_card_export_smoke(
        sample=SAMPLE,
        collection=COLLECTION,
        question=QUESTION,
        expected_location=EXPECTED_LOCATION,
        expected_excerpt=EXPECTED_EXCERPT,
        expected_answer_fragment="30 天内可申请退款",
        verify_no_citations=True,
    )


if __name__ == "__main__":
    raise SystemExit(main())
