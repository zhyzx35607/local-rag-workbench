"""Readers and chunking for PDF, Markdown, and plain-text documents."""

from __future__ import annotations

import hashlib
import re
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path

from pypdf import PdfReader
from pypdf.errors import PdfReadError

from rag_workbench import scanned_pdf_import

from .storage import Collection

SUPPORTED_SUFFIXES = {".pdf", ".md", ".markdown", ".txt"}
MAX_PASSAGE_CHARS = 1200
OVERLAP_CHARS = 160
_normalize_ocr_text = scanned_pdf_import.normalize_ocr_text
_ocr_modules = scanned_pdf_import.load_ocr_modules
_ocr_languages = scanned_pdf_import.ocr_languages
_ocr_pdf_page = scanned_pdf_import.recognize_pdf_page
ocr_status = scanned_pdf_import.ocr_status


def _split_text(text: str) -> list[tuple[str, int]]:
    paragraphs = [(match.group().strip(), match.start()) for match in re.finditer(r"\S.*?(?=\n\s*\n|$)", text, re.DOTALL)]
    chunks: list[tuple[str, int]] = []
    current: list[str] = []
    current_start = 0
    current_length = 0

    def flush() -> None:
        nonlocal current, current_length
        if current:
            chunks.append(("\n\n".join(current).strip(), current_start))
            current = []
            current_length = 0

    for paragraph, offset in paragraphs:
        if len(paragraph) > MAX_PASSAGE_CHARS:
            flush()
            start = 0
            while start < len(paragraph):
                end = min(start + MAX_PASSAGE_CHARS, len(paragraph))
                if end < len(paragraph):
                    boundary = paragraph.rfind(" ", start, end)
                    if boundary > start + MAX_PASSAGE_CHARS // 2:
                        end = boundary
                raw_chunk = paragraph[start:end]
                chunks.append(
                    (
                        raw_chunk.strip(),
                        offset + start + len(raw_chunk) - len(raw_chunk.lstrip()),
                    )
                )
                if end == len(paragraph):
                    break
                start = max(start + 1, end - OVERLAP_CHARS)
            continue

        addition_length = len(paragraph) + (2 if current else 0)
        if current and current_length + addition_length > MAX_PASSAGE_CHARS:
            flush()
        if not current:
            current_start = offset
        current.append(paragraph)
        current_length += len(paragraph) + (2 if len(current) > 1 else 0)

    flush()
    return chunks


def _markdown_passages(text: str) -> list[tuple[str, str]]:
    sections: list[tuple[str, str, int]] = []
    heading_stack: list[tuple[int, str]] = []
    section_lines: list[str] = []
    section_start = 0
    saw_heading = False

    def finish() -> None:
        content = "\n".join(section_lines)
        if content.strip():
            heading = " › ".join(item[1] for item in heading_stack) or "Document"
            sections.append((heading, content, section_start))

    for line_number, line in enumerate(text.splitlines(), start=1):
        match = re.match(r"^(#{1,6})\s+(.+?)\s*#*\s*$", line)
        if match:
            finish()
            level = len(match.group(1))
            heading = match.group(2).strip()
            heading_stack = [item for item in heading_stack if item[0] < level]
            heading_stack.append((level, heading))
            section_lines = []
            section_start = line_number + 1
            saw_heading = True
        else:
            if not section_lines and not saw_heading:
                section_start = line_number
            section_lines.append(line)
    finish()

    if not sections and text.strip():
        sections.append(("Document", text, 1))

    passages: list[tuple[str, str]] = []
    for heading, section, line_start in sections:
        for chunk, offset in _split_text(section):
            line = line_start + section[:offset].count("\n")
            passages.append((chunk, f"Heading: {heading} · line {line}"))
    return passages


PassageInput = tuple[str, str] | tuple[str, str, int, dict[str, float] | None]


def _read_pdf(
    path: Path,
    *,
    ocr: bool = False,
    on_page_progress: Callable[[str, int, int, int, int], None] | None = None,
) -> tuple[list[PassageInput], dict[str, int | None]]:
    passages: list[PassageInput] = []
    pdf = PdfReader(str(path))
    page_texts = [page.extract_text() or "" for page in pdf.pages]
    scanned_pages = [i for i, text in enumerate(page_texts) if ocr and not text.strip()]
    if scanned_pages:
        pytesseract, pdfium = _ocr_modules()
        language = _ocr_languages(pytesseract)
        rendered_pdf = pdfium.PdfDocument(str(path))
    else:
        pytesseract = pdfium = rendered_pdf = language = None

    searchable_pages = 0
    ocr_pages = 0
    total_pages = len(pdf.pages)
    try:
        for page_index, text in enumerate(page_texts):
            page_number = page_index + 1
            page_searchable = bool(text.strip())
            if text.strip():
                passages.extend(
                    (chunk, f"Page {page_number}", page_number, None)
                    for chunk, _ in _split_text(text)
                )
            if page_index in scanned_pages:
                ocr_pages += 1
                for recognized, region in _ocr_pdf_page(rendered_pdf, page_index, pytesseract, language):
                    for chunk, _ in _split_text(recognized):
                        passages.append((chunk, f"第 {page_number} 页 · OCR", page_number, region))
                        page_searchable = True
            searchable_pages += int(page_searchable)
            if on_page_progress:
                on_page_progress(path.name, page_number, total_pages, searchable_pages, ocr_pages)
    finally:
        if rendered_pdf is not None:
            rendered_pdf.close()
    return passages, {
        "page_count": total_pages,
        "searchable_pages": searchable_pages,
        "ocr_pages": ocr_pages,
    }


def _read_document(
    path: Path,
    *,
    ocr: bool = False,
    on_page_progress: Callable[[str, int, int, int, int], None] | None = None,
) -> tuple[list[PassageInput], dict[str, int | None]]:
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        return _read_pdf(path, ocr=ocr, on_page_progress=on_page_progress)

    text = path.read_text(encoding="utf-8", errors="replace")
    if suffix in {".md", ".markdown"}:
        return _markdown_passages(text), {"page_count": None, "searchable_pages": 0, "ocr_pages": 0}
    return (
        [(chunk, f"Line {text[:offset].count(chr(10)) + 1}") for chunk, offset in _split_text(text)],
        {"page_count": None, "searchable_pages": 0, "ocr_pages": 0},
    )


def import_path(
    collection: Collection,
    root: str | Path,
    on_progress: Callable[[str, int, int], None] | None = None,
    *,
    ocr: bool = False,
    force_reindex: bool = False,
    on_page_progress: Callable[[str, int, int, int, int], None] | None = None,
) -> dict[str, object]:
    selected = Path(root).expanduser().resolve()
    if not selected.exists():
        raise ValueError(f"Path does not exist: {selected}")
    if selected.is_file():
        files = [selected] if selected.suffix.lower() in SUPPORTED_SUFFIXES else []
        base = selected.parent
    elif selected.is_dir():
        files = sorted(path for path in selected.rglob("*") if path.is_file() and path.suffix.lower() in SUPPORTED_SUFFIXES)
        base = selected
    else:
        files = []
        base = selected
    errors: list[dict[str, str]] = []
    imported = 0
    unchanged = 0
    passage_count = 0
    total = len(files)
    if on_progress:
        on_progress("", 0, total)

    for completed, path in enumerate(files, start=1):
        relative_path = path.relative_to(base).as_posix()
        try:
            stat = path.stat()
            checksum_hash = hashlib.sha256(path.read_bytes())
            if ocr and path.suffix.lower() == ".pdf":
                checksum_hash.update(b"\0local-rag-tesseract-ocr-v1")
            checksum = checksum_hash.hexdigest()
            modified_at = datetime.fromtimestamp(stat.st_mtime, timezone.utc).isoformat(timespec="seconds")
            canonical_path = str(path.resolve())
            existing = collection.document_record(canonical_path)
            retry_incomplete_ocr = (
                existing
                and ocr
                and path.suffix.lower() == ".pdf"
                and existing.get("page_count") is not None
                and existing["searchable_pages"] < existing["page_count"]
            )
            if existing and existing["checksum"] == checksum and not retry_incomplete_ocr and not force_reindex:
                collection.update_document_metadata(canonical_path, modified_at, stat.st_mtime_ns, stat.st_size)
                unchanged += 1
            else:
                passages, pdf_metadata = _read_document(path, ocr=ocr, on_page_progress=on_page_progress)
                if not passages and path.suffix.lower() != ".pdf":
                    raise ValueError("No extractable text found")
                collection.add_document(
                    canonical_path,
                    path.name,
                    path.suffix.lower().lstrip("."),
                    passages,
                    modified_at=modified_at,
                    mtime_ns=stat.st_mtime_ns,
                    size=stat.st_size,
                    checksum=checksum,
                    **pdf_metadata,
                )
                imported += 1
                passage_count += len(passages)
        except (OSError, ValueError, PdfReadError) as error:
            errors.append({"path": relative_path, "error": str(error)})
        if on_progress:
            on_progress(relative_path, completed, total)

    counts = collection.counts()
    return {
        "imported": imported,
        "unchanged": unchanged,
        "removed": 0,
        "documents": counts["documents"],
        "passages": passage_count,
        "errors": errors,
    }


def reindex_document(
    collection: Collection,
    path: str | Path,
    on_progress: Callable[[str, int, int], None] | None = None,
    *,
    ocr: bool | None = None,
    on_page_progress: Callable[[str, int, int, int, int], None] | None = None,
) -> dict[str, object]:
    """Rebuild the index for one supported source file, even when unchanged."""
    selected = Path(path).expanduser().resolve()
    if not selected.exists():
        raise ValueError(f"Path does not exist: {selected}")
    if not selected.is_file():
        raise ValueError(f"Path is not a file: {selected}")
    if selected.suffix.lower() not in SUPPORTED_SUFFIXES:
        raise ValueError(f"Unsupported document type: {selected.suffix or '(no extension)'}")
    if ocr is None:
        existing = collection.document_record(selected)
        ocr = bool(existing and existing.get("ocr_pages", 0))
    return import_path(
        collection,
        selected,
        on_progress,
        ocr=ocr,
        force_reindex=True,
        on_page_progress=on_page_progress,
    )
