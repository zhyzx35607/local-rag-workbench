from rag_workbench.library_catalog import render_catalog_html


def test_catalog_html_is_self_contained_searchable_and_escapes_entries():
    page = render_catalog_html(
        [
            {
                "title": '<指南><script>alert("x")</script>',
                "summary": "可离线阅读 & 分享。",
                "source_url": "/source/7?collection=示例",
                "source_label": "查看原文",
                "path": "/资料/指南.md",
            }
        ],
        "示例资料集",
    )

    assert page.startswith("<!doctype html>")
    assert "<script>alert(\"x\")</script>" not in page
    assert "&lt;指南&gt;" in page
    assert 'href="/source/7?collection=示例"' in page
    assert "按标题筛选" in page and "data-title=" in page
    assert "可离线打开" in page and "<script src=" not in page


def test_catalog_shows_no_match_state_and_does_not_fake_a_source_link():
    page = render_catalog_html(
        [{"title": "RAG 指南", "summary": "检索与引用", "source_url": "javascript:alert(1)"}]
    )

    assert 'id="no-results" hidden' in page
    assert "没有符合条件的资料" in page
    assert "javascript:" not in page
    assert "暂无来源信息" in page
    assert "includes(query)" in page and "toLowerCase()" in page
