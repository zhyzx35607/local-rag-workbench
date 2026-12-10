from local_rag.storage import Collection
from rag_workbench.answer_bookmarks import create_bookmark
from rag_workbench.answer_notebook import search_bookmarks


def test_answer_notebook_searches_question_answer_source_and_notes(tmp_path):
    collection = Collection(tmp_path / "knowledge.sqlite3")
    bookmark = create_bookmark(
        collection,
        "柠檬树何时浇水？",
        "土壤表层变干后浇水。",
        [{"title": "果树养护指南", "excerpt": "避免根部积水。"}],
        topic="植物养护",
        note="记住排水。",
    )

    assert [item["id"] for item in search_bookmarks(collection, "柠檬树 浇水")] == [
        bookmark["id"]
    ]
    assert [item["id"] for item in search_bookmarks(collection, "积水")] == [
        bookmark["id"]
    ]
    assert [item["id"] for item in search_bookmarks(collection, "排水")] == [
        bookmark["id"]
    ]
    assert search_bookmarks(collection, "完全无关") == []
