from rag_workbench.search_excerpt_export import render_search_excerpt_markdown


def test_search_excerpt_export_includes_query_scope_and_safe_source_metadata(tmp_path):
    source_path = tmp_path / "private" / "garden-guide.pdf"
    markdown = render_search_excerpt_markdown(
        "何时浇水？",
        {
            "mode": "selected",
            "document_ids": [7],
            "documents": [{"id": 7, "title": "garden-guide.pdf"}],
            "document_count": 1,
            "matched_document_ids": [7],
            "result_count": 1,
        },
        [
            {
                "id": 19,
                "document_id": 7,
                "title": "garden-guide.pdf",
                "file": str(source_path),
                "location": "浇水章节",
                "page": 3,
                "region": {"x0": 10, "y0": 20},
                "excerpt": "清晨浇水并保持叶片干燥。",
            }
        ],
    )

    assert "何时浇水？" in markdown
    assert "范围：已选择的资料" in markdown
    assert "文档数：1" in markdown
    assert "garden-guide.pdf" in markdown
    assert "private" not in markdown
    assert str(source_path) not in markdown
    assert "- 定位：浇水章节" in markdown
    assert "- 页码：第 3 页" in markdown
    assert '- 区域：`{"x0": 10, "y0": 20}`' in markdown
    assert "/source/19" in markdown
    assert "清晨浇水并保持叶片干燥。" in markdown


def test_search_excerpt_export_uses_verified_preview_text_and_page_order():
    markdown = render_search_excerpt_markdown(
        "浇水",
        {"mode": "all", "document_count": 1},
        [
            {
                "text_origin": "original",
                "source_verified": True,
                "collection": "园艺资料",
                "source": {
                    "document_id": 2,
                    "title": "garden.md",
                    "filename": "garden.md",
                    "file_type": "md",
                },
                "hit": {
                    "id": 22,
                    "text": "第二页的原文。",
                    "location": "第二段",
                    "page": 2,
                    "region": {"top": 20, "left": 1},
                },
            },
            {
                "text_origin": "original",
                "source_verified": True,
                "source": {
                    "document_id": 2,
                    "title": "garden.md",
                    "filename": "garden.md",
                    "file_type": "md",
                },
                "hit": {
                    "id": 21,
                    "text": "第一页的原文。",
                    "location": "第一段",
                    "page": 1,
                },
            },
        ],
    )

    assert markdown.index("第一页的原文。") < markdown.index("第二页的原文。")
    assert "原始文件文本（已校验）" in markdown
    assert "collection=园艺资料" in markdown
    assert "- 定位：第一段" in markdown
    assert "- 页码：第 1 页" in markdown


def test_search_excerpt_export_reports_empty_scope_without_fabricating_hits():
    markdown = render_search_excerpt_markdown(
        "不存在的词",
        {
            "mode": "selected",
            "document_ids": [],
            "documents": [],
            "document_count": 0,
            "matched_document_ids": [],
            "result_count": 0,
        },
        [],
    )

    assert "## 命中片段（0）" in markdown
    assert "当前检索范围内没有匹配的原文片段。" in markdown
    assert "### 1." not in markdown


def test_search_excerpt_export_uses_dynamic_fence_for_backticks():
    markdown = render_search_excerpt_markdown(
        "代码",
        {},
        [{"id": 4, "title": "notes.md", "text": "use ```python\nprint('ok')\n```"}],
    )

    assert "````\nuse ```python\nprint('ok')\n```\n````" in markdown
