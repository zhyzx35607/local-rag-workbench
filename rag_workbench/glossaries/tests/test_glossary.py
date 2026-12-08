from rag_workbench.glossaries import (
    add_entry,
    create_glossary,
    export_csv,
    export_markdown,
    extract_candidates,
    get_glossary,
    merge_entries,
    search_entries,
    update_entry,
)
from local_rag.ingest import import_path
from local_rag.storage import Collection


def test_extracted_terms_keep_evidence_through_edits_merge_and_exports(tmp_path):
    source_file = tmp_path / "检索技术说明.md"
    source_file.write_text(
        "# 检索技术\n\n"
        "检索增强生成（RAG）是将外部知识检索与文本生成结合的方法。\n"
        "向量数据库（Vector Database）用于保存嵌入向量。\n"
        "Chunking divides long documents into smaller passages.\n",
        encoding="utf-8",
    )
    collection = Collection(tmp_path / "collection.sqlite3")
    import_path(collection, source_file)
    document_id = collection.documents()[0]["id"]

    candidates = extract_candidates(collection, [document_id])
    rag = next(item for item in candidates if item["term"] == "RAG")
    assert rag["source_definition_status"] == "not_in_source"
    expanded = next(item for item in candidates if item["term"] == "检索增强生成")
    assert expanded["source_definition_status"] == "source_defined"
    assert expanded["sources"][0]["location"]
    assert expanded["sources"][0]["url"].startswith("/source/")

    forged = {
        **rag,
        "explanation": "未通过模型端点生成的解释",
        "explanation_origin": "model_generated",
        "source_definition": "这段文字并不存在于资料中",
        "source_definition_status": "source_defined",
        "excerpt": "伪造的原文摘句",
        "sources": [{**rag["sources"][0], "url": "https://example.invalid/"}],
    }
    checked = create_glossary(collection, "来源核验", [forged])["entries"][0]
    assert checked["source_definition_status"] == "not_in_source"
    assert not checked["source_definition"]
    assert checked["excerpt"] == rag["sources"][0]["excerpt"]
    assert checked["sources"][0]["url"].startswith("/source/")
    assert checked["explanation_origin"] == "user_added"

    glossary = create_glossary(collection, "检索技术术语", [expanded, rag])
    rag_entry = next(item for item in glossary["entries"] if item["term"] == "RAG")
    rag_entry = update_entry(collection, glossary["id"], rag_entry["id"], {"explanation": "检索增强生成的缩写"})
    manual = add_entry(collection, glossary["id"], {"term": "Retrieval Augmentation", "aliases": ["RA"]})
    merged = merge_entries(collection, glossary["id"], rag_entry["id"], [manual["id"]])

    reopened = get_glossary(Collection(tmp_path / "collection.sqlite3"), glossary["id"])
    merged = next(item for item in reopened["entries"] if item["id"] == merged["id"])
    assert merged["explanation"] == "检索增强生成的缩写"
    assert merged["explanation_origin"] == "user_added"
    assert "Retrieval Augmentation" in merged["aliases"]
    assert len(search_entries(reopened, "retrieval")) == 1

    markdown = export_markdown(reopened)
    csv_text = export_csv(reopened)
    assert "原文未定义" in markdown and "用户补充" in markdown
    assert "模型补充" not in markdown
    assert "原文有明确定义" in csv_text and "检索增强生成的缩写" in csv_text
    assert merged["explanation"] in markdown and merged["explanation"] in csv_text
