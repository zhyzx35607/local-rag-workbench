"""Editable, source-linked glossaries for Local RAG Workbench."""

from .core import (
    add_entry,
    create_glossary,
    export_csv,
    export_markdown,
    extract_candidates,
    get_glossary,
    list_glossaries,
    merge_entries,
    search_entries,
    update_entry,
)

__all__ = [
    "add_entry",
    "create_glossary",
    "export_csv",
    "export_markdown",
    "extract_candidates",
    "get_glossary",
    "list_glossaries",
    "merge_entries",
    "search_entries",
    "update_entry",
]
