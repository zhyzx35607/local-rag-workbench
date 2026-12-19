from local_rag import answer as answer_module
from local_rag.answer import (
    GenerationConfig,
    _extractive_answer,
    _generation_request,
    answer_question,
)
from local_rag.ingest import import_path
from local_rag.storage import Collection, Passage


def _passage(passage_id: int, content: str) -> Passage:
    return Passage(
        id=passage_id,
        document=f"document-{passage_id}.txt",
        title=f"Document {passage_id}",
        content=content,
        location=f"Line {passage_id}",
    )


def test_extractive_answer_numbers_each_hit_paragraph():
    passages = [
        _passage(1, "The bridge was built by the county in 1998."),
        _passage(2, "A new bridge was built by the city in 2004."),
    ]

    answer = _extractive_answer("Who built the bridge?", passages)

    assert answer == (
        "The bridge was built by the county in 1998. [1] "
        "A new bridge was built by the city in 2004. [2]"
    )


def test_duplicate_extractive_sentence_collects_each_supporting_source():
    repeated_sentence = "The route closes at sunset."
    passages = [
        _passage(1, repeated_sentence),
        _passage(2, repeated_sentence),
    ]

    answer = _extractive_answer("When does the route close?", passages)

    assert answer == f"{repeated_sentence} [1] [2]"


def test_extractive_answer_without_passages_has_no_citation():
    answer = _extractive_answer("What color is the bridge?", [])

    assert answer == "未能从检索资料中找到答案，请调整问题或查看下方原文。"


def test_answer_question_keeps_existing_result_fields_and_cites_source(tmp_path, monkeypatch):
    source = tmp_path / "garden.txt"
    source.write_text("Water tomatoes deeply in the morning.", encoding="utf-8")
    collection = Collection(tmp_path / "collection.sqlite3")
    import_path(collection, source)
    monkeypatch.setattr(answer_module, "generation_config", lambda: None)

    result = answer_question(collection, "When should I water tomatoes?")

    assert result["answer"].endswith("[1]")
    assert result["mode"] == "extractive"
    assert result["sources"][0]["title"] == "garden.txt"


def test_generation_prompt_uses_current_source_numbers(monkeypatch):
    captured: dict[str, object] = {}

    def fake_chat_completion(_config, messages):
        captured["messages"] = messages
        return "The bridge is county-owned. [1]"

    monkeypatch.setattr(answer_module, "_chat_completion", fake_chat_completion)
    passages = [_passage(1, "The county owns the bridge.")]

    answer = _generation_request(
        GenerationConfig("http://localhost/v1", "test-model", None),
        "Who owns the bridge?",
        passages,
    )

    messages = captured["messages"]
    assert answer.endswith("[1]")
    assert "every factual sentence" in messages[0]["content"]
    assert "[1] Document 1 (Line 1)" in messages[-1]["content"]
