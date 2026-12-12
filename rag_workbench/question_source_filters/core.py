"""将当前知识库的资料选择解析为可检索、可展示的范围。"""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from local_rag.storage import Collection


def resolve_document_scope(
    collection: Collection,
    document_ids: list[int] | None,
) -> dict[str, object]:
    """保留全库与空选择的区别，并拒绝无效或跨知识库资料。"""
    documents = collection.documents()
    selected_ids = None
    if document_ids is not None:
        if not isinstance(document_ids, list) or any(
            type(document_id) is not int or document_id < 1
            for document_id in document_ids
        ):
            raise ValueError("资料范围必须是有效的资料编号列表。")
        selected_ids = list(dict.fromkeys(document_ids))
        by_id = {document["id"]: document for document in documents}
        if any(document_id not in by_id for document_id in selected_ids):
            raise ValueError("所选资料不存在或不属于当前知识库，请刷新资料列表后重试。")
        documents = [by_id[document_id] for document_id in selected_ids]

    return {
        "mode": "all" if selected_ids is None else "selected",
        "document_ids": selected_ids,
        "documents": [
            {"id": document["id"], "title": document["title"]}
            for document in documents
        ],
        "document_count": len(documents),
    }
