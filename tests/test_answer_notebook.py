from local_rag.storage import Collection
from rag_workbench.answer_bookmarks import create_bookmark
from rag_workbench.answer_notebook import search_bookmarks


def test_answer_notebook_searches_question_answer_source_and_notes(tmp_path):
    collection = Collection(tmp_path / "knowledge.sqlite3")
    bookmark = create_bookmark(
        collection,
        "柠檬树何时浇水？",
        "土壤表层变干后浇水。",
        [{
            "id": 987,
            "title": "果树养护指南",
            "document": "Lemon.md",
            "location": "第 3 章",
            "excerpt": "避免根部积水。",
            "url": "/source/987?collection=metadata-only",
        }],
        topic="植物养护",
        note="记住排水。",
    )

    for query in ("", "柠檬树 浇水", "柠檬树 积水", "果树养护指南", "LEMON", "第 3 章", "排水"):
        assert [item["id"] for item in search_bookmarks(collection, query)] == [
            bookmark["id"]
        ]
    for query in ("完全无关", "title", "987", "metadata-only"):
        assert search_bookmarks(collection, query) == []
