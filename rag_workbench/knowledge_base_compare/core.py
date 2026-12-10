"""Side-by-side answers using the existing collection-scoped retrieval."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

from local_rag.answer import answer_question
from local_rag.storage import Collection


def compare_knowledge_bases(
    collection: Collection,
    question: str,
    collections: list[str],
    *,
    limit: int = 5,
    file: str | None = None,
    file_type: str | None = None,
    modified_after: str | None = None,
    modified_before: str | None = None,
) -> dict[str, object]:
    """Retrieve and answer independently in each selected knowledge base."""
    if not isinstance(question, str) or not question.strip():
        raise ValueError("请输入问题。")
    question = question.strip()
    if len(question) > 2000:
        raise ValueError("问题不能超过 2000 个字符。")
    if not isinstance(collections, list) or len(collections) < 2:
        raise ValueError("请至少选择两个知识库。")
    if any(not isinstance(name, str) or not name.strip() for name in collections):
        raise ValueError("请选择有效的知识库。")
    names = [name.strip() for name in collections]
    if len(set(names)) != len(names):
        raise ValueError("请勿重复选择同一知识库。")

    available = {item["name"] for item in collection.list_collections()}
    for name in names:
        if name not in available:
            raise ValueError(f"知识库“{name}”不存在。")
    selected = [collection.for_collection(name) for name in names]

    with ThreadPoolExecutor(max_workers=min(8, len(selected))) as executor:
        pending = [
            executor.submit(
                answer_question,
                item,
                question,
                limit,
                file=file,
                file_type=file_type,
                modified_after=modified_after,
                modified_before=modified_before,
            )
            for item in selected
        ]
        results = []
        for name, future in zip(names, pending):
            answer = future.result()
            if not answer["sources"]:
                answer["answer"] = "该知识库未找到匹配资料，请导入资料或调整问题及筛选条件。"
            if "notice" in answer:
                answer["notice"] = "生成模型暂时不可用，已根据检索原文提取回答。"
            results.append({"collection": name, **answer})

    return {"question": question, "results": results}
