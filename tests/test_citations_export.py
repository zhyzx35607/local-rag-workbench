from rag_workbench.citations_export import render_citation_list_markdown


def test_citation_list_includes_only_sources_referenced_by_answer():
    markdown = render_citation_list_markdown(
        {
            "answer": "根据浇水规定，应在清晨浇水。[2]",
            "sources": [
                {"title": "无关资料", "excerpt": "不应导出"},
                {"title": "浇水指南", "excerpt": "清晨浇水。"},
            ],
        }
    )

    assert "[2] **浇水指南**" in markdown
    assert "> 清晨浇水。" in markdown
    assert "无关资料" not in markdown
    assert "不应导出" not in markdown


def test_citation_list_includes_location_page_excerpt_and_absolute_locator():
    markdown = render_citation_list_markdown(
        {
            "answer": "请参照第二页。[4]",
            "sources": [
                {
                    "citation_number": 4,
                    "file": "manuals/garden-guide.pdf",
                    "location": "Heading: Watering",
                    "page": 2,
                    "content": "Use a slow, steady stream near the roots.\nKeep leaves dry.",
                    "excerpt": "A shorter generated excerpt.",
                    "url": "/source/27?collection=garden",
                }
            ],
        },
        base_url="https://workbench.example/",
    )

    assert "[4] [garden-guide.pdf](<https://workbench.example/source/27?collection=garden>)" in markdown
    assert "Heading: Watering · 第 2 页" in markdown
    assert "> Use a slow, steady stream near the roots.\n  > Keep leaves dry." in markdown
    assert "A shorter generated excerpt." not in markdown


def test_citation_list_orders_explicit_citation_numbers():
    markdown = render_citation_list_markdown(
        {
            "answer": "请参照两项规定。[2][1]",
            "sources": [
                {"citation_number": 2, "title": "第二项"},
                {"citation_number": 1, "title": "第一项"},
            ],
        }
    )

    assert markdown.index("[1] **第一项**") < markdown.index("[2] **第二项**")


def test_citation_list_handles_empty_sources():
    markdown = render_citation_list_markdown({"answer": "没有找到相关资料。", "sources": []})

    assert markdown == "## 引用来源\n\n本条回答未附原文出处。\n"
