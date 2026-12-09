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
