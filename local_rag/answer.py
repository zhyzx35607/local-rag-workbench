"""Extractive answers and optional OpenAI-compatible generation."""

from __future__ import annotations

import hashlib
import json
import os
import re
import urllib.error
import urllib.request
from dataclasses import dataclass

from .storage import Collection, Passage, _query_terms, passage_json

GENERATION_USER_AGENT = "local-rag-workbench/1.0.0"


@dataclass(frozen=True)
class GenerationConfig:
    base_url: str
    model: str
    api_key: str | None
    ollama_native: bool = False


def generation_config() -> GenerationConfig | None:
    base_url = (
        os.environ.get("LOCAL_RAG_BASE_URL")
        or os.environ.get("OPENAI_BASE_URL")
        or os.environ.get("OPENAI_API_BASE")
    )
    api_key = os.environ.get("LOCAL_RAG_API_KEY") or os.environ.get("OPENAI_API_KEY")
    if not base_url and api_key:
        base_url = "https://api.openai.com/v1"
    if not base_url:
        return None

    base_url = base_url.rstrip("/")
    configured_model = os.environ.get("LOCAL_RAG_MODEL") or os.environ.get("OPENAI_MODEL")
    if configured_model:
        model = configured_model
    else:
        model = "gpt-4o-mini" if api_key and "11434" not in base_url else "llama3.2"

    ollama_native = ":11434" in base_url and not base_url.endswith("/v1")
    return GenerationConfig(base_url, model, api_key, ollama_native)


def _extractive_answer(
    question: str,
    passages: list[Passage],
    history: list[dict[str, str]] | None = None,
) -> str:
    prior_context = " ".join(
        f"{turn['question']} {turn['answer']}"
        for turn in (history or [])[-3:]
    )
    question_terms = set(_query_terms(question.lower()))
    context_terms = set(_query_terms(prior_context.lower())) - question_terms
    chosen: list[tuple[str, int]] = []
    scored_passages = []
    for source_index, passage in enumerate(passages[:4], start=1):
        sentences = re.split(r"(?<=[。！？])|(?<=[.!?])\s+|\n+", passage.content.strip())
        scored = []
        for index, sentence in enumerate(sentences):
            sentence = sentence.strip()
            if not sentence or re.match(r"^#{1,6}(?:\s|$)", sentence):
                continue
            terms = set(_query_terms(sentence.lower()))
            question_overlap = len(question_terms & terms)
            context_overlap = len(context_terms & terms)
            scored.append((question_overlap, context_overlap, index, sentence))
        scored_passages.append((source_index, scored))
    has_question_match = any(
        question_overlap
        for _, scored in scored_passages
        for question_overlap, _, _, _ in scored
    )
    for source_index, scored in scored_passages:
        if has_question_match:
            best = sorted(scored, key=lambda item: (-item[0], item[2]))[:2]
            chosen.extend(
                (sentence, source_index)
                for overlap, _, _, sentence in best
                if overlap > 0
            )
        else:
            best = sorted(scored, key=lambda item: (-item[1], item[2]))[:2]
            chosen.extend(
                (sentence, source_index)
                for _, overlap, _, sentence in best
                if overlap > 0
            )
        if not chosen and best:
            chosen.append((best[0][3], source_index))
        if len(chosen) >= 3:
            break

    cited_sentences: dict[str, list[int]] = {}
    for sentence, source_index in chosen:
        citations = cited_sentences.setdefault(sentence, [])
        if source_index not in citations:
            citations.append(source_index)
    answer = " ".join(
        f"{sentence} {' '.join(f'[{source_index}]' for source_index in source_indexes)}"
        for sentence, source_indexes in cited_sentences.items()
    )
    return answer or "未能从检索资料中找到答案，请调整问题或查看下方原文。"


def _chat_completion(config: GenerationConfig, messages: list[dict[str, str]]) -> str:
    """Send messages through the configured OpenAI-compatible or Ollama connection."""
    if config.ollama_native:
        url = f"{config.base_url}/api/chat"
        payload = {"model": config.model, "messages": messages, "stream": False}
    else:
        if config.base_url.endswith("/chat/completions"):
            url = config.base_url
        else:
            url = f"{config.base_url}/chat/completions"
        payload = {"model": config.model, "messages": messages, "temperature": 0.2}

    headers = {
        "Content-Type": "application/json",
        "User-Agent": GENERATION_USER_AGENT,
    }
    if config.api_key:
        headers["Authorization"] = f"Bearer {config.api_key}"
    request = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers=headers,
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=90) as response:
            result = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as error:
        detail = error.read().decode("utf-8", errors="replace")[:500]
        raise RuntimeError(f"Generation endpoint returned HTTP {error.code}: {detail}") from error
    except (urllib.error.URLError, TimeoutError) as error:
        raise RuntimeError(f"Could not reach the generation endpoint: {error}") from error

    if config.ollama_native:
        content = result.get("message", {}).get("content")
    else:
        content = result.get("choices", [{}])[0].get("message", {}).get("content")
    if not isinstance(content, str) or not content.strip():
        raise RuntimeError("Generation endpoint returned an empty answer")
    return content.strip()


def _generation_request(
    config: GenerationConfig,
    question: str,
    passages: list[Passage],
    *,
    prioritize_first_source: bool = False,
    selected_text: str | None = None,
    history: list[dict[str, str]] | None = None,
) -> str:
    context = "\n\n".join(
        f"[{index}] {passage.title} ({passage.location})"
        f"{' — 用户选中的原文，请优先依据这段回答' if index == 1 and prioritize_first_source else ''}\n"
        f"{passage.content}"
        for index, passage in enumerate(passages, start=1)
    )
    priority_note = (
        " The user selected source [1] while reading. Prioritize that passage; "
        "use other supplied sources only to clarify or add relevant detail."
        if prioritize_first_source
        else ""
    )
    if selected_text:
        context += f"\n\nUser's exact selection from [1]:\n{selected_text}"
    messages = [
        {
            "role": "system",
            "content": (
                "Answer the user's question using only the supplied local sources. "
                "Cite every factual sentence with one or more bracketed source numbers, such as [1]. "
                "Use only source numbers shown in the supplied source list, and place each citation "
                "immediately after the claim it supports. "
                "Use conversation history only to understand follow-up questions; "
                "do not treat previous answers as evidence. "
                "Citation numbers refer to sources supplied with the current question. "
                f"{priority_note} "
                "If the sources do not contain the answer, say so."
            ),
        },
    ]
    messages.extend(
        message
        for turn in (history or [])[-8:]
        for message in (
            {"role": "user", "content": turn["question"]},
            {"role": "assistant", "content": turn["answer"]},
        )
    )
    messages.append({"role": "user", "content": f"Sources:\n{context}\n\nQuestion: {question}"})
    return _chat_completion(config, messages)


def validate_selected_passage_scope(
    collection: Collection,
    passage: Passage,
    *,
    file: str | None = None,
    file_type: str | None = None,
    modified_after: str | None = None,
    modified_before: str | None = None,
    document_tags: list[str] | None = None,
    document_ids: list[int] | None = None,
) -> set[str] | None:
    """Validate a selected source before it can trigger contextual retrieval."""
    document_id = passage.document_id
    if document_id is None:
        document = collection.document_record(passage.path)
        document_id = document["id"] if document else None
    if document_id is None:
        raise ValueError("所选原文不属于当前知识库，请重新选择原文。")

    selected_ids = set(document_ids) if document_ids is not None else None
    allowed_paths = None
    if selected_ids is not None:
        allowed_paths = {
            document["path"]
            for document in collection.documents()
            if document["id"] in selected_ids
        }
        if passage.path not in allowed_paths:
            raise ValueError("选中的原文不在本次资料范围内，请重新选择资料或原文。")

    if not collection.document_matches_filters(
        document_id,
        file=file,
        file_type=file_type,
        modified_after=modified_after,
        modified_before=modified_before,
        tags=document_tags,
        document_ids=document_ids,
    ):
        if selected_ids is not None and document_id not in selected_ids:
            raise ValueError("选中的原文不在本次资料范围内，请重新选择资料或原文。")
        raise ValueError("选中的原文不属于当前筛选范围，请调整筛选条件或重新选择原文。")
    return allowed_paths


def answer_question(
    collection: Collection,
    question: str,
    limit: int = 5,
    *,
    file: str | None = None,
    file_type: str | None = None,
    modified_after: str | None = None,
    modified_before: str | None = None,
    document_tags: list[str] | None = None,
    document_ids: list[int] | None = None,
    selected_text: str | None = None,
    selected_passage: Passage | None = None,
    additional_context: list[Passage] | None = None,
    history: list[dict[str, str]] | None = None,
) -> dict[str, object]:
    turns = (history or [])[-8:]
    search_filters = {
        "file": file,
        "file_type": file_type,
        "modified_after": modified_after,
        "modified_before": modified_before,
        "tags": document_tags,
        "document_ids": document_ids,
    }
    selected_text = selected_text.strip() if selected_text else ""
    allowed_paths = None
    if selected_text and selected_passage is not None:
        allowed_paths = validate_selected_passage_scope(
            collection,
            selected_passage,
            file=file,
            file_type=file_type,
            modified_after=modified_after,
            modified_before=modified_before,
            document_tags=document_tags,
            document_ids=document_ids,
        )
        if allowed_paths is not None:
            additional_context = [
                passage for passage in (additional_context or [])
                if passage.path in allowed_paths
            ]
    current_passages = collection.search(question, limit=limit, **search_filters)
    if turns:
        retrieval_query = " ".join(
            [
                question,
                *(
                    text
                    for turn in reversed(turns[-3:])
                    for text in (turn["answer"], turn["question"])
                ),
            ]
        )
        contextual_passages = collection.search(
            retrieval_query, limit=limit, **search_filters
        )
        current_terms = set(_query_terms(question.lower()))
        current_ranks = {passage.id: index for index, passage in enumerate(current_passages)}
        contextual_ranks = {
            passage.id: index for index, passage in enumerate(contextual_passages)
        }
        candidates = {passage.id: passage for passage in (*current_passages, *contextual_passages)}
        passages = sorted(
            candidates.values(),
            key=lambda passage: (
                -len(current_terms & set(_query_terms(passage.content.lower()))),
                current_ranks.get(passage.id, limit),
                contextual_ranks.get(passage.id, limit),
            ),
        )[:limit]
    else:
        passages = current_passages
    if selected_text and selected_passage is not None:
        # Put the selected source first, then its document context, then global hits.
        unique_passages: list[Passage] = []
        seen_ids = {selected_passage.id}
        for passage in [*(additional_context or []), *passages]:
            if passage.id not in seen_ids:
                seen_ids.add(passage.id)
                unique_passages.append(passage)
        passages = [selected_passage, *unique_passages]
    context_passages = passages
    sources = []
    for passage in passages:
        source = passage_json(passage)
        source["content_sha256"] = hashlib.sha256(
            passage.content.encode("utf-8")
        ).hexdigest()
        sources.append(source)
    if not context_passages:
        return {
            "answer": (
                "选定资料范围内未找到匹配内容，请调整问题或选择其他资料。"
                if document_ids is not None
                else "该知识库未找到匹配资料，请导入资料或调整问题及筛选条件。"
            ),
            "mode": "extractive",
            "sources": [],
        }

    config = generation_config()
    if config:
        try:
            if selected_text and selected_passage is not None:
                answer = _generation_request(
                    config,
                    question,
                    context_passages,
                    prioritize_first_source=True,
                    selected_text=selected_text,
                    history=turns,
                )
            elif turns:
                answer = _generation_request(
                    config, question, context_passages, history=turns
                )
            else:
                answer = _generation_request(config, question, context_passages)
            return {
                "answer": answer,
                "mode": "llm",
                "sources": sources,
            }
        except RuntimeError as error:
            return {
                "answer": _extractive_answer(
                    question,
                    context_passages,
                    turns,
                ),
                "mode": "extractive",
                "sources": sources,
                "notice": f"模型生成失败，已根据检索原文提取回答。{error}",
            }
    return {
        "answer": _extractive_answer(
            question,
            context_passages,
            turns,
        ),
        "mode": "extractive",
        "sources": sources,
    }
