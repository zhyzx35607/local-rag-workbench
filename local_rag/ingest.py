"""Readers and chunking for PDF, Markdown, and plain-text documents."""

from __future__ import annotations

import hashlib
import importlib
import re
import shutil
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path

from pypdf import PdfReader
from pypdf.errors import PdfReadError

from .storage import Collection

SUPPORTED_SUFFIXES = {".pdf", ".md", ".markdown", ".txt"}
MAX_PASSAGE_CHARS = 1200
OVERLAP_CHARS = 160
_CJK = r"\u3400-\u9fff"


def _normalize_ocr_text(text: str) -> str:
    """Remove OCR-inserted spaces inside Chinese and mixed-script identifiers."""
    return re.sub(
        rf"(?<=[{_CJK}])\s+(?=[{_CJK}0-9A-Za-z])|(?<=[0-9A-Za-z])\s+(?=[{_CJK}])",
        "",
        text,
    )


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
                chunks.append((paragraph[start:end].strip(), offset + start))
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
        content = "\n".join(section_lines).strip()
        if content:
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
        sections.append(("Document", text.strip(), 1))

    passages: list[tuple[str, str]] = []
    for heading, section, line_start in sections:
        for chunk, offset in _split_text(section):
            line = line_start + section[:offset].count("\n")
            passages.append((chunk, f"Heading: {heading} · line {line}"))
    return passages


PassageInput = tuple[str, str] | tuple[str, str, int, dict[str, float] | None]


def _ocr_modules():
    """Load optional OCR libraries only when a caller explicitly enables OCR."""
    try:
        pytesseract = importlib.import_module("pytesseract")
        pdfium = importlib.import_module("pypdfium2")
    except ImportError as error:
        raise ValueError(
            "缺少 OCR 可选 Python 依赖。请在项目目录运行 `uv sync --extra ocr`，或运行 "
            "`python -m pip install '.[ocr]'`，然后安装 Tesseract OCR。"
        ) from error

    executable = pytesseract.pytesseract.tesseract_cmd
    if not shutil.which(executable):
        raise ValueError(
            "找不到 Tesseract OCR 程序。Debian 或 Ubuntu 可运行 `sudo apt install "
            "tesseract-ocr tesseract-ocr-chi-sim`；macOS 可运行 `brew install "
            "tesseract tesseract-lang`；Windows 请安装 Tesseract OCR 并将程序目录加入 PATH。"
        )
    return pytesseract, pdfium


def _ocr_languages(pytesseract) -> str:
    """Require both local language packs so mixed Chinese and English pages work."""
    try:
        available = set(pytesseract.get_languages(config=""))
    except pytesseract.TesseractError as error:
        raise ValueError(f"无法读取 Tesseract 语言包：{error}") from error
    missing = {"chi_sim", "eng"} - available
    if missing:
        names = {"chi_sim": "简体中文", "eng": "英文"}
        missing_names = "、".join(names[item] for item in ("chi_sim", "eng") if item in missing)
        raise ValueError(
            f"缺少 Tesseract {missing_names}语言包。Debian 或 Ubuntu 可运行 "
            "`sudo apt install tesseract-ocr-chi-sim tesseract-ocr-eng`；macOS 可运行 "
            "`brew install tesseract-lang`；Windows 请安装对应的 chi_sim 和 eng "
            "traineddata，并将其目录设置为 TESSDATA_PREFIX。"
        )
    return "chi_sim+eng"


def ocr_status() -> dict[str, object]:
    """Return whether the local OCR runtime is ready and how to install it."""
    try:
        pytesseract, _ = _ocr_modules()
        language = _ocr_languages(pytesseract)
    except ValueError as error:
        return {"available": False, "message": str(error)}
    return {"available": True, "message": f"本地 Tesseract OCR 已就绪（{language}）。"}


def _ocr_pdf_page(document, page_index: int, pytesseract, language: str) -> list[tuple[str, dict[str, float]]]:
    page = document[page_index]
    image = page.render(scale=2).to_pil()
    data = pytesseract.image_to_data(image, lang=language, output_type=pytesseract.Output.DICT)
    groups: dict[tuple[int, int], list[tuple[str, int, int, int, int]]] = {}
    for index, word in enumerate(data["text"]):
        word = word.strip()
        if not word:
            continue
        try:
            confidence = float(data["conf"][index])
        except (TypeError, ValueError):
            confidence = -1
        if confidence < 0:
            continue
        key = (int(data["block_num"][index]), int(data["par_num"][index]))
        groups.setdefault(key, []).append(
            (
                word,
                int(data["left"][index]),
                int(data["top"][index]),
                int(data["width"][index]),
                int(data["height"][index]),
            )
        )

    passages: list[tuple[str, dict[str, float]]] = []
    image_width, image_height = image.size
    for words in groups.values():
        text = _normalize_ocr_text(" ".join(word[0] for word in words).strip())
        if not text:
            continue
        left = min(word[1] for word in words)
        top = min(word[2] for word in words)
        right = max(word[1] + word[3] for word in words)
        bottom = max(word[2] + word[4] for word in words)
        region = {
            "x": left / image_width,
            "y": top / image_height,
            "width": (right - left) / image_width,
            "height": (bottom - top) / image_height,
        }
        passages.append((text, region))
    return passages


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
    if ocr and any(path.suffix.lower() == ".pdf" for path in files):
        _ocr_modules()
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
            if existing and existing["checksum"] == checksum and not retry_incomplete_ocr:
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
