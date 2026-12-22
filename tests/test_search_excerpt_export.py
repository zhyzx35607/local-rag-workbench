from types import SimpleNamespace

import pytest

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
    assert "- 定位：第二段" in markdown
    assert "- 页码：第 1 页" in markdown
    assert "- 页码：第 2 页" in markdown
    assert '- 区域：`{"left": 1, "top": 20}`' in markdown
    assert "### 1. garden.md" in markdown
    assert "/source/22?collection=园艺资料" in markdown
    assert "/source/21" in markdown


@pytest.mark.parametrize("mode", ["all", "selected"])
def test_search_excerpt_export_preserves_search_ranking_instead_of_metadata_order(mode):
    passages = [
        {
            "id": 32,
            "document_id": 9,
            "title": "z-policy.pdf",
            "location": "排名第一",
            "page": 9,
            "region": {"x0": 20, "y0": 90},
            "score": 0.25,
            "text": "SEARCH_RANK_FIRST",
        },
        {
            "id": 31,
            "document_id": 9,
            "title": "z-policy.pdf",
            "location": "排名第二",
            "page": 1,
            "region": {"x0": 1, "y0": 10},
            "score": 0.75,
            "text": "SEARCH_RANK_SECOND",
        },
        {
            "id": 1,
            "document_id": 1,
            "title": "a-policy.pdf",
            "location": "排名第三",
            "page": 1,
            "text": "SEARCH_RANK_THIRD",
        },
    ]
    markdown = render_search_excerpt_markdown(
        "policy",
        {
            "mode": mode,
            "document_ids": [1, 9] if mode == "selected" else None,
            "documents": [
                {"id": 1, "title": "a-policy.pdf"},
                {"id": 9, "title": "z-policy.pdf"},
            ],
            "document_count": 2,
        },
        passages,
        preserve_order=True,
    )

    assert "## 命中片段（3）" in markdown
    assert "### 1. z-policy.pdf" in markdown
    assert "### 2. z-policy.pdf" in markdown
    assert "### 3. a-policy.pdf" in markdown
    assert (
        markdown.index("SEARCH_RANK_FIRST")
        < markdown.index("SEARCH_RANK_SECOND")
        < markdown.index("SEARCH_RANK_THIRD")
    )
    assert passages[0]["id"] == 32
    assert passages[1]["id"] == 31
    assert passages[2]["id"] == 1


def test_search_excerpt_export_accepts_current_passage_objects_and_result_generator():
    passages = (
        SimpleNamespace(
            id=identifier,
            document="录音资料",
            title="meeting.wav",
            content=f"录音原文 {identifier}",
            location=location,
            file_type="wav",
            collection="default",
        )
        for identifier, location in ((8, "00:30–00:40"), (2, "00:10–00:20"))
    )

    markdown = render_search_excerpt_markdown("录音", results=passages, preserve_order=True)

    assert markdown.index("录音原文 8") < markdown.index("录音原文 2")
    assert "- 定位：00:30–00:40" in markdown
    assert "- 定位：00:10–00:20" in markdown
    assert "/audio/8" in markdown
    assert "/audio/2" in markdown
    assert "- 页码：" not in markdown
    assert "- 区域：" not in markdown


@pytest.mark.parametrize(
    "source_path",
    ["/home/private/policy.pdf", r"C:\Users\private\policy.pdf"],
)
def test_search_excerpt_export_hides_absolute_metadata_paths(source_path):
    markdown = render_search_excerpt_markdown(
        "policy",
        {
            "mode": "selected",
            "documents": [{"id": 1, "title": source_path}],
            "document_ids": [1],
            "document_count": 1,
        },
        [{
            "id": 4,
            "document_id": 1,
            "title": source_path,
            "file": source_path,
            "url": f"file://{source_path}",
            "location": source_path,
            "text": "可核对的原文。",
        }],
    )

    assert source_path not in markdown
    assert "private" not in markdown
    assert "file://" not in markdown
    assert "- 文档：policy.pdf" in markdown
    assert "### 1. policy.pdf" in markdown
    assert "- 来源文件：policy.pdf" in markdown
    assert "- 定位：policy.pdf" in markdown
    assert "/source/4" in markdown
    assert "可核对的原文。" in markdown


def test_search_excerpt_export_does_not_invent_missing_source_locations():
    markdown = render_search_excerpt_markdown(
        "policy", {}, [{"title": "policy.md", "excerpt": "检索结果中的原文。"}],
    )

    assert "## 命中片段（1）" in markdown
    assert "检索结果中的原文。" in markdown
    assert "- 定位：" not in markdown
    assert "- 页码：" not in markdown
    assert "- 区域：" not in markdown
    assert "- 真实来源：" not in markdown
    assert "校验状态未提供" in markdown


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
