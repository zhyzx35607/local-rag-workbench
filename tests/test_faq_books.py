import pytest

from local_rag.answer import answer_question
from local_rag.ingest import import_path
from local_rag.storage import Collection
from rag_workbench import faq_books


def test_book_edits_order_and_source_snapshots_survive_reopening(tmp_path, monkeypatch):
    for name in (
        "LOCAL_RAG_BASE_URL", "LOCAL_RAG_MODEL", "LOCAL_RAG_API_KEY",
        "OPENAI_BASE_URL", "OPENAI_API_BASE", "OPENAI_MODEL", "OPENAI_API_KEY",
    ):
        monkeypatch.delenv(name, raising=False)
    source_file = tmp_path / "退款说明.md"
    source_file.write_text(
        "# 退款\n\n未使用的商品可在购买后 30 天内申请全额退款。审核通过后，退款会在 5 个工作日内到账。\n",
        encoding="utf-8",
    )
    database_path = tmp_path / "collection.sqlite3"
    database = Collection(database_path)
    database.create_collection("support")
    collection = database.for_collection("support")
    import_path(collection, source_file)

    first = answer_question(collection, "未使用商品的退款期限是多久？")
    second = answer_question(collection, "审核通过后多久到账？")
    assert first["sources"] and second["sources"]

    book = faq_books.create_book(collection, "退款常见问题")
    book = faq_books.add_item(
        collection, book["id"], "未使用商品的退款期限是多久？", first["answer"], first["sources"]
    )
    first_item_id = book["items"][0]["id"]
    book = faq_books.add_item(
        collection, book["id"], "审核通过后多久到账？", second["answer"], second["sources"]
    )
    second_item_id = book["items"][1]["id"]
    book = faq_books.update_item(
        collection, book["id"], first_item_id,
        "未使用商品可以在多久内退款？", "购买后 30 天内可申请全额退款。",
    )
    book = faq_books.reorder_items(collection, book["id"], [second_item_id, first_item_id])
    book = faq_books.update_book(collection, book["id"], "退款与到账常见问题")

    reopened = faq_books.get_book(Collection(database_path, "support"), book["id"])
    assert reopened["title"] == "退款与到账常见问题"
    assert [item["id"] for item in reopened["items"]] == [second_item_id, first_item_id]
    assert reopened["items"][1]["question"] == "未使用商品可以在多久内退款？"
    assert reopened["items"][1]["answer"] == "购买后 30 天内可申请全额退款。"
    citation = reopened["items"][1]["sources"][0]
    assert citation["excerpt"] == first["sources"][0]["excerpt"]
    assert citation["title"] == source_file.name
    assert citation["url"].startswith("/source/")
    assert "collection=support" in citation["url"]
    assert faq_books.list_books(collection)[0]["items"] == 2

    markdown, markdown_name, markdown_type = faq_books.export_book(reopened, "markdown")
    assert "## 目录" in markdown
    assert "审核通过后多久到账？" in markdown
    assert "购买后 30 天内可申请全额退款。" in markdown
    assert citation["excerpt"] in markdown
    assert citation["title"] in markdown and citation["url"] in markdown
    assert markdown_name.endswith(".md")
    assert markdown_type == "text/markdown;charset=utf-8"

    standalone, html_name, html_type = faq_books.export_book(reopened, "html")
    assert '<html lang="zh-CN">' in standalone
    assert "目录" in standalone and "审核通过后多久到账？" in standalone
    assert citation["excerpt"] in standalone
    assert citation["title"] in standalone and citation["url"] in standalone
    assert "<style>" in standalone and html_name.endswith(".html")
    assert html_type == "text/html;charset=utf-8"

    book = faq_books.delete_item(collection, book["id"], second_item_id)
    assert len(book["items"]) == 1
    assert faq_books.delete_book(collection, book["id"])
    assert not faq_books.delete_book(collection, book["id"])
    assert faq_books.update_book(collection, book["id"], "不存在") is None
    assert faq_books.list_books(collection) == []


def test_reorder_requires_every_item_once_and_exports_escape_html(tmp_path):
    database = Collection(tmp_path / "collection.sqlite3")
    book = faq_books.create_book(database, '<img src=x onerror="alert(1)">')
    book = faq_books.add_item(
        database, book["id"], "A < B?", "Use < and > carefully.",
        [{"title": "<script>", "excerpt": "quoted <evidence>", "location": "§1"}],
    )
    with pytest.raises(ValueError):
        faq_books.reorder_items(database, book["id"], ["unknown"])

    standalone, _, _ = faq_books.export_book(book, "html")
    assert "<script>" not in standalone
    assert "&lt;script&gt;" in standalone
    assert "&lt;img" in standalone
