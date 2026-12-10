from local_rag.answer import answer_question
from local_rag.ingest import import_path
from local_rag.storage import Collection
from rag_workbench.answer_bookmarks import (
    create_bookmark,
    delete_bookmark,
    get_bookmark,
    list_bookmarks,
    render_bookmark_markdown,
    update_bookmark,
)


def test_answer_bookmark_keeps_sources_through_edit_export_and_restart(tmp_path):
    database_path = tmp_path / "knowledge.sqlite3"
    source_path = tmp_path / "refund-policy.md"
    source_path.write_text(
        "Refunds are available within 30 days of purchase.", encoding="utf-8"
    )
    collection = Collection(database_path)
    import_path(collection, source_path)

    answer = answer_question(collection, "When are refunds available?")
    bookmark = create_bookmark(
        collection,
        "When are refunds available?",
        str(answer["answer"]),
        answer["sources"],
        mode=str(answer["mode"]),
        topic="退款政策",
        note="复习退货期限",
    )

    assert bookmark["sources"] == answer["sources"]
    assert [item["id"] for item in list_bookmarks(collection, "退款政策")] == [
        bookmark["id"]
    ]
    edited = update_bookmark(
        collection, bookmark["id"], topic="售后", note="复习 30 天期限"
    )
    assert edited["answer"] == bookmark["answer"]
    assert edited["sources"] == bookmark["sources"]

    restored = get_bookmark(Collection(database_path), bookmark["id"])
    markdown = render_bookmark_markdown(restored, "https://workbench.example")
    assert "**主题：** 售后" in markdown
    assert "复习 30 天期限" in markdown
    assert "https://workbench.example/source/" in markdown
    assert "refund-policy.md" in markdown

    assert delete_bookmark(collection, bookmark["id"])
    assert get_bookmark(collection, bookmark["id"]) is None
