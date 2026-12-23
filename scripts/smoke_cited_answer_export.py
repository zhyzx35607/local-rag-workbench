#!/usr/bin/env python3
"""用临时合成资料验证真实工作台的带引用答案卡导出。"""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

from smoke_answer_card_export import main as run_answer_card_export_smoke


SAMPLE_CONTENT = """# Synthetic Device Return Policy

## Sealed Devices

Factory-sealed devices can be returned within 17 calendar days of purchase. Include the original receipt with the return.
"""
COLLECTION = "合成资料引用导出冒烟"
QUESTION = "How many days can a factory-sealed device be returned?"
EXPECTED_LOCATION = "Heading: Synthetic Device Return Policy › Sealed Devices · line 5"
EXPECTED_EXCERPT = (
    "Factory-sealed devices can be returned within 17 calendar days of purchase. "
    "Include the original receipt with the return."
)
EXPECTED_ANSWER_FRAGMENT = "17 calendar days"


def main() -> int:
    temporary_parent = os.environ.get("TMPDIR") or None
    with tempfile.TemporaryDirectory(
        prefix="cited-answer-export-smoke-",
        dir=temporary_parent,
    ) as temporary_directory:
        sample = Path(temporary_directory) / "synthetic-return-policy.md"
        sample.write_text(SAMPLE_CONTENT, encoding="utf-8")
        return run_answer_card_export_smoke(
            sample=sample,
            collection=COLLECTION,
            question=QUESTION,
            expected_location=EXPECTED_LOCATION,
            expected_excerpt=EXPECTED_EXCERPT,
            expected_answer_fragment=EXPECTED_ANSWER_FRAGMENT,
            verify_no_citations=True,
        )


if __name__ == "__main__":
    raise SystemExit(main())
