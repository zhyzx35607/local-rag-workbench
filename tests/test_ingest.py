from local_rag.ingest import _markdown_passages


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
