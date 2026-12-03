from local_rag.document_compare import compare_documents
from local_rag.ingest import import_path
from local_rag.storage import Collection


def test_comparison_retrieves_from_each_selected_document_and_cites_its_passages(tmp_path):
    alpha = tmp_path / "alpha.md"
    beta = tmp_path / "beta.md"
    distractor = tmp_path / "distractor.md"
    alpha.write_text("# Cancellation\n\nAlpha uses the ALPHAKEY cancellation window.\n", encoding="utf-8")
    beta.write_text("# Cancellation\n\nBeta uses the BETAKEY cancellation window.\n", encoding="utf-8")
    distractor.write_text("# Notes\n\nThe ALPHAKEY is stored in a separate reference file.\n", encoding="utf-8")
    collection = Collection(tmp_path / "collection.sqlite3")
    import_path(collection, tmp_path)
    documents = {item["title"]: item for item in collection.documents()}

    result = compare_documents(
        collection,
        documents["alpha.md"]["id"],
        documents["beta.md"]["id"],
        "ALPHAKEY BETAKEY cancellation window",
        synthesize=False,
    )

    alpha_sources = result["sides"]["a"]["sources"]
    beta_sources = result["sides"]["b"]["sources"]
    assert alpha_sources and beta_sources
    assert all(source["title"] == "alpha.md" for source in alpha_sources)
    assert all(source["title"] == "beta.md" for source in beta_sources)
    for expected_title, sources in (("alpha.md", alpha_sources), ("beta.md", beta_sources)):
        for source in sources:
            passage = collection.passage(source["id"])
            assert passage is not None
            assert passage.title == expected_title
            assert source["url"] == f"/source/{passage.id}"
    assert "ALPHAKEY" in result["markdown"] and "BETAKEY" in result["markdown"]


def test_missing_evidence_stays_empty_instead_of_claiming_an_answer(tmp_path):
    alpha = tmp_path / "alpha.md"
    beta = tmp_path / "beta.md"
    alpha.write_text("# Cancellation\n\nThe ALPHAKEY cancellation period is 30 days.\n", encoding="utf-8")
    beta.write_text("# Deployment\n\nThe release requires a signed build manifest.\n", encoding="utf-8")
    collection = Collection(tmp_path / "collection.sqlite3")
    import_path(collection, tmp_path)
    documents = {item["title"]: item for item in collection.documents()}

    result = compare_documents(
        collection,
        documents["alpha.md"]["id"],
        documents["beta.md"]["id"],
        "What is the ALPHAKEY cancellation period?",
        synthesize=False,
    )

    assert result["sides"]["a"]["has_evidence"] is True
    assert result["sides"]["b"]["has_evidence"] is False
    assert result["sides"]["b"]["sources"] == []
    assert "No matching evidence was found in beta.md" in result["synthesis"]
    assert "No matching evidence found" in result["markdown"]
