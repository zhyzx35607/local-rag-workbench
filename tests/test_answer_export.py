from local_rag.answer import answer_question
from local_rag.ingest import import_path
from local_rag.web import AnswerExportRequest, create_app


def test_chat_answer_exports_markdown_with_working_citation_target(tmp_path):
    source = tmp_path / "watering.md"
    source.write_text(
        "# Garden care\n\nWater tomatoes deeply in the morning.\n",
        encoding="utf-8",
    )
    app = create_app(tmp_path / "collection.sqlite3")
    import_path(app.state.collection, source)
    question = "When should I water tomatoes?"
    answer = answer_question(app.state.collection, question)
    export_route = next(route for route in app.routes if route.path == "/api/answer-export")
    response = export_route.endpoint(
        AnswerExportRequest(question=question, collection="default", **answer)
    )

    markdown = response.body.decode("utf-8")
    source_url = answer["sources"][0]["url"]
    assert "Water tomatoes deeply in the morning." in markdown
    assert f"[watering.md](<{source_url}>)" in markdown
    assert "watering.md" in markdown
    assert "> Water tomatoes deeply in the morning." in markdown
    assert response.headers["content-disposition"].endswith('filename="answer-note.md"')
