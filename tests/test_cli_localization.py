from __future__ import annotations

import argparse

import pytest

from local_rag.cli import _parser as workbench_parser
from local_rag.cli import _table_filter
from rag_workbench.audio_ingest.cli import _parser as audio_parser
from rag_workbench.batch_answers.cli import _parser as batch_parser
from rag_workbench.ocr_ingest import _parser as ocr_parser
from rag_workbench.table_answers.__main__ import _parser as table_parser


def _all_parsers(parser: argparse.ArgumentParser):
    yield parser
    for action in parser._actions:
        if isinstance(action, argparse._SubParsersAction):
            for child in action.choices.values():
                yield from _all_parsers(child)


@pytest.mark.parametrize(
    ("parser_factory", "expected_text"),
    [
        (workbench_parser, "按比较维度对照 2 到 4 份资料并查看原文依据"),
        (audio_parser, "转写本地录音"),
        (batch_parser, "根据资料集回答问题清单"),
        (ocr_parser, "使用本地 Tesseract OCR 导入 PDF"),
        (table_parser, "根据 CSV 和 Excel 表格数据计算答案"),
    ],
)
def test_cli_help_uses_simplified_chinese(parser_factory, expected_text: str) -> None:
    parser = parser_factory()
    help_texts = [child.format_help() for child in _all_parsers(parser)]

    assert any(expected_text in help_text for help_text in help_texts)
    for parser, help_text in zip(_all_parsers(parser_factory()), help_texts, strict=True):
        assert "用法：" in help_text
        if parser._positionals._group_actions:
            assert "位置参数:" in help_text
        if parser._optionals._group_actions:
            assert "选项:" in help_text


@pytest.mark.parametrize(
    ("expression", "expected"),
    [
        ("备注为空", {"column": "备注", "operator": "is blank", "value": None}),
        ("备注不为空", {"column": "备注", "operator": "is not blank", "value": None}),
        ("Category is blank", {"column": "Category", "operator": "is blank", "value": None}),
        ("Category is not blank", {"column": "Category", "operator": "is not blank", "value": None}),
    ],
)
def test_table_filter_accepts_chinese_blank_syntax_and_existing_english(
    expression: str, expected: dict[str, object]
) -> None:
    assert _table_filter(expression) == expected
