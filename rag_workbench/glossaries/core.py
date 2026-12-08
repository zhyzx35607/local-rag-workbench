"""Persistent glossary extraction, editing, source links, and exports."""

from __future__ import annotations

import csv
import hashlib
import io
import json
import re
import sqlite3
import uuid
from collections.abc import Iterable, Mapping
from typing import Any
from urllib.parse import quote

from local_rag.storage import Collection, Passage, passage_json


_BOLD_OR_CODE = re.compile(r"\*\*([^*\n]{2,100})\*\*|`([^`\n]{2,100})`", re.UNICODE)
_ACRONYM = re.compile(r"\b[A-Z][A-Z0-9]{1,9}(?:[-/][A-Z0-9]{1,9})*\b")
_TITLE_TERM = re.compile(r"\b[A-Z][a-zA-Z0-9]+(?:[-/][A-Za-z0-9]+)*(?:\s+[A-Z][a-zA-Z0-9]+(?:[-/][A-Za-z0-9]+)*){0,3}\b")
_EN_DEFINITION = re.compile(
    r"^(?P<term>[^:：,，;；.!?。！？]{1,64}?)\s+(?:is defined as|means|refers to|denotes|stands for)\s+(?P<definition>.+)$",
    re.IGNORECASE,
)
_ZH_DEFINITION = re.compile(
    r"^(?P<term>(?:[\u3400-\u9fff]{2,30}?|[A-Za-z][A-Za-z0-9]*(?:[-/][A-Za-z0-9]+)*(?:\s+[A-Za-z][A-Za-z0-9]*(?:[-/][A-Za-z0-9]+)*){0,5}))"
    r"(?P<aliases>\s*[（(][^（）()]{2,80}[）)])?\s*"
    r"(?P<cue>是指|是把|是将|是一种|是一个|是|定义为|指的是|指|即)\s*(?P<definition>.+)$"
)
_ABBREVIATION_EXPANSION = (
    r"[A-Za-z][A-Za-z0-9-]*(?:\s+[A-Za-z][A-Za-z0-9-]*){0,5}"
    r"|[\u3400-\u9fff]{2,24}"
)
_ABBREVIATION_TERM = r"[A-Z][A-Z0-9-]{1,9}"
_ABBREVIATION = re.compile(
    rf"(?P<expansion>{_ABBREVIATION_EXPANSION})\s*[（(]\s*"
    rf"(?P<term>{_ABBREVIATION_TERM})\s*[）)]"
)
_REVERSED_ABBREVIATION = re.compile(
    rf"(?P<term>{_ABBREVIATION_TERM})\s*[（(]\s*"
    rf"(?P<expansion>{_ABBREVIATION_EXPANSION})(?:\s*[，,]\s*"
    rf"[\u3400-\u9fff][\u3400-\u9fffA-Za-z0-9_-]*)?\s*[）)]"
)
_COMMA_ABBREVIATION = re.compile(
    rf"(?P<expansion>{_ABBREVIATION_EXPANSION})\s*[，,]\s*"
    rf"(?P<term>{_ABBREVIATION_TERM})(?=\s*[）)])"
)
_PARENTHETICAL_ALIAS = re.compile(
    r"(?P<term>(?:[\u3400-\u9fff]{2,30}|"
    r"[A-Za-z][A-Za-z0-9]*(?:[-/][A-Za-z0-9]+)*(?:\s+[A-Za-z][A-Za-z0-9]*(?:[-/][A-Za-z0-9]+)*){0,5}))"
    r"\s*[（(](?P<aliases>[^（）()]{2,80})[）)]"
)
_SENTENCE_SPLIT = re.compile(r"(?<=[。！？])\s*|(?<=[.!?])\s+|\n+")


def _connect(database_path: str) -> sqlite3.Connection:
    connection = sqlite3.connect(
        database_path, timeout=30, uri=database_path.startswith("file:")
    )
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    connection.execute("PRAGMA busy_timeout = 30000")
    connection.executescript(
        """
        CREATE TABLE IF NOT EXISTS glossaries (
            id TEXT PRIMARY KEY,
            collection_id INTEGER NOT NULL REFERENCES collections(id) ON DELETE CASCADE,
            title TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS glossary_entries (
            id TEXT PRIMARY KEY,
            glossary_id TEXT NOT NULL REFERENCES glossaries(id) ON DELETE CASCADE,
            position INTEGER NOT NULL,
            term TEXT NOT NULL,
            aliases_json TEXT NOT NULL DEFAULT '[]',
            explanation TEXT NOT NULL DEFAULT '',
            explanation_origin TEXT NOT NULL DEFAULT '',
            source_definition TEXT NOT NULL DEFAULT '',
            source_definition_status TEXT NOT NULL DEFAULT 'not_in_source'
                CHECK(source_definition_status IN ('source_defined', 'not_in_source')),
            source_definitions_json TEXT NOT NULL DEFAULT '[]',
            excerpt TEXT NOT NULL DEFAULT '',
            sources_json TEXT NOT NULL DEFAULT '[]'
        );
        CREATE INDEX IF NOT EXISTS glossaries_collection ON glossaries(collection_id, updated_at);
        CREATE INDEX IF NOT EXISTS glossary_entries_order ON glossary_entries(glossary_id, position);
        """
    )
    return connection


def _collection_id(connection: sqlite3.Connection, name: str) -> int:
    row = connection.execute("SELECT id FROM collections WHERE name=?", (name,)).fetchone()
    if row is None:
        raise ValueError(f"资料集“{name}”不存在")
    return int(row["id"])


def _glossary_id(connection: sqlite3.Connection, glossary_id: str, collection: str) -> str:
    row = connection.execute(
        """SELECT g.id FROM glossaries g JOIN collections c ON c.id=g.collection_id
           WHERE g.id=? AND c.name=?""",
        (glossary_id, collection),
    ).fetchone()
    if row is None:
        raise ValueError("术语表不存在")
    return str(row["id"])


def _source_url(source: Mapping[str, Any], collection: str) -> str:
    passage_id = source.get("id")
    if passage_id is None:
        return str(source.get("url", ""))
    try:
        passage_id = int(passage_id)
    except (TypeError, ValueError):
        return str(source.get("url", ""))
    kind = str(source.get("file_type", "")).lower().lstrip(".")
    route = "audio" if kind in {"wav", "mp3", "m4a", "flac", "ogg"} else "source"
    url = f"/{route}/{passage_id}"
    if collection != "default":
        url += f"?collection={quote(collection, safe='')}"
    return url


def _clean_term(value: str) -> str:
    return re.sub(r"\s+", " ", value.strip().strip("`*_ \t\r\n.,;:!?。！？、，；：()（）[]{}"))


def _term_key(value: str) -> str:
    return re.sub(r"\s+", " ", _clean_term(value)).casefold()


def _candidate_id(term: str) -> str:
    digest = hashlib.sha1(_term_key(term).encode("utf-8")).hexdigest()[:12]
    return f"term-{digest}"


def _sentences(content: str) -> list[str]:
    # Keep punctuation and text intact; snippets are presented as original evidence.
    return [part.strip() for part in _SENTENCE_SPLIT.split(content) if part.strip()]


def _explicit_definition(sentence: str) -> tuple[str, str] | None:
    text = sentence.strip()
    for pattern in (_EN_DEFINITION, _ZH_DEFINITION):
        match = pattern.match(text)
        if not match:
            continue
        # Plain “X 是 …” is common prose as well as a definition. Accept it
        # only when the sentence explicitly pairs the term with an alias.
        if pattern is _ZH_DEFINITION and match.group("cue") == "是" and not match.group("aliases"):
            continue
        term = _clean_term(match.group("term"))
        if pattern is _EN_DEFINITION:
            term = re.sub(r"^(?:a|an|the)\s+", "", term, flags=re.IGNORECASE)
        definition = match.group("definition").strip()
        # Only accept short, term-like subjects. This avoids labeling a whole
        # explanatory clause as a source definition.
        generic_subjects = {
            "本文", "文中", "本资料", "本文件", "本文档", "文章", "文档", "资料", "系统",
            "this article", "this document", "this text", "the article", "the document", "the system",
        }
        if (
            term and _term_key(term) not in generic_subjects
            and len(term.split()) <= 5 and len(term) <= 48 and definition
        ):
            return term, definition
    return None


def _terms_in_sentence(sentence: str) -> list[str]:
    terms: list[str] = []
    definition = _explicit_definition(sentence)
    if definition:
        terms.append(definition[0])
    for match in _BOLD_OR_CODE.finditer(sentence):
        terms.append(match.group(1) or match.group(2) or "")
    for abbreviation, expansion in _abbreviation_pairs(sentence):
        terms.extend((abbreviation, expansion))
    terms.extend(match.group(0) for match in _ACRONYM.finditer(sentence))
    terms.extend(match.group(0) for match in _TITLE_TERM.finditer(sentence))

    result: list[str] = []
    seen: set[str] = set()
    for raw in terms:
        term = _clean_term(raw)
        key = _term_key(term)
        if not key or key in seen or len(term) < 2 or len(term) > 80:
            continue
        # Ignore sentence-initial ordinary words caught by the title-case rule.
        if not definition and term.isascii() and " " not in term and term not in raw.upper() and not any(c.isupper() for c in term[1:]):
            continue
        seen.add(key)
        result.append(term)
    return result


def _abbreviation_pairs(sentence: str) -> list[tuple[str, str]]:
    """Return acronym and expansion pairs in either common word order."""
    pairs: list[tuple[str, str]] = []
    seen: set[tuple[str, str]] = set()
    for pattern in (_ABBREVIATION, _REVERSED_ABBREVIATION, _COMMA_ABBREVIATION):
        for match in pattern.finditer(sentence):
            pair = (_clean_term(match.group("term")), _clean_term(match.group("expansion")))
            key = (_term_key(pair[0]), _term_key(pair[1]))
            if all(pair) and key not in seen:
                seen.add(key)
                pairs.append(pair)
    for match in _PARENTHETICAL_ALIAS.finditer(sentence):
        names = [_clean_term(match.group("term"))]
        names.extend(
            _clean_term(value)
            for value in re.split(r"[,，、;；]", match.group("aliases"))
        )
        names = [name for name in names if name]
        for index, name in enumerate(names):
            for alias in names[index + 1:]:
                pair = (name, alias)
                key = (_term_key(pair[0]), _term_key(pair[1]))
                if all(pair) and key not in seen:
                    seen.add(key)
                    pairs.append(pair)
    return pairs


def _source_for_passage(passage: Passage, excerpt: str, collection: str) -> dict[str, Any]:
    source = passage_json(passage, excerpt_limit=max(480, len(excerpt)))
    source["excerpt"] = excerpt
    source["url"] = _source_url(source, collection)
    return source


def extract_candidates(collection: Collection, document_ids: list[int]) -> list[dict[str, Any]]:
    """Find conservative technical-term candidates and attach their original sentences.

    The extractor only uses visible formatting, abbreviations, title-cased terms,
    and definition-shaped sentences. It does not invent explanations.
    """
    if not document_ids:
        raise ValueError("请先选择至少一份资料")

    records: dict[str, dict[str, Any]] = {}
    for raw_document_id in dict.fromkeys(document_ids):
        try:
            document_id = int(raw_document_id)
        except (TypeError, ValueError) as error:
            raise ValueError("资料编号无效") from error
        document = collection.document(document_id)
        if document is None:
            raise ValueError(f"找不到资料编号 {document_id}")
        for passage in collection.document_passages(document_id):
            for sentence in _sentences(passage.content):
                definition = _explicit_definition(sentence)
                source = _source_for_passage(passage, sentence, collection.collection_name)
                definition_term_key = _term_key(definition[0]) if definition else ""
                for term in _terms_in_sentence(sentence):
                    key = _term_key(term)
                    record = records.get(key)
                    cue_definition = definition and key == definition_term_key
                    status = "source_defined" if cue_definition else "not_in_source"
                    definition_text = definition[1] if cue_definition and definition else ""
                    if record is None:
                        record = {
                            "candidate_id": _candidate_id(term),
                            "term": term,
                            "aliases": [],
                            "explanation": "",
                            "explanation_origin": "",
                            "source_definition": definition_text,
                            "source_definition_status": status,
                            "source_definitions": ([{"text": definition_text, "source_id": passage.id}] if definition_text else []),
                            "excerpt": sentence,
                            "sources": [],
                        }
                        records[key] = record
                    elif status == "source_defined":
                        if record["source_definition_status"] != "source_defined":
                            record["source_definition"] = definition_text
                            record["source_definition_status"] = "source_defined"
                            record["excerpt"] = sentence
                        if not any(item.get("text") == definition_text and item.get("source_id") == passage.id
                                   for item in record["source_definitions"]):
                            record["source_definitions"].append({"text": definition_text, "source_id": passage.id})
                    if not any(item.get("id") == passage.id and item.get("excerpt") == sentence for item in record["sources"]):
                        record["sources"].append(source)

                # An acronym and its spelled-out form are an explicit alias pair.
                for abbreviation, expansion in _abbreviation_pairs(sentence):
                    acronym_record = records.get(_term_key(abbreviation))
                    expanded_record = records.get(_term_key(expansion))
                    if acronym_record and expanded_record and _term_key(expansion) not in {
                        _term_key(alias) for alias in acronym_record["aliases"]
                    }:
                        acronym_record["aliases"].append(expansion)
                    if expanded_record and _term_key(abbreviation) not in {
                        _term_key(alias) for alias in expanded_record["aliases"]
                    }:
                        expanded_record["aliases"].append(abbreviation)

    return sorted(records.values(), key=lambda item: (item["term"].casefold(), item["term"]))


def _entry_json(row: sqlite3.Row, collection: str) -> dict[str, Any]:
    sources = json.loads(row["sources_json"])
    for source in sources:
        source["url"] = _source_url(source, collection)
    return {
        "id": row["id"],
        "term": row["term"],
        "aliases": json.loads(row["aliases_json"]),
        "explanation": row["explanation"],
        "explanation_origin": row["explanation_origin"],
        "source_definition": row["source_definition"],
        "source_definition_status": row["source_definition_status"],
        "source_definitions": json.loads(row["source_definitions_json"]),
        "excerpt": row["excerpt"],
        "sources": sources,
    }


def _read_glossary(connection: sqlite3.Connection, glossary_id: str, collection: str) -> dict[str, Any] | None:
    row = connection.execute(
        """SELECT g.id, g.title, g.created_at, g.updated_at, c.name AS collection
           FROM glossaries g JOIN collections c ON c.id=g.collection_id
           WHERE g.id=? AND c.name=?""",
        (glossary_id, collection),
    ).fetchone()
    if row is None:
        return None
    entries = connection.execute(
        "SELECT * FROM glossary_entries WHERE glossary_id=? ORDER BY position, id", (glossary_id,)
    ).fetchall()
    return {**dict(row), "entries": [_entry_json(entry, collection) for entry in entries]}


def list_glossaries(collection: Collection) -> list[dict[str, Any]]:
    with _connect(collection.database_path) as connection:
        collection_id = _collection_id(connection, collection.collection_name)
        rows = connection.execute(
            """SELECT g.id, g.title, g.created_at, g.updated_at, COUNT(e.id) AS entries
               FROM glossaries g LEFT JOIN glossary_entries e ON e.glossary_id=g.id
               WHERE g.collection_id=? GROUP BY g.id ORDER BY g.updated_at DESC, g.id""",
            (collection_id,),
        ).fetchall()
    return [dict(row) for row in rows]


def get_glossary(collection: Collection, glossary_id: str) -> dict[str, Any] | None:
    with _connect(collection.database_path) as connection:
        return _read_glossary(connection, glossary_id, collection.collection_name)


def _normalize_entry(entry: Mapping[str, Any], collection: str) -> dict[str, Any]:
    term = _clean_term(str(entry.get("term") or ""))
    if not term:
        raise ValueError("术语不能为空")
    aliases_value = entry.get("aliases", [])
    if isinstance(aliases_value, str):
        aliases_value = re.split(r"[,，;；\n]", aliases_value)
    aliases = []
    if isinstance(aliases_value, Iterable):
        for alias in aliases_value:
            value = _clean_term(str(alias))
            if value and _term_key(value) != _term_key(term) and _term_key(value) not in {_term_key(a) for a in aliases}:
                aliases.append(value)
    sources_value = entry.get("sources", [])
    sources = []
    if isinstance(sources_value, list):
        for source in sources_value:
            if not isinstance(source, Mapping):
                continue
            source_data = dict(source)
            source_data["url"] = _source_url(source_data, collection)
            sources.append(source_data)
    explicit = str(entry.get("source_definition_status") or "") == "source_defined"
    source_definition = str(entry.get("source_definition") or "").strip() if explicit else ""
    source_definitions = entry.get("source_definitions", [])
    if not isinstance(source_definitions, list):
        source_definitions = []
    return {
        "term": term,
        "aliases": aliases,
        "explanation": str(entry.get("explanation") or "").strip(),
        "explanation_origin": str(entry.get("explanation_origin") or "").strip(),
        "source_definition": source_definition,
        "source_definition_status": "source_defined" if explicit and source_definition else "not_in_source",
        "source_definitions": source_definitions,
        "excerpt": str(entry.get("excerpt") or "").strip(),
        "sources": sources,
    }


def _verified_candidate(collection: Collection, entry: Mapping[str, Any]) -> dict[str, Any]:
    """Keep only evidence that still matches the selected source passages."""
    normalized = _normalize_entry(entry, collection.collection_name)
    verified_sources: list[dict[str, Any]] = []
    definitions: list[dict[str, Any]] = []
    term_key = _term_key(normalized["term"])

    for source in normalized["sources"]:
        try:
            passage = collection.passage(int(source.get("id")))
        except (TypeError, ValueError):
            continue
        if passage is None:
            continue
        excerpt = str(source.get("excerpt") or "").strip()
        if excerpt not in _sentences(passage.content):
            continue
        if term_key not in {_term_key(term) for term in _terms_in_sentence(excerpt)}:
            continue

        verified_sources.append(_source_for_passage(passage, excerpt, collection.collection_name))
        definition = _explicit_definition(excerpt)
        if definition and _term_key(definition[0]) == term_key:
            item = {"text": definition[1], "source_id": passage.id}
            if item not in definitions:
                definitions.append(item)

    normalized["sources"] = verified_sources
    normalized["excerpt"] = verified_sources[0]["excerpt"] if verified_sources else ""
    normalized["source_definitions"] = definitions
    normalized["source_definition"] = definitions[0]["text"] if definitions else ""
    normalized["source_definition_status"] = "source_defined" if definitions else "not_in_source"
    return normalized


def create_glossary(
    collection: Collection, title: str, entries: list[Mapping[str, Any]] | None = None
) -> dict[str, Any]:
    """Create a saved glossary from the candidates retained by the user."""
    title = title.strip()
    if not title:
        raise ValueError("术语表名称不能为空")
    glossary_id = uuid.uuid4().hex
    with _connect(collection.database_path) as connection:
        collection_id = _collection_id(connection, collection.collection_name)
        connection.execute(
            "INSERT INTO glossaries(id, collection_id, title) VALUES (?, ?, ?)",
            (glossary_id, collection_id, title),
        )
        for position, entry in enumerate(entries or []):
            verified = _verified_candidate(collection, entry)
            verified["explanation_origin"] = "user_added" if verified["explanation"] else ""
            _insert_entry(connection, glossary_id, position, verified)
        connection.commit()
        result = _read_glossary(connection, glossary_id, collection.collection_name)
    assert result is not None
    return result


def _insert_entry(connection: sqlite3.Connection, glossary_id: str, position: int, entry: Mapping[str, Any]) -> str:
    entry_id = uuid.uuid4().hex
    connection.execute(
        """INSERT INTO glossary_entries(
               id, glossary_id, position, term, aliases_json, explanation,
               explanation_origin, source_definition, source_definition_status,
               source_definitions_json, excerpt, sources_json
           ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            entry_id, glossary_id, position, entry["term"], json.dumps(entry["aliases"], ensure_ascii=False),
            entry["explanation"], entry["explanation_origin"], entry["source_definition"],
            entry["source_definition_status"], json.dumps(entry["source_definitions"], ensure_ascii=False),
            entry["excerpt"], json.dumps(entry["sources"], ensure_ascii=False),
        ),
    )
    return entry_id


def add_entry(collection: Collection, glossary_id: str, entry: Mapping[str, Any]) -> dict[str, Any]:
    """Add a manually authored entry; it has no source definition unless evidence was supplied."""
    normalized = _normalize_entry(entry, collection.collection_name)
    # The manual-entry endpoint must never let client-supplied fields claim a
    # definition came from the source. Only extracted candidate rows may carry
    # that provenance into a glossary.
    normalized["source_definition"] = ""
    normalized["source_definition_status"] = "not_in_source"
    normalized["source_definitions"] = []
    normalized["excerpt"] = ""
    normalized["sources"] = []
    normalized["explanation_origin"] = "user_added" if normalized["explanation"] else ""
    with _connect(collection.database_path) as connection:
        _glossary_id(connection, glossary_id, collection.collection_name)
        position = connection.execute(
            "SELECT COALESCE(MAX(position), -1)+1 FROM glossary_entries WHERE glossary_id=?", (glossary_id,)
        ).fetchone()[0]
        _insert_entry(connection, glossary_id, int(position), normalized)
        connection.execute("UPDATE glossaries SET updated_at=CURRENT_TIMESTAMP WHERE id=?", (glossary_id,))
        connection.commit()
        return _read_glossary(connection, glossary_id, collection.collection_name)["entries"][-1]


def update_entry(
    collection: Collection, glossary_id: str, entry_id: str, fields: Mapping[str, Any]
) -> dict[str, Any]:
    """Update the editable term, aliases, and user explanation while retaining source evidence."""
    allowed = {"term", "aliases", "explanation"}
    unknown = set(fields) - allowed
    if unknown:
        raise ValueError("仅可修改术语、别名和解释")
    with _connect(collection.database_path) as connection:
        _glossary_id(connection, glossary_id, collection.collection_name)
        row = connection.execute(
            "SELECT * FROM glossary_entries WHERE id=? AND glossary_id=?", (entry_id, glossary_id)
        ).fetchone()
        if row is None:
            raise ValueError("术语条目不存在")
        current = _entry_json(row, collection.collection_name)
        merged = {**current, **fields}
        normalized = _normalize_entry(merged, collection.collection_name)
        if "explanation" in fields:
            if normalized["explanation"]:
                normalized["explanation_origin"] = (
                    "user_edited" if row["explanation"] else "user_added"
                )
            else:
                normalized["explanation_origin"] = ""
        connection.execute(
            """UPDATE glossary_entries SET term=?, aliases_json=?, explanation=?, explanation_origin=?
               WHERE id=? AND glossary_id=?""",
            (
                normalized["term"], json.dumps(normalized["aliases"], ensure_ascii=False),
                normalized["explanation"], normalized["explanation_origin"], entry_id, glossary_id,
            ),
        )
        connection.execute("UPDATE glossaries SET updated_at=CURRENT_TIMESTAMP WHERE id=?", (glossary_id,))
        connection.commit()
        result = _read_glossary(connection, glossary_id, collection.collection_name)
    return next(item for item in result["entries"] if item["id"] == entry_id)


def merge_entries(
    collection: Collection, glossary_id: str, target_id: str, source_ids: list[str]
) -> dict[str, Any]:
    """Merge duplicate entries into target, preserving aliases, evidence, and explanations."""
    source_ids = list(dict.fromkeys(item for item in source_ids if item != target_id))
    if not source_ids:
        raise ValueError("请选择要合并的重复词条")
    with _connect(collection.database_path) as connection:
        _glossary_id(connection, glossary_id, collection.collection_name)
        ids = [target_id, *source_ids]
        placeholders = ",".join("?" for _ in ids)
        rows = connection.execute(
            f"SELECT * FROM glossary_entries WHERE glossary_id=? AND id IN ({placeholders}) ORDER BY position, id",
            (glossary_id, *ids),
        ).fetchall()
        by_id = {row["id"]: row for row in rows}
        if set(ids) != set(by_id):
            raise ValueError("所选术语条目不存在")
        target = by_id[target_id]
        aliases = json.loads(target["aliases_json"])
        sources = json.loads(target["sources_json"])
        source_definitions = json.loads(target["source_definitions_json"])
        source_definition = target["source_definition"]
        status = target["source_definition_status"]
        excerpt = target["excerpt"]
        explanation = target["explanation"]
        explanation_origin = target["explanation_origin"]
        for source_id in source_ids:
            row = by_id[source_id]
            for alias in [row["term"], *json.loads(row["aliases_json"])]:
                if _term_key(alias) != _term_key(target["term"]) and _term_key(alias) not in {_term_key(item) for item in aliases}:
                    aliases.append(alias)
            for item in json.loads(row["sources_json"]):
                if not any(item.get("id") == old.get("id") and item.get("excerpt") == old.get("excerpt") for old in sources):
                    sources.append(item)
            for item in json.loads(row["source_definitions_json"]):
                if item not in source_definitions:
                    source_definitions.append(item)
            if row["source_definition"] and row["source_definition"] not in {item.get("text") for item in source_definitions}:
                source_definitions.append({"text": row["source_definition"], "source_id": None})
            if not source_definition and row["source_definition"]:
                source_definition = row["source_definition"]
                status = "source_defined"
                excerpt = row["excerpt"]
            if not explanation and row["explanation"]:
                explanation = row["explanation"]
                explanation_origin = row["explanation_origin"]
        connection.execute(
            """UPDATE glossary_entries SET aliases_json=?, sources_json=?, source_definition=?,
               source_definition_status=?, source_definitions_json=?, excerpt=?, explanation=?, explanation_origin=?
               WHERE id=?""",
            (
                json.dumps(aliases, ensure_ascii=False), json.dumps(sources, ensure_ascii=False),
                source_definition, status, json.dumps(source_definitions, ensure_ascii=False), excerpt,
                explanation, explanation_origin, target_id,
            ),
        )
        connection.executemany("DELETE FROM glossary_entries WHERE id=?", [(item,) for item in source_ids])
        connection.execute("UPDATE glossaries SET updated_at=CURRENT_TIMESTAMP WHERE id=?", (glossary_id,))
        connection.commit()
        result = _read_glossary(connection, glossary_id, collection.collection_name)
    return next(item for item in result["entries"] if item["id"] == target_id)


def search_entries(glossary: Mapping[str, Any], query: str) -> list[dict[str, Any]]:
    """Filter a loaded glossary by term, alias, explanation, or source excerpt."""
    entries = glossary.get("entries", [])
    if not isinstance(entries, list):
        return []
    needle = query.strip().casefold()
    if not needle:
        return list(entries)
    return [
        entry for entry in entries
        if needle in " ".join([
            str(entry.get("term", "")),
            " ".join(str(alias) for alias in entry.get("aliases", [])),
            str(entry.get("explanation", "")),
            str(entry.get("source_definition", "")),
            str(entry.get("excerpt", "")),
        ]).casefold()
    ]


def export_markdown(glossary: Mapping[str, Any]) -> str:
    """Render glossary content with explicit provenance labels and clickable sources."""
    title = str(glossary.get("title") or "术语表").strip()
    lines = [f"# {title}", ""]
    for entry in glossary.get("entries", []):
        if not isinstance(entry, Mapping):
            continue
        term = str(entry.get("term") or "").strip()
        if not term:
            continue
        lines.extend((f"## {term}", ""))
        aliases = [str(item).strip() for item in entry.get("aliases", []) if str(item).strip()]
        if aliases:
            lines.extend((f"**别名：** {', '.join(aliases)}", ""))
        explanation = str(entry.get("explanation") or "").strip()
        if explanation:
            origin = {
                "user_added": "用户补充",
                "user_edited": "用户补充",
                "model_generated": "模型补充",
            }.get(entry.get("explanation_origin"), "补充解释")
            lines.extend((f"**{origin}：** {explanation}", ""))
        definition = str(entry.get("source_definition") or "").strip()
        if entry.get("source_definition_status") == "source_defined" and definition:
            lines.extend((f"**原文定义：** {definition}", ""))
        else:
            lines.extend(("**原文定义：** 原文未定义", ""))
        excerpt = str(entry.get("excerpt") or "").strip()
        if excerpt:
            lines.extend(("**原文摘句：**", "", f"> {excerpt}", ""))
        sources = entry.get("sources", [])
        if isinstance(sources, list) and sources:
            labels = []
            for source in sources:
                if not isinstance(source, Mapping):
                    continue
                title_value = str(source.get("title") or source.get("document") or "原文")
                location = str(source.get("location") or "")
                url = str(source.get("url") or "")
                label = f"{title_value}（{location}）" if location else title_value
                labels.append(f"[{label}](<{url}>)" if url else label)
            if labels:
                lines.extend((f"**来源：** {'；'.join(labels)}", ""))
    return "\n".join(lines).rstrip() + "\n"


def export_csv(glossary: Mapping[str, Any]) -> str:
    """Render one row per term with separate columns for source evidence and edits."""
    output = io.StringIO(newline="")
    fields = ["术语", "别名", "解释", "解释来源", "原文明确定义", "原文定义状态", "原文摘句", "来源", "来源位置", "来源链接"]
    writer = csv.DictWriter(output, fieldnames=fields)
    writer.writeheader()
    for entry in glossary.get("entries", []):
        if not isinstance(entry, Mapping):
            continue
        sources = [source for source in entry.get("sources", []) if isinstance(source, Mapping)]
        writer.writerow({
            "术语": entry.get("term", ""),
            "别名": "; ".join(str(item) for item in entry.get("aliases", [])),
            "解释": entry.get("explanation", ""),
            "解释来源": {
                "user_added": "用户补充",
                "user_edited": "用户修改",
                "model_generated": "模型补充",
            }.get(entry.get("explanation_origin"), ""),
            "原文明确定义": entry.get("source_definition", "") if entry.get("source_definition_status") == "source_defined" else "",
            "原文定义状态": "原文有明确定义" if entry.get("source_definition_status") == "source_defined" else "原文未定义",
            "原文摘句": entry.get("excerpt", ""),
            "来源": "；".join(str(source.get("title") or source.get("document") or "") for source in sources),
            "来源位置": "；".join(str(source.get("location") or "") for source in sources),
            "来源链接": "；".join(str(source.get("url") or "") for source in sources),
        })
    return output.getvalue()

