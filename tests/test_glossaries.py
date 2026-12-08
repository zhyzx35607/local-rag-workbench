import csv

from local_rag.ingest import import_path
from local_rag.storage import Collection
from rag_workbench import glossaries


def test_glossary_keeps_source_provenance_edits_and_exports(tmp_path):
    source = tmp_path / "检索技术说明.txt"
    source.write_text(
        "Retrieval-Augmented Generation (RAG) combines retrieval with generation.\n"
        "RAG is defined as a workflow that retrieves source passages before producing an answer.\n"
        "向量索引是指把文档片段映射到可搜索向量的结构。",
        encoding="utf-8",
    )
    database_path = tmp_path / "collection.sqlite3"
    database = Collection(database_path)
    database.create_collection("专业资料")
    collection = database.for_collection("专业资料")
    import_path(collection, source)
    document_id = collection.documents()[0]["id"]

    candidates = glossaries.extract_candidates(collection, [document_id])
    by_term = {item["term"].casefold(): item for item in candidates}
    rag = by_term["rag"]
    expanded = by_term["retrieval-augmented generation"]
    vector_index = by_term["向量索引"]
    assert rag["source_definition_status"] == "source_defined"
    assert "retrieves source passages" in rag["source_definition"]
    assert "RAG" in expanded["aliases"]
    assert expanded["source_definition_status"] == "not_in_source"
    assert not expanded["source_definition"]
    assert vector_index["source_definition_status"] == "source_defined"
    assert "向量索引是" not in by_term
    assert "向量索引是指" in vector_index["excerpt"]
    assert rag["sources"][0]["location"]
    assert rag["sources"][0]["url"].startswith("/source/")
    assert "collection=%E4%B8%93%E4%B8%9A%E8%B5%84%E6%96%99" in rag["sources"][0]["url"]

    glossary = glossaries.create_glossary(
        collection, "检索术语", [rag, expanded, vector_index]
    )
    rag_id = next(item["id"] for item in glossary["entries"] if item["term"] == "RAG")
    duplicate_id = next(
        item["id"] for item in glossary["entries"]
        if item["term"] == "Retrieval-Augmented Generation"
    )
    before_merge = glossaries.export_markdown(glossary)
    expanded_section = before_merge.split("## Retrieval-Augmented Generation", 1)[1].split("## ", 1)[0]
    assert "**原文定义：** 原文未定义" in expanded_section
    assert "a workflow that retrieves" not in expanded_section
    glossaries.update_entry(
        collection, glossary["id"], rag_id, {"explanation": "用户整理的检索生成工作流解释"}
    )
    reopened_collection = Collection(database_path, "专业资料")
    reopened = glossaries.get_glossary(reopened_collection, glossary["id"])
    reopened_rag = next(item for item in reopened["entries"] if item["id"] == rag_id)
    assert reopened_rag["explanation"] == "用户整理的检索生成工作流解释"
    assert reopened_rag["explanation_origin"] == "user_added"
    merged = glossaries.merge_entries(
        reopened_collection, glossary["id"], rag_id, [duplicate_id]
    )
    assert "Retrieval-Augmented Generation" in merged["aliases"]
    assert merged["source_definition_status"] == "source_defined"
    assert len(merged["sources"]) >= 2
    assert len(glossaries.search_entries(reopened, "retrieval-augmented")) >= 1

    final = glossaries.get_glossary(reopened_collection, glossary["id"])
    markdown = glossaries.export_markdown(final)
    assert "**用户补充：** 用户整理的检索生成工作流解释" in markdown
    assert "/source/" in markdown and "检索技术说明.txt" in markdown
    rows = list(csv.DictReader(glossaries.export_csv(final).splitlines()))
    exported_rag = next(row for row in rows if row["术语"] == "RAG")
    assert exported_rag["解释"] == merged["explanation"]
    assert exported_rag["原文明确定义"] == merged["source_definition"]
    assert "Line " in exported_rag["来源位置"]
    assert "/source/" in exported_rag["来源链接"]
