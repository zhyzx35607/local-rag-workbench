import pytest

from local_rag.ingest import MAX_PASSAGE_CHARS, _markdown_passages, _split_text


def test_markdown_merges_related_short_paragraphs_without_crossing_headings():
    passages = _markdown_passages(
        "# 退款规则\n\n签收后 30 天内可申请退款。\n\n审核后 5 个工作日到账。\n\n"
        "## 退货地址\n\n请寄往一号仓库。\n"
    )

    assert passages == [
        ("签收后 30 天内可申请退款。\n\n审核后 5 个工作日到账。", "Heading: 退款规则 · line 3"),
        ("请寄往一号仓库。", "Heading: 退款规则 › 退货地址 · line 9"),
    ]


@pytest.mark.parametrize("first_length", [598, 599])
def test_short_paragraph_merge_counts_separators_and_keeps_original_offsets(first_length):
    first = "甲" * first_length
    second = "乙" * 600
    text = f"\n\n{first}\n\n{second}\n\n尾段"

    chunks = _split_text(text)

    if first_length == 598:
        assert chunks == [(f"{first}\n\n{second}", 2), ("尾段", 1204)]
    else:
        assert chunks == [(first, 2), (f"{second}\n\n尾段", 603)]
    assert all(len(chunk) <= MAX_PASSAGE_CHARS for chunk, _ in chunks)
    assert all(text[offset:].startswith(chunk) for chunk, offset in chunks)


def test_long_paragraph_flushes_pending_short_paragraph_and_keeps_overlap():
    text = "前段\n\n" + "长" * 1300 + "\n\n后段"

    assert _split_text(text) == [
        ("前段", 0),
        ("长" * 1200, 4),
        ("长" * 260, 1044),
        ("后段", 1306),
    ]


def test_markdown_heading_location_skips_leading_blank_lines():
    passages = _markdown_passages("# Title\n\n\nEvidence marker.\n")

    assert passages == [("Evidence marker.", "Heading: Title · line 4")]


def test_markdown_document_location_skips_leading_blank_lines_without_heading():
    passages = _markdown_passages("\n\nEvidence marker.\n")

    assert passages == [("Evidence marker.", "Heading: Document · line 3")]


def test_markdown_heading_only_location_skips_leading_blank_lines():
    passages = _markdown_passages("\n\n# Evidence marker\n")

    assert passages == [("# Evidence marker", "Heading: Document · line 3")]


def test_markdown_long_chunk_location_starts_after_overlap_newline():
    text = "# Title\n" + "a" * 1040 + "\n" + "b" * 400

    passages = _markdown_passages(text)

    assert len(passages) == 2
    assert passages[1][0].startswith("b")
    assert passages[1][1] == "Heading: Title · line 3"
