"""Document-scoped evidence retrieval and comparison output."""

from __future__ import annotations

import json
import re
import urllib.error
import urllib.request

from .answer import GENERATION_USER_AGENT, GenerationConfig, generation_config
from .storage import Collection, Passage, passage_json


def _model_synthesis(
    config: GenerationConfig,
    question: str,
    left: list[Passage],
    right: list[Passage],
) -> str:
    context_parts = []
    for side, passages in (("A", left), ("B", right)):
        for index, passage in enumerate(passages, start=1):
            context_parts.append(
                f"[{side}{index}] {passage.title} ({passage.location})\n{passage.content}"
            )
    context = "\n\n".join(context_parts)
    messages = [
        {
            "role": "system",
            "content": (
                "Compare the supplied passages for the user's question. Use only these sources. "
                "Cite each factual statement with its source marker, such as [A1] or [B1]. "
                "Use evidence from both documents and identify agreements and differences. "
                "Do not infer a term that the passages do not state."
            ),
        },
        {"role": "user", "content": f"Sources:\n{context}\n\nQuestion: {question}"},
    ]
    if config.ollama_native:
        url = f"{config.base_url}/api/chat"
        payload = {"model": config.model, "messages": messages, "stream": False}
    else:
        url = (
            config.base_url
            if config.base_url.endswith("/chat/completions")
            else f"{config.base_url}/chat/completions"
        )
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
            body = response.read().decode("utf-8")
    except urllib.error.HTTPError as error:
        detail = error.read().decode("utf-8", errors="replace")[:500]
        raise RuntimeError(f"Generation endpoint returned HTTP {error.code}: {detail}") from error
    except (urllib.error.URLError, TimeoutError) as error:
        raise RuntimeError(f"Could not reach the generation endpoint: {error}") from error
    try:
        result = json.loads(body)
    except json.JSONDecodeError as error:
        raise RuntimeError("Generation endpoint returned invalid JSON") from error

    if config.ollama_native:
        content = result.get("message", {}).get("content")
    else:
        content = result.get("choices", [{}])[0].get("message", {}).get("content")
    if not isinstance(content, str) or not content.strip():
        raise RuntimeError("Generation endpoint returned an empty comparison")

    expected = {f"A{index}" for index in range(1, len(left) + 1)}
    expected.update(f"B{index}" for index in range(1, len(right) + 1))
    citations = set(re.findall(r"\[([AB]\d+)\]", content))
    if not citations.issubset(expected) or not any(item.startswith("A") for item in citations) or not any(
        item.startswith("B") for item in citations
    ):
        raise RuntimeError("The model did not cite evidence from both documents")
    return content.strip()


def _markdown_source(source: dict[str, object], citation: str) -> str:
    title = str(source["title"]).replace("[", "\\[").replace("]", "\\]")
    location = str(source["location"]).replace("[", "\\[").replace("]", "\\]")
    url = str(source["url"])
    excerpt = str(source["excerpt"]).replace("|", "\\|").replace("\n", "<br>")
    return f"[{citation}] [{title} · {location}]({url})<br>{excerpt}"


def _markdown_export(
    question: str,
    document_a: dict[str, object],
    document_b: dict[str, object],
    sources_a: list[dict[str, object]],
    sources_b: list[dict[str, object]],
    synthesis: str | None,
    mode: str,
    notice: str | None,
) -> str:
    evidence_a = "<br><br>".join(
        _markdown_source(source, f"A{index}") for index, source in enumerate(sources_a, start=1)
    ) or "_No matching evidence found._"
    evidence_b = "<br><br>".join(
        _markdown_source(source, f"B{index}") for index, source in enumerate(sources_b, start=1)
    ) or "_No matching evidence found._"
    title_a = str(document_a["title"]).replace("|", "\\|")
    title_b = str(document_b["title"]).replace("|", "\\|")
    lines = [
        "# Document comparison",
        "",
        f"**Question:** {question}",
        "",
        f"**Mode:** {'Configured-model synthesis' if mode == 'llm' else 'Evidence comparison'}",
        "",
    ]
    if synthesis:
        lines.extend(["## Comparison", "", synthesis, ""])
    if notice:
        lines.extend([notice, ""])
    lines.extend(
        [
            "## Retrieved evidence",
            "",
            f"| {title_a} | {title_b} |",
            "| --- | --- |",
            f"| {evidence_a} | {evidence_b} |",
            "",
        ]
    )
    return "\n".join(lines)


def compare_documents(
    collection: Collection,
    document_a_id: int,
    document_b_id: int,
    question: str,
    limit: int = 5,
    synthesize: bool = True,
) -> dict[str, object]:
    question = question.strip()
    if not question:
        raise ValueError("Enter a comparison question")
    if len(question) > 2000:
        raise ValueError("Comparison question is too long")
    if document_a_id == document_b_id:
        raise ValueError("Choose two different documents")

    document_a = collection.document(document_a_id)
    document_b = collection.document(document_b_id)
    if document_a is None:
        raise ValueError(f"Document {document_a_id} was not found")
    if document_b is None:
        raise ValueError(f"Document {document_b_id} was not found")

    passages_a = collection.search_document(document_a_id, question, limit=limit)
    passages_b = collection.search_document(document_b_id, question, limit=limit)
    sources_a = [passage_json(passage) for passage in passages_a]
    sources_b = [passage_json(passage) for passage in passages_b]
    side_a = {
        "document": {"id": document_a["id"], "title": document_a["title"]},
        "has_evidence": bool(sources_a),
        "sources": sources_a,
    }
    side_b = {
        "document": {"id": document_b["id"], "title": document_b["title"]},
        "has_evidence": bool(sources_b),
        "sources": sources_b,
    }

    synthesis = None
    notice = None
    mode = "evidence"
    if not sources_a or not sources_b:
        missing = []
        if not sources_a:
            missing.append(str(document_a["title"]))
        if not sources_b:
            missing.append(str(document_b["title"]))
        names = " and ".join(missing)
        synthesis = f"No matching evidence was found in {names}. No comparison claim is available for the missing evidence."
    elif not synthesize:
        notice = "Model synthesis was disabled. Compare the retrieved passages below."
    else:
        config = generation_config()
        if config is None:
            notice = "No model is configured. Compare the retrieved passages below."
        else:
            try:
                synthesis = _model_synthesis(config, question, passages_a, passages_b)
                mode = "llm"
            except RuntimeError as error:
                notice = f"Model synthesis was unavailable. Compare the retrieved passages below. {error}"

    markdown = _markdown_export(
        question,
        document_a,
        document_b,
        sources_a,
        sources_b,
        synthesis,
        mode,
        notice,
    )
    return {
        "question": question,
        "documents": {
            "a": {"id": document_a["id"], "title": document_a["title"]},
            "b": {"id": document_b["id"], "title": document_b["title"]},
        },
        "sides": {"a": side_a, "b": side_b},
        "mode": mode,
        "synthesis": synthesis,
        "notice": notice,
        "markdown": markdown,
    }
