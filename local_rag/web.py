"""HTTP API and browser entry point."""

from __future__ import annotations

import html
import hashlib
import importlib.util
import json
import os
import shutil
import sqlite3
import threading
import zipfile
from io import BytesIO
from pathlib import Path
from pathlib import PurePosixPath, PureWindowsPath
from urllib.parse import quote, urlsplit
from uuid import uuid4

from fastapi import FastAPI, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, Response
from pypdf.errors import PdfReadError
from starlette.concurrency import run_in_threadpool
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, StrictInt, field_validator
from starlette.background import BackgroundTask

from .answer import answer_question
from rag_workbench.question_source_filters import resolve_document_scope
from rag_workbench.selection_ask import answer_selection, verify_selection
from .document_compare import compare_documents
from rag_workbench.document_compare import compare_document_versions
from .ingest import SUPPORTED_SUFFIXES, _read_document, import_path, ocr_status, reindex_document
from .storage import Collection, Passage, passage_json
from rag_workbench.folder_import import import_folder, preview_folder, sync_folder
from rag_workbench.answer_export import render_answer_markdown
from rag_workbench.source_pack import render_source_pack_markdown
from rag_workbench.citations_export import render_citation_list_markdown
from rag_workbench.library_catalog import render_catalog_html
from rag_workbench.knowledge_base_compare import compare_knowledge_bases
from rag_workbench.source_annotations import (
    create_annotation,
    delete_annotation,
    list_annotations,
    update_annotation,
)
from rag_workbench.answer_bookmarks import (
    create_bookmark,
    delete_bookmark,
    get_bookmark,
    list_bookmarks,
    render_bookmark_markdown,
    update_bookmark,
)
from rag_workbench.answer_notebook import search_bookmarks
from rag_workbench.answer_notes import (
    create_note,
    delete_note,
    get_note,
    list_notes,
    render_note_markdown,
    update_note,
)
from rag_workbench.chat_pins import create_pin, delete_pin, list_pins

STATIC_DIR = Path(__file__).parent / "static"
_MAX_KNOWLEDGE_ARCHIVE_UPLOAD_BYTES = 2 * 1024 * 1024 * 1024


def _catalog_summary(document: dict[str, object]) -> str:
    summary = str(document.get("summary") or "").strip()
    if len(summary) > 800:
        return summary[:800].rstrip() + "…"
    return summary


class ImportRequest(BaseModel):
    path: str
    collection: str = "default"
    ocr: bool = False


class ReindexRequest(BaseModel):
    collection: str = "default"
    ocr: bool | None = None


class FolderPreviewRequest(BaseModel):
    path: str = Field(min_length=1)
    collection: str = "default"
    ocr: bool = False
    sync: bool = False


class FolderImportRequest(FolderPreviewRequest):
    files: list[str] | None = None


class ObsidianImportRequest(BaseModel):
    path: str
    collection: str = "default"


class AudioImportRequest(BaseModel):
    path: str
    collection: str = "default"
    model_name: str | None = None


class CollectionRequest(BaseModel):
    name: str


class RenameCollectionRequest(BaseModel):
    new_name: str


class MoveDocumentRequest(BaseModel):
    path: str
    collection: str = "default"
    destination_collection: str


class DocumentTagsRequest(BaseModel):
    tags: list[str] = Field(default_factory=list)


class BatchDocumentTagsRequest(DocumentTagsRequest):
    document_ids: list[StrictInt]


class SelectedArchiveExportRequest(BaseModel):
    document_ids: list[StrictInt] = Field(min_length=1)


class SelectionAskTurn(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    answer: str = Field(min_length=1, max_length=20000)

    @field_validator("question", "answer", mode="before")
    @classmethod
    def strip_text(cls, value: object) -> object:
        return value.strip() if isinstance(value, str) else value


class AskRequest(BaseModel):
    question: str
    collection: str = "default"
    document_ids: list[StrictInt] | None = None
    selected_text: str | None = Field(default=None, max_length=8000)
    selected_passage_id: int | None = None
    selected_start_offset: int | None = Field(default=None, ge=0)
    selected_end_offset: int | None = Field(default=None, ge=0)
    history: list[SelectionAskTurn] = Field(default_factory=list, max_length=8)
    file: str | None = None
    file_type: str | None = None
    modified_after: str | None = None
    modified_before: str | None = None
    document_tags: list[str] = Field(default_factory=list)


class KnowledgeBaseCompareRequest(BaseModel):
    question: str
    collections: list[str]
    file: str | None = None
    file_type: str | None = None
    modified_after: str | None = None
    modified_before: str | None = None


class AnswerExportRequest(BaseModel):
    question: str = ""
    collection: str = "default"
    answer: str
    mode: str = ""
    sources: list[dict[str, object]] = Field(default_factory=list)


class SourcePackRequest(AnswerExportRequest):
    source_numbers: list[StrictInt]


class AnswerBookmarkCreateRequest(BaseModel):
    question: str = Field(max_length=2000)
    answer: str = Field(max_length=100000)
    collection: str = "default"
    mode: str = ""
    sources: list[dict[str, object]] = Field(default_factory=list)
    topic: str = Field(default="", max_length=200)
    note: str = Field(default="", max_length=10000)


class AnswerBookmarkUpdateRequest(BaseModel):
    topic: str = Field(default="", max_length=200)
    note: str = Field(default="", max_length=10000)


class AnswerNoteCreateRequest(BaseModel):
    question: str = Field(max_length=2000)
    answer: str = Field(max_length=100000)
    collection: str = "default"
    mode: str = ""
    sources: list[dict[str, object]] = Field(default_factory=list)
    title: str = Field(default="", max_length=200)


class AnswerNoteUpdateRequest(BaseModel):
    title: str = Field(min_length=1, max_length=200)


class ChatPinCreateRequest(BaseModel):
    question: str = Field(max_length=2000)
    answer: str = Field(max_length=100000)
    collection: str = "default"
    mode: str = ""
    sources: list[dict[str, object]] = Field(default_factory=list)


class CompareRequest(BaseModel):
    document_a_id: int
    document_b_id: int
    question: str
    synthesize: bool = True
    collection: str = "default"


class DocumentVersionCompareRequest(BaseModel):
    document_a_id: int
    document_b_id: int
    collection: str = "default"


class SourceCompareRequest(BaseModel):
    document_ids: list[int]
    question: str
    dimensions: list[str] = Field(default_factory=list)
    synthesize: bool = True
    collection: str = "default"


class ComparisonMatrixRequest(BaseModel):
    document_ids: list[int]
    question: str
    dimensions: list[str] = Field(default_factory=list)
    limit: int = 5
    synthesize: bool = True
    collection: str = "default"


class ComparisonCellUpdateRequest(BaseModel):
    dimension_index: int
    document_id: int
    value: str
    collection: str = "default"


class FaqBuildRequest(BaseModel):
    collection: str = "default"
    questions: list[str]
    documents: list[int] | None = None


class FaqExportRequest(BaseModel):
    collection: str = "default"
    items: list[dict[str, object]]
    format: str


class TableAskRequest(BaseModel):
    table_id: str
    question: str
    sheet: str | None = None
    column_mapping: dict[str, str] = Field(default_factory=dict)


class TableCalculateRequest(BaseModel):
    table_id: str
    sheet: str | None = None
    operation: str
    metric: str | None = None
    group_by: str | None = None
    filters: list[dict[str, object]] = Field(default_factory=list)


class BatchAnswerRequest(BaseModel):
    collection: str = "default"
    filename: str = "questions.yaml"
    question_set: str
    offline: bool = False


class BatchQuestionRerunRequest(BaseModel):
    collection: str = "default"
    offline: bool = False


class StudyCardsRequest(BaseModel):
    collection: str = "default"
    topic: str
    documents: list[StrictInt] | None = None
    passages: list[StrictInt] = Field(default_factory=list)
    count: int = 8


class StudyCardUpdateRequest(BaseModel):
    question: str
    answer: str
    status: str = "kept"


class FaqBookRequest(BaseModel):
    collection: str = "default"
    title: str


class FaqBookItemRequest(BaseModel):
    collection: str = "default"
    question: str
    answer: str
    sources: list[dict[str, object]] = Field(default_factory=list)


class FaqBookItemUpdateRequest(BaseModel):
    collection: str = "default"
    question: str
    answer: str


class FaqBookOrderRequest(BaseModel):
    collection: str = "default"
    item_ids: list[str]


class GlossaryCandidatesRequest(BaseModel):
    collection: str = "default"
    documents: list[int]


class GlossaryCreateRequest(BaseModel):
    collection: str = "default"
    title: str = "我的术语表"
    entries: list[dict[str, object]] = Field(default_factory=list)


class GlossaryEntryRequest(BaseModel):
    collection: str = "default"
    term: str = ""
    aliases: list[str] = Field(default_factory=list)
    explanation: str = ""
    explanation_origin: str = "user_added"
    source_definition: str = ""
    source_definition_status: str = "not_in_source"
    excerpt: str = ""
    sources: list[dict[str, object]] = Field(default_factory=list)


class GlossaryEntryUpdateRequest(BaseModel):
    collection: str = "default"
    term: str | None = None
    aliases: list[str] | None = None
    explanation: str | None = None
    explanation_origin: str | None = None
    source_definition: str | None = None
    source_definition_status: str | None = None


class GlossaryMergeRequest(BaseModel):
    collection: str = "default"
    target_id: str
    source_ids: list[str]


class AnnotationRequest(BaseModel):
    collection: str = "default"
    passage_id: StrictInt
    quote: str = Field(min_length=1, max_length=4000)
    start_offset: StrictInt = Field(ge=0)
    end_offset: StrictInt = Field(ge=1)
    note: str = Field(min_length=1, max_length=10000)


class AnnotationUpdateRequest(BaseModel):
    collection: str = "default"
    note: str = Field(min_length=1, max_length=10000)


class OfflineBundleExportRequest(BaseModel):
    """离线阅读包导出参数。路径均指向运行服务的本机。"""

    output: str | None = None
    title: str | None = None
    archive: str | None = None


def database_path() -> str:
    configured = os.environ.get("LOCAL_RAG_DB")
    if configured:
        return str(Path(configured).expanduser())
    return str(Path.home() / ".local" / "share" / "local-rag" / "collection.sqlite3")


def offline_bundle_path(collection_name: str) -> Path:
    """返回资料集默认的离线包目录。"""
    safe_name = "".join(character if character.isalnum() or character in "-_" else "_" for character in collection_name)
    safe_name = safe_name.strip("._") or "default"
    return Path.home() / ".local" / "share" / "local-rag" / "offline-bundles" / safe_name


def create_app(db_path: str | Path | None = None) -> FastAPI:
    database_file = Path(db_path or database_path()).expanduser()
    collection = Collection(database_file)
    table_directory = database_file.parent / f"{database_file.name}.tables"
    progress = {
        "active": False, "current": "", "completed": 0, "total": 0,
        "collection": "default", "page": 0, "page_total": 0,
        "searchable_pages": 0, "ocr_pages": 0,
    }
    last_import: dict[str, object] | None = None
    progress_lock = threading.Lock()

    app = FastAPI(title="Local RAG Workbench", docs_url=None, redoc_url=None)
    app.state.collection = collection
    app.state.table_uploads = {}
    app.state.table_results = {}
    offline_bundle_results: dict[str, dict[str, object]] = {}

    def get_collection(name: str) -> Collection:
        try:
            return collection.for_collection(name)
        except (KeyError, ValueError) as error:
            raise HTTPException(status_code=404, detail=f"未找到资料集：{name}") from error

    def sources_with_annotations(
        selected: Collection, sources: list[dict[str, object]]
    ) -> list[dict[str, object]]:
        annotations_by_passage: dict[int, list[dict[str, object]]] = {}
        for annotation in list_annotations(selected):
            passage_id = annotation["passage_id"]
            if passage_id is not None:
                annotations_by_passage.setdefault(passage_id, []).append(annotation)
        annotated_sources = []
        for source in sources:
            document = selected.document_record(str(source["file"]))
            annotated_sources.append({
                **source,
                "document_id": document["id"] if document else None,
                "annotations": annotations_by_passage.get(source["id"], []),
            })
        return annotated_sources

    def verified_answer_sources(
        selected: Collection, sources: list[dict[str, object]]
    ) -> list[dict[str, object]]:
        verified_sources: list[dict[str, object]] = []
        for source in sources:
            passage_id = source.get("id")
            if isinstance(passage_id, bool) or not isinstance(passage_id, int):
                raise HTTPException(status_code=400, detail="回答出处无效，请重新提问后重试。")
            passage = selected.passage(passage_id)
            if passage is None:
                raise HTTPException(status_code=400, detail="回答出处不属于当前知识库空间，请重新提问后重试。")
            verified_source = passage_json(passage)
            content_sha256 = source.get("content_sha256")
            if content_sha256 is not None:
                current_hash = hashlib.sha256(passage.content.encode("utf-8")).hexdigest()
                if content_sha256 != current_hash:
                    raise HTTPException(status_code=400, detail="回答出处已过期，请重新提问后重试。")
            else:
                # 兼容旧答案 JSON，并拒绝能从原始来源信息识别出的陈旧出处。
                identity_fields = ("title", "file", "location", "excerpt", "modified_at")
                if any(
                    key in source and source[key] != verified_source.get(key)
                    for key in identity_fields
                ):
                    raise HTTPException(status_code=400, detail="回答出处已过期，请重新提问后重试。")
            verified_source["excerpt"] = passage.content
            verified_sources.append(verified_source)
        return verified_sources

    def answer_note_with_source_links(
        selected: Collection, note: dict[str, object]
    ) -> dict[str, object]:
        result = dict(note)
        linked_sources = []
        for source in note.get("sources", []):
            linked = dict(source)
            passage_id = linked.get("id")
            if isinstance(passage_id, int):
                is_audio = str(linked.get("file_type") or "").lower().lstrip(".") in {
                    "wav", "mp3", "m4a", "flac", "ogg"
                }
                route = "audio" if is_audio else "source"
                url = f"/{route}/{passage_id}"
                if selected.collection_name != "default":
                    url += f"?collection={quote(selected.collection_name, safe='')}"
                original_text = str(linked.get("excerpt") or "")
                content_hash = linked.get("content_sha256") or hashlib.sha256(
                    original_text.encode("utf-8")
                ).hexdigest()
                query = [f"content_sha256={content_hash}"]
                if not is_audio:
                    excerpt = linked.get("selected_excerpt")
                    if isinstance(excerpt, str) and excerpt:
                        start = original_text.find(excerpt)
                        if start >= 0:
                            query.extend((f"selection_start={start}", f"selection_end={start + len(excerpt)}"))
                url += ("&" if "?" in url else "?") + "&".join(query)
                linked["url"] = url
            linked_sources.append(linked)
        result["sources"] = linked_sources
        return result

    def get_table(table_id: str) -> dict[str, object]:
        table = app.state.table_uploads.get(table_id)
        if table is None:
            table = collection.table_record_by_id(table_id)
            if table is not None:
                table = {**table, "path": Path(table["path"])}
        if table is None:
            raise HTTPException(status_code=404, detail="找不到表格上传记录，请重新上传文件后继续。")
        return table

    def imported_pdf_documents(
        selected: Collection,
        collection_name: str,
        imported_path: str | Path,
        result: dict[str, object],
    ) -> dict[str, object]:
        root = Path(imported_path).expanduser().resolve()
        documents = []
        for document in selected.documents():
            path = Path(str(document["path"]))
            if path.suffix.lower() != ".pdf":
                continue
            if path != root and (not root.is_dir() or root not in path.parents):
                continue
            page_count = document.get("page_count")
            if not page_count:
                continue
            documents.append({
                "document_id": document["id"],
                "title": document["title"],
                "page_count": page_count,
                "ocr_pages": document.get("ocr_pages", 0),
            })
        return {**result, "collection": collection_name, "preview_documents": documents}

    def get_pdf_document_page(
        collection_name: str, document_id: int, page_number: int
    ) -> tuple[Collection, dict[str, object], Path]:
        selected = get_collection(collection_name)
        document = next(
            (item for item in selected.documents() if item["id"] == document_id),
            None,
        )
        if document is None or document["file_type"] != "pdf":
            raise HTTPException(status_code=404, detail="找不到此资料集中的 PDF 文档。")
        page_count = document.get("page_count")
        if not page_count or page_number < 1 or page_number > int(page_count):
            raise HTTPException(status_code=404, detail="找不到 PDF 页面。")
        path = Path(str(document["path"]))
        if not path.is_file():
            raise HTTPException(status_code=404, detail="原始 PDF 已不可用。")
        return selected, document, path

    def render_pdf_page(path: Path, page_number: int) -> bytes:
        try:
            import pypdfium2 as pdfium
        except ImportError as error:
            raise HTTPException(status_code=404, detail="PDF 页面渲染不可用。") from error
        document = pdfium.PdfDocument(str(path))
        try:
            page_index = page_number - 1
            if page_index < 0 or page_index >= len(document):
                raise HTTPException(status_code=404, detail="找不到 PDF 页面。")
            bitmap = document[page_index].render(scale=1.5)
            image = bitmap.to_pil()
            output = BytesIO()
            image.save(output, format="PNG")
            return output.getvalue()
        finally:
            document.close()

    def pdf_page_image_response(path: Path, page_number: int) -> Response:
        return Response(
            render_pdf_page(path, page_number),
            media_type="image/png",
            headers={"Cache-Control": "private, max-age=300"},
        )

    @app.get("/api/documents/{document_id}/pages/{page_number}")
    def pdf_document_page_text(
        document_id: int,
        page_number: int,
        name: str = Query(default="default", alias="collection"),
    ) -> dict[str, object]:
        selected, document, path = get_pdf_document_page(name, document_id, page_number)
        passages = selected.page_passages(path, page_number)
        return {
            "document_id": document_id,
            "title": document["title"],
            "page": page_number,
            "page_count": document["page_count"],
            "text": "\n\n".join(item.content.strip() for item in passages if item.content.strip()),
        }

    @app.get("/api/documents/{document_id}/pages/{page_number}/image.png")
    def pdf_document_page_image(
        document_id: int,
        page_number: int,
        name: str = Query(default="default", alias="collection"),
    ) -> Response:
        _, _, path = get_pdf_document_page(name, document_id, page_number)
        return pdf_page_image_response(path, page_number)

    @app.get("/api/documents/{document_id}/file.pdf")
    def pdf_document_file(
        document_id: int,
        name: str = Query(default="default", alias="collection"),
    ) -> FileResponse:
        _, document, path = get_pdf_document_page(name, document_id, 1)
        return FileResponse(
            path,
            media_type="application/pdf",
            filename=Path(str(document["path"])).name,
            content_disposition_type="inline",
        )

    @app.get("/", include_in_schema=False)
    def index() -> HTMLResponse:
        index_file = STATIC_DIR / "index.html"
        if index_file.is_file():
            return HTMLResponse(index_file.read_text(encoding="utf-8"))
        return HTMLResponse(
            "<!doctype html><html><title>Local RAG</title><body>"
            "<h1>Local RAG Workbench</h1><p>Browser interface is not installed.</p>"
            "</body></html>"
        )

    @app.get("/api/status")
    def status(name: str = Query(default="default", alias="collection")) -> dict[str, object]:
        selected = get_collection(name)
        counts = selected.counts()
        with progress_lock:
            current_progress = dict(progress)
        return {
            "collection": name,
            **counts,
            "progress": current_progress,
            "last_import": last_import,
            "ocr": ocr_status(),
        }

    @app.get("/api/collections")
    def collections() -> dict[str, object]:
        return {"collections": collection.list_collections()}

    def knowledge_archive_directory(name: str) -> Path:
        safe_name = "".join(character if character.isalnum() or character in "-_" else "_" for character in name)
        safe_name = safe_name.strip("._-") or "collection"
        name_hash = hashlib.sha256(name.encode("utf-8")).hexdigest()[:12]
        return database_file.parent / f"{database_file.name}.archives" / f"{safe_name}-{name_hash}"

    @app.get("/api/collections/{name}/archive")
    async def export_knowledge_archive(name: str) -> FileResponse:
        from rag_workbench.knowledge_archive_export import export_collection_archive

        selected = get_collection(name)
        database_file.parent.mkdir(parents=True, exist_ok=True)
        archive_path = database_file.parent / f".knowledge-archive-export-{uuid4().hex}.zip"
        try:
            await run_in_threadpool(export_collection_archive, selected, archive_path)
        except (OSError, ValueError, RuntimeError) as error:
            archive_path.unlink(missing_ok=True)
            raise HTTPException(status_code=400, detail=f"无法导出资料档案：{error}") from error
        safe_name = "".join(character if character.isalnum() or character in "-_" else "_" for character in name)
        safe_name = safe_name.strip("._-") or "collection"
        return FileResponse(
            archive_path,
            media_type="application/zip",
            filename=f"资料档案-{safe_name}.zip",
            background=BackgroundTask(archive_path.unlink, missing_ok=True),
        )

    @app.post("/api/collections/{name}/archive/selected")
    async def export_selected_knowledge_archive(
        name: str, request: SelectedArchiveExportRequest
    ) -> FileResponse:
        from rag_workbench.knowledge_archive_export import export_collection_archive

        selected = get_collection(name)
        database_file.parent.mkdir(parents=True, exist_ok=True)
        archive_path = database_file.parent / f".knowledge-archive-export-{uuid4().hex}.zip"
        try:
            await run_in_threadpool(
                export_collection_archive, selected, archive_path, request.document_ids
            )
        except (OSError, ValueError, RuntimeError) as error:
            archive_path.unlink(missing_ok=True)
            raise HTTPException(status_code=400, detail=f"无法导出资料档案：{error}") from error
        safe_name = "".join(character if character.isalnum() or character in "-_" else "_" for character in name)
        safe_name = safe_name.strip("._-") or "collection"
        return FileResponse(
            archive_path,
            media_type="application/zip",
            filename=f"资料档案-{safe_name}-选中项.zip",
            background=BackgroundTask(archive_path.unlink, missing_ok=True),
        )

    @app.post("/api/collections/{name}/archive")
    async def import_knowledge_archive(name: str, request: Request) -> dict[str, object]:
        from rag_workbench.audio_ingest import (
            SUPPORTED_AUDIO_SUFFIXES,
            TranscriptSegment,
            persist_audio_segments,
        )
        from rag_workbench.knowledge_archive_export import import_collection_archive
        from rag_workbench.table_answers import inspect_table

        selected = get_collection(name)
        database_file.parent.mkdir(parents=True, exist_ok=True)
        uploaded_archive = database_file.parent / f".knowledge-archive-upload-{uuid4().hex}.zip"
        destination = knowledge_archive_directory(name) / uuid4().hex
        completed = False
        try:
            selected.pin_collection_identity()
            total_bytes = 0
            with uploaded_archive.open("wb") as output:
                async for chunk in request.stream():
                    total_bytes += len(chunk)
                    if total_bytes > _MAX_KNOWLEDGE_ARCHIVE_UPLOAD_BYTES:
                        raise HTTPException(status_code=413, detail="资料档案超过上传大小限制。")
                    output.write(chunk)

            def import_and_index() -> dict[str, object]:
                archive = import_collection_archive(uploaded_archive, destination)
                indexed_paths: list[Path] = []
                indexed_table_ids: list[str] = []
                restored_documents: list[dict[str, str]] = []
                try:
                    for document in archive["documents"]:
                        path = Path(str(document["path"]))
                        indexed_paths.append(path)
                        if path.suffix.lower() in SUPPORTED_AUDIO_SUFFIXES:
                            audio_segments = document.get("audio_segments") or []
                            if not audio_segments:
                                raise ValueError(f"音频资料缺少可恢复的转录片段：{path.name}")
                            segments = [
                                TranscriptSegment(
                                    text=str(segment["text"]),
                                    start=float(segment["start"]),
                                    end=float(segment["end"]),
                                    index=int(segment["index"]),
                                )
                                for segment in audio_segments
                            ]
                            stat = path.stat()
                            selected.add_document(
                                str(path.resolve()),
                                str(document["title"]),
                                str(document["file_type"]),
                                [
                                    (str(segment["text"]), str(segment.get("location") or ""))
                                    for segment in audio_segments
                                ],
                                modified_at=str(document.get("modified_at") or ""),
                                mtime_ns=stat.st_mtime_ns,
                                size=stat.st_size,
                                checksum=hashlib.sha256(path.read_bytes()).hexdigest(),
                            )
                            persist_audio_segments(selected, path, segments)
                            result = {"imported": 1, "unchanged": 0, "errors": []}
                        else:
                            result = import_path(selected, path, ocr=bool(document.get("ocr_pages")))
                        if result.get("errors") or int(result.get("imported", 0)) + int(result.get("unchanged", 0)) != 1:
                            detail = result.get("errors") or [{"error": "未能提取出可搜索的内容"}]
                            raise ValueError(f"导入原始资料失败：{detail[0]['error']}")
                        metadata = dict(document.get("metadata") or {})
                        if document.get("source_url"):
                            metadata["source_url"] = document["source_url"]
                        if document.get("source_path"):
                            metadata["source_path"] = document["source_path"]
                        metadata["original_filename"] = document["filename"]
                        selected.restore_archived_document_metadata(
                            path,
                            title=str(document["title"]),
                            file_type=str(document["file_type"]),
                            imported_at=str(document.get("imported_at") or ""),
                            modified_at=str(document.get("modified_at") or ""),
                            metadata=metadata,
                        )
                        restored_documents.append({
                            "title": str(document["title"]),
                            "filename": str(document["filename"]),
                            "source_path": str(
                                document.get("source_path") or metadata.get("source_path") or ""
                            ),
                            "source_url": str(
                                document.get("source_url") or metadata.get("source_url") or ""
                            ),
                        })
                    for table in archive.get("tables", []):
                        path = Path(str(table["path"]))
                        archived_metadata = dict(table.get("metadata") or {})
                        archived_sheet = archived_metadata.get("sheet")
                        try:
                            preview = inspect_table(
                                path,
                                sheet=archived_sheet if isinstance(archived_sheet, str) and archived_sheet else None,
                            )
                        except (zipfile.BadZipFile, KeyError, SyntaxError) as error:
                            raise ValueError("资料档案中的表格文件已损坏。") from error
                        metadata = {
                            **archived_metadata,
                            "row_count": preview["row_count"],
                            "sheets": preview["sheets"],
                            "sheet": preview["sheet"],
                            "columns": preview["columns"],
                            "source_path": str(table.get("source_path") or archived_metadata.get("source_path") or ""),
                            "original_filename": str(table["filename"]),
                        }
                        table_id = uuid4().hex
                        selected.add_table(
                            table_id,
                            path,
                            str(table["filename"]),
                            str(table["format"]),
                            metadata,
                            imported_at=str(table.get("imported_at") or ""),
                            replace_existing=False,
                        )
                        indexed_table_ids.append(table_id)
                except Exception:
                    for table_id in reversed(indexed_table_ids):
                        try:
                            selected.remove_table(table_id)
                        except ValueError:
                            pass
                    for path in indexed_paths:
                        if selected.document_record(path) is not None:
                            selected.remove_document(str(path))
                    raise
                return {
                    "collection": name,
                    "source_collection": archive["collection"],
                    "document_count": archive["document_count"],
                    "table_count": archive["table_count"],
                    "documents": restored_documents,
                }

            result = await run_in_threadpool(import_and_index)
            completed = True
            return result
        except (OSError, ValueError, RuntimeError) as error:
            raise HTTPException(status_code=400, detail=f"无法导入资料档案：{error}") from error
        finally:
            uploaded_archive.unlink(missing_ok=True)
            if not completed:
                shutil.rmtree(destination, ignore_errors=True)

    @app.get("/api/collections/{name}/offline-bundle/preview")
    def preview_collection_offline_bundle(name: str) -> dict[str, object]:
        """预览资料集将包含的文档、问答引用和外部链接。"""
        from rag_workbench.offline_knowledge_bundle import preview_offline_bundle

        try:
            return preview_offline_bundle(get_collection(name))
        except (OSError, ValueError, RuntimeError) as error:
            raise HTTPException(status_code=400, detail=f"无法预览离线阅读包：{error}") from error

    @app.post("/api/collections/{name}/offline-bundle")
    def create_collection_offline_bundle(
        name: str, request: OfflineBundleExportRequest
    ) -> dict[str, object]:
        """生成可直接打开的离线站点及其 ZIP 压缩包。"""
        from rag_workbench.offline_knowledge_bundle import export_offline_bundle

        output = Path(request.output).expanduser() if request.output else offline_bundle_path(name)
        try:
            result = export_offline_bundle(
                get_collection(name),
                output,
                title=request.title,
                archive=Path(request.archive).expanduser() if request.archive else None,
            )
        except (OSError, ValueError, RuntimeError) as error:
            raise HTTPException(status_code=400, detail=f"无法导出离线阅读包：{error}") from error
        offline_bundle_results[name] = result
        response = dict(result)
        response["download_url"] = f"/api/collections/{quote(name, safe='')}/offline-bundle/download"
        response["entrypoint_url"] = (
            f"/api/collections/{quote(name, safe='')}/offline-bundle/site/index.html"
        )
        response["archive_url"] = response["download_url"] + "?kind=archive"
        return response

    def offline_bundle_result(name: str) -> dict[str, object] | None:
        result = offline_bundle_results.get(name)
        if result is not None:
            return result
        output = offline_bundle_path(name)
        entrypoint = output / "index.html"
        archive = output.with_suffix(".zip")
        if not entrypoint.is_file() or not archive.is_file():
            return None
        return {
            "output": str(output),
            "entrypoint": str(entrypoint),
            "archive": str(archive),
        }

    @app.get("/api/collections/{name}/offline-bundle/site/{asset_path:path}")
    def browse_collection_offline_bundle(name: str, asset_path: str) -> FileResponse:
        """通过应用临时浏览最近生成的离线站点，保持相对资源路径可用。"""
        result = offline_bundle_result(name)
        if result is None:
            raise HTTPException(status_code=404, detail="请先导出此资料集的离线阅读包。")
        output = Path(str(result.get("output", ""))).expanduser().resolve()
        requested = (output / asset_path).resolve()
        try:
            requested.relative_to(output)
        except ValueError as error:
            raise HTTPException(status_code=404, detail="未找到离线阅读站点文件。") from error
        if not requested.is_file():
            raise HTTPException(status_code=404, detail="未找到离线阅读站点文件。")
        return FileResponse(requested)

    @app.get("/api/collections/{name}/offline-bundle/download")
    def download_collection_offline_bundle(
        name: str,
        kind: str = Query(default="archive"),
        path: str | None = Query(default=None),
    ) -> FileResponse:
        """下载最近一次导出的入口文件或压缩包。"""
        result = offline_bundle_result(name)
        if result is None:
            raise HTTPException(status_code=404, detail="请先导出此资料集的离线阅读包。")
        if path:
            requested = Path(path).expanduser().resolve()
            candidates = {
                Path(str(result.get("archive"))).expanduser().resolve(): "archive",
                Path(str(result.get("entrypoint"))).expanduser().resolve(): "entrypoint",
            }
            kind = candidates.get(requested, "")
        if kind not in {"archive", "entrypoint"}:
            raise HTTPException(status_code=400, detail="下载类型必须是 archive 或 entrypoint。")
        value = result.get(kind)
        if not value:
            raise HTTPException(status_code=404, detail="导出结果中没有可下载的文件。")
        file_path = Path(str(value)).expanduser()
        if not file_path.is_file():
            raise HTTPException(status_code=404, detail="离线包文件已不存在，请重新导出。")
        if kind == "archive":
            return FileResponse(
                file_path,
                media_type="application/zip",
                filename=file_path.name,
                content_disposition_type="attachment",
            )
        return FileResponse(
            file_path,
            media_type="text/html; charset=utf-8",
            filename=file_path.name,
            content_disposition_type="inline",
        )

    @app.post("/api/collections")
    def create_collection(request: CollectionRequest) -> dict[str, object]:
        try:
            return collection.create_collection(request.name)
        except ValueError as error:
            raise HTTPException(status_code=400, detail=str(error)) from error

    @app.patch("/api/collections/{name}")
    def rename_collection(name: str, request: RenameCollectionRequest) -> dict[str, object]:
        try:
            return collection.rename_collection(name, request.new_name)
        except ValueError as error:
            raise HTTPException(status_code=400, detail=str(error)) from error

    @app.delete("/api/collections/{name}")
    def delete_collection(name: str) -> dict[str, object]:
        try:
            collection.delete_collection(name)
        except ValueError as error:
            raise HTTPException(status_code=400, detail=str(error)) from error
        return {"deleted": name}

    @app.get("/api/documents")
    def documents(name: str = Query(default="default", alias="collection")) -> dict[str, object]:
        selected = get_collection(name)
        return {
            "documents": [
                {
                    "id": document["id"],
                    "title": document["title"],
                    "path": document["path"],
                    "file_type": document["file_type"],
                    "imported_at": document.get("imported_at"),
                    "page_count": document.get("page_count"),
                    "passages": document.get("passages", 0),
                    "searchable_pages": document.get("searchable_pages", 0),
                    "ocr_pages": document.get("ocr_pages", 0),
                    "summary": _catalog_summary(document),
                    "source_id": document.get("source_id"),
                    "source_location": document.get("source_location"),
                    "metadata": document.get("metadata", {}),
                    "tags": document.get("tags", []),
                    "source_url": (
                        f"/source/{document['source_id']}?collection={quote(name, safe='')}"
                        if document.get("source_id") is not None else None
                    ),
                }
                for document in selected.document_catalog()
            ]
        }

    @app.get("/api/document-tags")
    def document_tags(name: str = Query(default="default", alias="collection")) -> dict[str, object]:
        return {"tags": get_collection(name).document_tags()}

    @app.patch("/api/documents/{document_id}/tags")
    def update_document_tags(
        document_id: int,
        request: DocumentTagsRequest,
        name: str = Query(default="default", alias="collection"),
    ) -> dict[str, object]:
        try:
            document = get_collection(name).set_document_tags(document_id, request.tags)
        except ValueError as error:
            raise HTTPException(status_code=400, detail=str(error)) from error
        return {"document": document}

    @app.patch("/api/documents/tags/batch")
    def update_documents_tags(
        request: BatchDocumentTagsRequest,
        name: str = Query(default="default", alias="collection"),
    ) -> dict[str, object]:
        try:
            return get_collection(name).set_documents_tags(request.document_ids, request.tags)
        except ValueError as error:
            raise HTTPException(status_code=400, detail=str(error)) from error

    @app.get("/api/annotations")
    def annotations(
        name: str = Query(default="default", alias="collection"),
        query: str = "",
        document_id: int | None = None,
        passage_id: int | None = None,
        source: str | None = None,
    ) -> dict[str, object]:
        return {
            "annotations": list_annotations(
                get_collection(name),
                query=query,
                document_id=document_id,
                passage_id=passage_id,
                source=source,
            )
        }

    @app.post("/api/annotations")
    def add_annotation(
        request: AnnotationRequest,
        name: str | None = Query(default=None, alias="collection"),
    ) -> dict[str, object]:
        try:
            return create_annotation(
                get_collection(name or request.collection),
                passage_id=request.passage_id,
                quote=request.quote,
                start_offset=request.start_offset,
                end_offset=request.end_offset,
                note=request.note,
            )
        except ValueError as error:
            raise HTTPException(status_code=400, detail=str(error)) from error

    @app.patch("/api/annotations/{annotation_id}")
    def edit_annotation(
        annotation_id: int,
        request: AnnotationUpdateRequest,
        name: str | None = Query(default=None, alias="collection"),
    ) -> dict[str, object]:
        try:
            result = update_annotation(
                get_collection(name or request.collection), annotation_id, request.note
            )
        except ValueError as error:
            raise HTTPException(status_code=400, detail=str(error)) from error
        if result is None:
            raise HTTPException(status_code=404, detail="找不到这条批注")
        return result

    @app.delete("/api/annotations/{annotation_id}")
    def remove_annotation(
        annotation_id: int,
        name: str = Query(default="default", alias="collection"),
    ) -> dict[str, int]:
        if not delete_annotation(get_collection(name), annotation_id):
            raise HTTPException(status_code=404, detail="找不到这条批注")
        return {"deleted": annotation_id}

    @app.get("/api/documents/catalog/export")
    def export_document_catalog(
        request: Request, name: str = Query(default="default", alias="collection")
    ) -> Response:
        selected = get_collection(name)
        entries = []
        for document in selected.document_catalog():
            summary = _catalog_summary(document)
            source_id = document.get("source_id")
            source_url = (
                f"{str(request.base_url).rstrip('/')}/source/{source_id}"
                f"?collection={quote(name, safe='')}"
                if source_id is not None else ""
            )
            location = str(document.get("source_location") or "原文片段")
            entries.append({
                "title": document["title"],
                "summary": summary,
                "source_url": source_url,
                "source_label": f"{document['title']} · {location}",
                "path": Path(str(document["path"])).name,
            })
        content = render_catalog_html(entries, f"资料目录 · {name}")
        filename = quote(f"资料目录-{name}.html", safe="")
        return Response(
            content=content,
            media_type="text/html; charset=utf-8",
            headers={
                "Content-Disposition": (
                    'attachment; filename="library-catalog.html"; '
                    f"filename*=UTF-8''{filename}"
                )
            },
        )

    @app.get("/api/collections/{name}/tables")
    def collection_tables(name: str) -> dict[str, object]:
        selected = get_collection(name)
        tables = [
            {
                "table_id": table["table_id"],
                "filename": table["filename"],
                "format": table["format"],
                "row_count": table.get("row_count", 0),
                "sheets": table.get("sheets", []),
                "sheet": table.get("sheet"),
            }
            for table in selected.tables()
        ]
        return {"tables": tables}

    @app.post("/api/collections/{name}/tables")
    async def import_table(
        name: str,
        request: Request,
        filename: str = Query(..., min_length=1),
    ) -> dict[str, object]:
        from rag_workbench.table_answers import TableAnswerError, inspect_table

        suffix = Path(filename).suffix.casefold()
        if suffix not in {".csv", ".xlsx"}:
            raise HTTPException(status_code=400, detail="请选择 CSV 或 XLSX 文件。")
        content = await request.body()
        if not content:
            raise HTTPException(status_code=400, detail="所选表格为空。")

        selected = get_collection(name)
        files_directory = table_directory / "files"
        files_directory.mkdir(parents=True, exist_ok=True)
        temporary_path = files_directory / f"{uuid4().hex}{suffix}"
        temporary_path.write_bytes(content)
        try:
            preview = inspect_table(temporary_path)
            metadata = {
                "row_count": preview["row_count"],
                "sheets": preview["sheets"],
                "sheet": preview["sheet"],
                "columns": preview["columns"],
            }
            record = selected.add_table(
                uuid4().hex,
                temporary_path,
                Path(filename).name,
                suffix.lstrip("."),
                metadata,
            )
        except (OSError, TableAnswerError, ValueError) as error:
            temporary_path.unlink(missing_ok=True)
            raise HTTPException(status_code=400, detail=str(error)) from error

        previous_path = record.get("previous_path")
        if previous_path and Path(previous_path) != temporary_path:
            Path(previous_path).unlink(missing_ok=True)
        return {
            "table_id": record["table_id"],
            "filename": Path(filename).name,
            **preview,
        }

    @app.delete("/api/collections/{name}/tables/{table_id}")
    def remove_table(name: str, table_id: str) -> dict[str, object]:
        selected = get_collection(name)
        try:
            record = selected.remove_table(table_id)
        except ValueError as error:
            raise HTTPException(status_code=404, detail=str(error)) from error
        Path(record["path"]).unlink(missing_ok=True)
        return {"removed": table_id, "filename": record["filename"]}

    @app.get("/api/collections/{name}/tables/{table_id}/file")
    def download_collection_table(name: str, table_id: str) -> FileResponse:
        record = get_collection(name).table_record(table_id)
        if record is None:
            raise HTTPException(status_code=404, detail="找不到此知识库中的表格原文件。")
        path = Path(record["path"])
        if not path.is_file():
            raise HTTPException(status_code=404, detail="表格原文件已不存在。")
        return FileResponse(path, filename=record["filename"])

    @app.delete("/api/documents")
    def remove_document(
        path: str,
        name: str = Query(default="default", alias="collection"),
    ) -> dict[str, object]:
        try:
            return get_collection(name).remove_document(path)
        except ValueError as error:
            raise HTTPException(status_code=404, detail=str(error)) from error

    @app.post("/api/documents/move")
    def move_document_between_collections(request: MoveDocumentRequest) -> dict[str, object]:
        from rag_workbench.collections import move_document

        try:
            source = get_collection(request.collection)
            return move_document(source, request.path, request.destination_collection)
        except ValueError as error:
            raise HTTPException(status_code=400, detail=str(error)) from error

    @app.post("/api/import")
    def import_documents(request: ImportRequest) -> dict[str, object]:
        with progress_lock:
            if progress["active"]:
                raise HTTPException(status_code=409, detail="已有导入任务正在进行。")
            progress.update(
                active=True, current="", completed=0, total=0,
                collection=request.collection, page=0, page_total=0,
                searchable_pages=0, ocr_pages=0,
            )

        def update_progress(current: str, completed: int, total: int) -> None:
            with progress_lock:
                progress.update(current=current, completed=completed, total=total)

        def update_page_progress(current: str, page: int, total: int, searchable: int, ocr_pages: int) -> None:
            with progress_lock:
                progress.update(
                    current=current, page=page, page_total=total,
                    searchable_pages=searchable, ocr_pages=ocr_pages,
                )

        try:
            selected = get_collection(request.collection)
            result = import_path(
                selected, request.path, update_progress, ocr=request.ocr,
                on_page_progress=update_page_progress,
            )
            result = imported_pdf_documents(selected, request.collection, request.path, result)
            with progress_lock:
                nonlocal last_import
                last_import = result
            return result
        except ValueError as error:
            raise HTTPException(status_code=400, detail=str(error)) from error
        finally:
            with progress_lock:
                progress["active"] = False

    @app.post("/api/documents/{document_id}/reindex")
    def reindex_one_document(document_id: int, request: ReindexRequest) -> dict[str, object]:
        selected = get_collection(request.collection)
        document = selected.document(document_id)
        if document is None:
            raise HTTPException(status_code=404, detail="找不到此资料集中的文档。")

        with progress_lock:
            if progress["active"]:
                raise HTTPException(status_code=409, detail="已有导入任务正在进行。")
            progress.update(
                active=True, current="", completed=0, total=0,
                collection=request.collection, page=0, page_total=0,
                searchable_pages=0, ocr_pages=0,
            )

        def update_progress(current: str, completed: int, total: int) -> None:
            with progress_lock:
                progress.update(current=current, completed=completed, total=total)

        def update_page_progress(
            current: str, page: int, total: int, searchable: int, ocr_pages: int
        ) -> None:
            with progress_lock:
                progress.update(
                    current=current, page=page, page_total=total,
                    searchable_pages=searchable, ocr_pages=ocr_pages,
                )

        try:
            result = reindex_document(
                selected,
                str(document["path"]),
                update_progress,
                ocr=request.ocr,
                on_page_progress=update_page_progress,
            )
            errors = result.get("errors") or []
            if errors:
                reason = errors[0].get("error", "无法读取源文件。")
                message = (
                    "刷新失败，旧索引已保留。请检查源文件内容和可读性，修复后重试。"
                    f"原因：{reason}"
                )
                return {
                    "success": False,
                    "error": message,
                    "document_id": document_id,
                    "imported": 0,
                    "unchanged": 0,
                    "errors": [{"error": message}],
                }
            result = imported_pdf_documents(selected, request.collection, str(document["path"]), result)
            updated_document = selected.document(document_id)
            if updated_document is None:
                raise HTTPException(
                    status_code=422,
                    detail="刷新失败，旧索引已保留。请检查资料集状态后重试。",
                )
            result.update(
                success=True,
                error=None,
                document_id=document_id,
                document=updated_document,
                chunks=updated_document["passages"],
            )
            with progress_lock:
                nonlocal last_import
                last_import = result
            return result
        except ValueError as error:
            message = (
                "刷新失败，旧索引已保留。请检查源文件是否存在且格式受支持。"
                f"原因：{error}"
            )
            return {
                "success": False,
                "error": message,
                "document_id": document_id,
                "imported": 0,
                "unchanged": 0,
                "errors": [{"error": message}],
            }
        except (RuntimeError, sqlite3.Error) as error:
            raise HTTPException(
                status_code=422,
                detail=f"刷新失败，旧索引已保留。请检查源文件和本地索引状态，修复后重试。原因：{error}",
            ) from error
        finally:
            with progress_lock:
                progress["active"] = False

    @app.post("/api/documents/{document_id}/replace")
    async def replace_document_source(
        document_id: int,
        file: UploadFile = File(...),
        name: str = Query(default="default", alias="collection"),
        ocr: bool = Query(default=False),
    ) -> dict[str, object]:
        selected = get_collection(name)
        document = selected.document(document_id)
        if document is None:
            raise HTTPException(status_code=404, detail="找不到此资料集中的文档。")

        filename = file.filename or ""
        safe_filename = Path(filename).name
        suffix = Path(safe_filename).suffix.lower()
        if (
            not filename
            or safe_filename != filename
            or "/" in filename
            or "\\" in filename
            or suffix not in {".pdf", ".md", ".markdown", ".txt"}
        ):
            raise HTTPException(status_code=400, detail="请上传 PDF、Markdown 或纯文本文件，并提供不含目录的文件名。")

        def file_family(value: str) -> str | None:
            normalized = value.lower().lstrip(".")
            if normalized == "pdf":
                return "pdf"
            if normalized in {"md", "markdown"}:
                return "markdown"
            if normalized == "txt":
                return "text"
            return None

        target_path = Path(str(document["path"])).expanduser()
        source_family = file_family(str(document.get("file_type") or ""))
        if source_family is None or file_family(target_path.suffix) != source_family:
            raise HTTPException(status_code=400, detail="此文档的原始格式不支持在线替换。")
        if file_family(suffix) != source_family:
            raise HTTPException(status_code=400, detail="替换文件必须与原文档使用相同的文件格式。")

        try:
            target_path = target_path.resolve(strict=True)
        except OSError as error:
            raise HTTPException(status_code=404, detail="原始文件已不可用，无法替换。") from error
        if not target_path.is_file():
            raise HTTPException(status_code=404, detail="原始文件已不可用，无法替换。")

        content = await file.read()
        if not content:
            raise HTTPException(status_code=400, detail="替换文件不能为空。")
        if suffix == ".pdf":
            if not content.startswith(b"%PDF-"):
                raise HTTPException(status_code=400, detail="上传内容不是有效的 PDF 文件。")
        else:
            try:
                content.decode("utf-8")
            except UnicodeDecodeError as error:
                raise HTTPException(status_code=400, detail="文本文件必须使用 UTF-8 编码。") from error

        with progress_lock:
            if progress["active"]:
                raise HTTPException(status_code=409, detail="当前已有导入任务正在进行。")
            progress.update(
                active=True, current=safe_filename, completed=0, total=1,
                collection=name, page=0, page_total=0,
                searchable_pages=0, ocr_pages=0,
            )

        temporary_path = target_path.with_name(f".{target_path.name}.{uuid4().hex}.tmp")
        backup_path = target_path.with_name(f".{target_path.name}.{uuid4().hex}.bak")
        backup_created = False
        replacement_installed = False
        replacement_succeeded = False
        rollback_completed = False
        try:
            temporary_path.write_bytes(content)
            try:
                os.link(target_path, backup_path)
                backup_created = True
            except OSError:
                shutil.copy2(target_path, backup_path)
                backup_created = True
            os.replace(temporary_path, target_path)
            replacement_installed = True

            result = await run_in_threadpool(
                import_uploaded, selected, target_path, name, ocr, True
            )
            errors = result.get("errors") or []
            if errors:
                first_error = errors[0].get("error", "无法解析替换文件。")
                raise HTTPException(status_code=422, detail=f"替换文件索引失败：{first_error}")

            replacement_succeeded = True
            return {
                **result,
                "document_id": document_id,
                "filename": safe_filename,
                "title": str(document["title"]),
            }
        except Exception:
            if replacement_installed:
                if backup_created and backup_path.exists():
                    os.replace(backup_path, target_path)
                    rollback_completed = True
                else:
                    target_path.unlink(missing_ok=True)
                    rollback_completed = True
            raise
        finally:
            temporary_path.unlink(missing_ok=True)
            if replacement_succeeded:
                try:
                    backup_path.unlink(missing_ok=True)
                except OSError:
                    pass
            elif not replacement_installed or rollback_completed:
                backup_path.unlink(missing_ok=True)
            with progress_lock:
                progress["active"] = False

    @app.post("/api/folder-import/preview")
    def preview_document_folder(request: FolderPreviewRequest) -> dict[str, object]:
        """扫描本机文件夹并返回可导入文件及现有索引状态。"""
        selected = get_collection(request.collection)
        try:
            return {
                **preview_folder(request.path, selected, ocr=request.ocr, sync=request.sync),
                "collection": request.collection,
            }
        except (OSError, ValueError) as error:
            raise HTTPException(status_code=400, detail=f"无法扫描文件夹：{error}") from error

    def import_document_folder(
        selected: Collection,
        path: str | Path,
        relative_files: list[str] | None,
        collection_name: str,
        ocr: bool,
        sync: bool = False,
    ) -> dict[str, object]:
        def update_progress(current: str, completed: int, total: int) -> None:
            with progress_lock:
                progress.update(current=current, completed=completed, total=total)

        def update_page_progress(
            current: str, page: int, total: int, searchable: int, ocr_pages: int
        ) -> None:
            with progress_lock:
                progress.update(
                    current=current,
                    page=page,
                    page_total=total,
                    searchable_pages=searchable,
                    ocr_pages=ocr_pages,
                )

        if sync:
            result = sync_folder(
                selected,
                path,
                on_progress=update_progress,
                ocr=ocr,
                on_page_progress=update_page_progress,
            )
        else:
            if relative_files is None:
                raise ValueError("导入文件夹时必须提供文件清单。")
            result = import_folder(
                selected,
                path,
                files=relative_files,
                on_progress=update_progress,
                ocr=ocr,
                on_page_progress=update_page_progress,
            )
        result = imported_pdf_documents(selected, collection_name, path, result)
        result["collection"] = collection_name
        nonlocal last_import
        with progress_lock:
            last_import = result
        return result

    @app.post("/api/folder-import/import")
    async def import_document_folder_endpoint(
        request: FolderImportRequest,
    ) -> dict[str, object]:
        with progress_lock:
            if progress["active"]:
                raise HTTPException(status_code=409, detail="已有导入任务正在进行。")
            progress.update(
                active=True,
                current="",
                completed=0,
                total=len(request.files or []),
                collection=request.collection,
                page=0,
                page_total=0,
                searchable_pages=0,
                ocr_pages=0,
            )
        try:
            selected = get_collection(request.collection)
            return await run_in_threadpool(
                import_document_folder,
                selected,
                request.path,
                request.files,
                request.collection,
                request.ocr,
                request.sync,
            )
        except ValueError as error:
            raise HTTPException(status_code=400, detail=str(error)) from error
        finally:
            with progress_lock:
                progress["active"] = False

    @app.post("/api/directory-sync")
    async def synchronize_document_directory(
        request: FolderPreviewRequest,
    ) -> dict[str, object]:
        with progress_lock:
            if progress["active"]:
                raise HTTPException(status_code=409, detail="已有导入任务正在进行。")
            progress.update(
                active=True,
                current="",
                completed=0,
                total=0,
                collection=request.collection,
                page=0,
                page_total=0,
                searchable_pages=0,
                ocr_pages=0,
            )
        try:
            selected = get_collection(request.collection)
            return await run_in_threadpool(
                import_document_folder,
                selected,
                request.path,
                None,
                request.collection,
                request.ocr,
                True,
            )
        except ValueError as error:
            raise HTTPException(status_code=400, detail=str(error)) from error
        finally:
            with progress_lock:
                progress["active"] = False

    def browser_folder_relative_path(filename: str, folder_name: str) -> str:
        normalized = filename.replace("\\", "/")
        relative = PurePosixPath(normalized)
        parts = list(relative.parts)
        if (
            not normalized
            or relative.is_absolute()
            or not parts
            or any(part in {"", ".", ".."} for part in parts)
        ):
            raise HTTPException(status_code=400, detail="上传文件路径无效。")
        if parts[0] == folder_name:
            parts.pop(0)
        if not parts:
            raise HTTPException(status_code=400, detail="上传文件路径无效。")
        return PurePosixPath(*parts).as_posix()

    @app.post("/api/folder-import/upload")
    async def upload_document_folder(
        files: list[UploadFile] = File(...),
        collection_name: str = Form(default="default", alias="collection"),
        folder_name: str = Form(..., min_length=1),
        ocr: bool = Form(default=False),
    ) -> dict[str, object]:
        """保存浏览器选择的文件夹资料，并对本次清单统一建立索引。"""
        folder_name = folder_name.replace("\\", "/")
        if "/" in folder_name or folder_name in {"", ".", ".."}:
            raise HTTPException(status_code=400, detail="文件夹名称无效。")
        selected = get_collection(collection_name)
        incoming: list[tuple[UploadFile, str]] = []
        for upload in files:
            if not upload.filename:
                raise HTTPException(status_code=400, detail="上传文件缺少文件名。")
            relative_path = browser_folder_relative_path(upload.filename, folder_name)
            incoming.append((upload, relative_path))
        relative_files = [relative_path for _, relative_path in incoming]
        if len(set(relative_files)) != len(relative_files):
            raise HTTPException(status_code=400, detail="上传清单中包含重复文件路径。")

        with progress_lock:
            if progress["active"]:
                raise HTTPException(status_code=409, detail="已有导入任务正在进行。")
            progress.update(
                active=True,
                current="",
                completed=0,
                total=len(incoming),
                collection=collection_name,
                page=0,
                page_total=0,
                searchable_pages=0,
                ocr_pages=0,
            )

        collection_key = hashlib.sha256(collection_name.encode("utf-8")).hexdigest()[:12]
        folder_key = hashlib.sha256(folder_name.encode("utf-8")).hexdigest()[:12]
        upload_root = (
            database_file.parent
            / f"{database_file.name}.folder-imports"
            / collection_key
            / f"{folder_name[:80]}-{folder_key}"
        )
        backups: dict[str, Path | None] = {}
        try:
            try:
                for upload, relative_path in incoming:
                    destination = upload_root.joinpath(*PurePosixPath(relative_path).parts)
                    destination.parent.mkdir(parents=True, exist_ok=True)
                    backup: Path | None = None
                    if destination.exists():
                        backup = destination.with_name(f".folder-import-{uuid4().hex}.bak")
                        os.replace(destination, backup)
                    backups[relative_path] = backup
                    temporary = destination.with_name(f".folder-import-{uuid4().hex}.tmp")
                    try:
                        with temporary.open("wb") as output:
                            shutil.copyfileobj(upload.file, output)
                        os.replace(temporary, destination)
                    finally:
                        temporary.unlink(missing_ok=True)
            except OSError as error:
                for relative_path, backup in backups.items():
                    destination = upload_root.joinpath(*PurePosixPath(relative_path).parts)
                    if backup is not None and backup.exists():
                        os.replace(backup, destination)
                    elif backup is None:
                        destination.unlink(missing_ok=True)
                raise HTTPException(status_code=500, detail="无法保存上传文件。") from error

            try:
                result = await run_in_threadpool(
                    import_document_folder,
                    selected,
                    upload_root,
                    relative_files,
                    collection_name,
                    ocr,
                )
            except Exception:
                for relative_path, backup in backups.items():
                    destination = upload_root.joinpath(*PurePosixPath(relative_path).parts)
                    if backup is not None and backup.exists():
                        os.replace(backup, destination)
                    elif backup is None:
                        destination.unlink(missing_ok=True)
                raise

            failed_paths = {
                str(item.get("path"))
                for item in result.get("results", [])
                if isinstance(item, dict) and item.get("status") == "failed"
            }
            for relative_path, backup in backups.items():
                destination = upload_root.joinpath(*PurePosixPath(relative_path).parts)
                if relative_path in failed_paths:
                    if backup is not None and backup.exists():
                        os.replace(backup, destination)
                    else:
                        destination.unlink(missing_ok=True)
                elif backup is not None:
                    backup.unlink(missing_ok=True)
            return result
        finally:
            for upload, _ in incoming:
                await upload.close()
            with progress_lock:
                progress["active"] = False

    @app.get("/api/obsidian/preview")
    def preview_obsidian_vault(
        path: str = Query(..., min_length=1),
        name: str = Query(default="default", alias="collection"),
    ) -> dict[str, object]:
        """预览 Obsidian 笔记库的文件夹、标签及目标知识库状态。"""
        from rag_workbench.obsidian_import import preview_vault

        try:
            return preview_vault(path, get_collection(name))
        except ValueError as error:
            raise HTTPException(status_code=400, detail=str(error)) from error
        except OSError as error:
            raise HTTPException(status_code=400, detail=f"无法读取笔记库：{error}") from error

    @app.post("/api/obsidian/import")
    def import_obsidian_vault(request: ObsidianImportRequest) -> dict[str, object]:
        """将预览过的 Obsidian Markdown 笔记导入当前知识库。"""
        from rag_workbench.obsidian_import import import_vault

        selected = get_collection(request.collection)
        with progress_lock:
            if progress["active"]:
                raise HTTPException(status_code=409, detail="已有导入任务正在进行。")
            progress.update(
                active=True, current="", completed=0, total=0,
                collection=request.collection, page=0, page_total=0,
                searchable_pages=0, ocr_pages=0,
            )

        def update_progress(current: str, completed: int, total: int) -> None:
            with progress_lock:
                progress.update(current=current, completed=completed, total=total)

        try:
            result = import_vault(selected, request.path, update_progress)
            result["collection"] = request.collection
            with progress_lock:
                nonlocal last_import
                last_import = result
            return result
        except ValueError as error:
            raise HTTPException(status_code=400, detail=str(error)) from error
        finally:
            with progress_lock:
                progress["active"] = False

    @app.post("/api/upload")
    async def upload_document(
        request: Request,
        filename: str = Query(..., min_length=1),
        name: str = Query(default="default", alias="collection"),
        ocr: bool = Query(default=True),
    ) -> dict[str, object]:
        """Accept an uploaded document, then pass the saved file through normal indexing."""
        selected = get_collection(name)
        safe_name = Path(filename).name
        suffix = Path(safe_name).suffix.lower()
        if safe_name != filename or suffix not in {".pdf", ".md", ".markdown", ".txt"}:
            raise HTTPException(status_code=400, detail="请上传 PDF、Markdown 或纯文本文件，并提供不含目录的文件名。")
        content = await request.body()
        if suffix == ".pdf":
            if not content.startswith(b"%PDF-"):
                raise HTTPException(status_code=400, detail="上传内容不是有效的 PDF 文件。")
        else:
            try:
                content.decode("utf-8")
            except UnicodeDecodeError as error:
                raise HTTPException(status_code=400, detail="文本文件必须使用 UTF-8 编码。") from error
        with progress_lock:
            if progress["active"]:
                raise HTTPException(status_code=409, detail="当前已有导入任务正在进行。")
            progress.update(
                active=True, current=safe_name, completed=0, total=1,
                collection=name, page=0, page_total=0,
                searchable_pages=0, ocr_pages=0,
            )
        upload_dir = database_file.parent / f"{database_file.name}.uploads" / hashlib.sha256(name.encode()).hexdigest()[:12]
        uploaded_path = upload_dir / safe_name
        backup_path = upload_dir / f".upload-{uuid4().hex}.bak"
        try:
            upload_dir.mkdir(parents=True, exist_ok=True)
            if uploaded_path.exists():
                os.replace(uploaded_path, backup_path)
            uploaded_path.write_bytes(content)
        except OSError as error:
            try:
                if backup_path.exists():
                    os.replace(backup_path, uploaded_path)
            finally:
                with progress_lock:
                    progress["active"] = False
            raise HTTPException(status_code=500, detail="无法保存上传文件。") from error

        def restore_upload() -> None:
            if backup_path.exists():
                os.replace(backup_path, uploaded_path)
            else:
                uploaded_path.unlink(missing_ok=True)

        try:
            try:
                result = await run_in_threadpool(import_uploaded, selected, uploaded_path, name, ocr, True)
            except Exception:
                restore_upload()
                raise
            if result.get("errors"):
                restore_upload()
            else:
                backup_path.unlink(missing_ok=True)
            return result
        finally:
            with progress_lock:
                progress["active"] = False

    def import_uploaded(
        selected: Collection, path: Path, collection_name: str, ocr: bool,
        already_active: bool = False,
    ) -> dict[str, object]:
        if not already_active:
            with progress_lock:
                if progress["active"]:
                    raise HTTPException(status_code=409, detail="当前已有导入任务正在进行。")
                progress.update(
                    active=True, current=path.name, completed=0, total=1,
                    collection=collection_name, page=0, page_total=0,
                    searchable_pages=0, ocr_pages=0,
                )

        def update_progress(current: str, completed: int, total: int) -> None:
            with progress_lock:
                progress.update(current=current, completed=completed, total=total)

        def update_page_progress(current: str, page: int, total: int, searchable: int, ocr_pages: int) -> None:
            with progress_lock:
                progress.update(
                    current=current, page=page, page_total=total,
                    searchable_pages=searchable, ocr_pages=ocr_pages,
                )

        try:
            result = import_path(
                selected, path, update_progress, ocr=ocr,
                on_page_progress=update_page_progress,
            )
            result = imported_pdf_documents(selected, collection_name, path, result)
            nonlocal last_import
            with progress_lock:
                last_import = result
            return result
        except ValueError as error:
            raise HTTPException(status_code=400, detail=str(error)) from error
        finally:
            if not already_active:
                with progress_lock:
                    progress["active"] = False

    @app.post("/api/audio/import")
    def import_audio_recording(request: AudioImportRequest) -> dict[str, object]:
        with progress_lock:
            if progress["active"]:
                raise HTTPException(status_code=409, detail="已有导入任务正在进行。")
            progress.update(
                active=True, current="", completed=0, total=0,
                collection=request.collection, page=0, page_total=0,
                searchable_pages=0, ocr_pages=0,
            )

        def update_progress(current: str, completed: int, total: int) -> None:
            with progress_lock:
                progress.update(current=current, completed=completed, total=total)

        try:
            from rag_workbench.audio_ingest import import_audio

            result = import_audio(
                get_collection(request.collection),
                request.path,
                on_progress=update_progress,
                model_name=request.model_name,
            )
            with progress_lock:
                nonlocal last_import
                last_import = result
            return result
        except ValueError as error:
            raise HTTPException(status_code=400, detail=str(error)) from error
        finally:
            with progress_lock:
                progress["active"] = False

    @app.post("/api/tables")
    async def upload_table(request: Request, filename: str = Query(..., min_length=1)) -> dict[str, object]:
        from rag_workbench.table_answers import TableAnswerError, inspect_table

        suffix = Path(filename).suffix.lower()
        if suffix not in {".csv", ".xlsx"}:
            raise HTTPException(status_code=400, detail="请选择 CSV 或 XLSX 文件。")
        content = await request.body()
        if not content:
            raise HTTPException(status_code=400, detail="所选表格为空。")

        table_id = uuid4().hex
        table_directory.mkdir(parents=True, exist_ok=True)
        path = table_directory / f"{table_id}{suffix}"
        path.write_bytes(content)
        try:
            preview = inspect_table(path)
        except TableAnswerError as error:
            path.unlink(missing_ok=True)
            raise HTTPException(status_code=400, detail=str(error)) from error

        table = {"path": path, "filename": Path(filename).name}
        app.state.table_uploads[table_id] = table
        return {"table_id": table_id, "filename": table["filename"], **preview}

    @app.get("/api/tables/{table_id}/preview")
    def preview_table(table_id: str, sheet: str | None = None) -> dict[str, object]:
        from rag_workbench.table_answers import TableAnswerError, inspect_table

        table = get_table(table_id)
        try:
            preview = inspect_table(table["path"], sheet=sheet)
        except TableAnswerError as error:
            raise HTTPException(status_code=400, detail=str(error)) from error
        return {"table_id": table_id, "filename": table["filename"], **preview}

    @app.get("/api/tables/{table_id}/rows")
    def table_rows(
        table_id: str,
        sheet: str | None = None,
        offset: int = Query(default=0, ge=0),
        limit: int = Query(default=100, ge=1, le=500),
    ) -> dict[str, object]:
        from rag_workbench.table_answers import TableAnswerError, browse_table

        table = get_table(table_id)
        try:
            page = browse_table(table["path"], sheet=sheet, offset=offset, limit=limit)
        except TableAnswerError as error:
            raise HTTPException(status_code=400, detail=str(error)) from error
        columns = [column["name"] for column in page["columns"]]
        rows = []
        for row in page["rows"]:
            source_row = row["source_row"]
            base_url = f"/table-source/{quote(table_id, safe='')}/{source_row}"
            sheet_query = f"?sheet={quote(str(page.get('sheet') or ''), safe='')}" if page.get("sheet") else ""
            rows.append({
                **row,
                "source_url": f"{base_url}{sheet_query}",
                "cell_urls": {
                    name: f"{base_url}{sheet_query}{'&' if sheet_query else '?'}cell={quote(name, safe='')}"
                    for name in columns
                },
            })
        return {"table_id": table_id, "filename": table["filename"], **page, "rows": rows}

    @app.post("/api/tables/calculate")
    def calculate_table(request: TableCalculateRequest) -> dict[str, object]:
        from rag_workbench.table_answers import TableAnswerError, calculate_table as run_calculation

        table = get_table(request.table_id)
        result_id = uuid4().hex
        result_path = table_directory / "results" / f"{result_id}.csv"
        try:
            result = run_calculation(
                table["path"],
                sheet=request.sheet,
                operation=request.operation,
                metric=request.metric,
                group_by=request.group_by,
                filters=request.filters,
                out=result_path,
            )
        except TableAnswerError as error:
            raise HTTPException(status_code=400, detail=str(error)) from error

        referenced_cells = []
        for name in (request.group_by, request.metric):
            if name and name not in referenced_cells:
                referenced_cells.append(name)
        for clause in request.filters:
            column = clause.get("column")
            if isinstance(column, str) and column not in referenced_cells:
                referenced_cells.append(column)

        source_rows = result.get("source_rows", [])
        filename = table["filename"]
        sheet = result.get("sheet")
        linked_sources = []
        for source in source_rows:
            row_number = source["row"]
            source_url = f"/table-source/{quote(request.table_id, safe='')}/{row_number}"
            query = f"?sheet={quote(str(sheet), safe='')}" if sheet else ""
            cell_urls = {
                column: f"{source_url}{query}{'&' if query else '?'}cell={quote(column, safe='')}"
                for column in referenced_cells
            }
            linked_url = next(iter(cell_urls.values()), f"{source_url}{query}")
            linked_sources.append({
                **source,
                "id": f"{request.table_id}-{row_number}",
                "title": filename,
                "location": f"{sheet + ' · ' if sheet else ''}Row {row_number}",
                "url": linked_url,
                "cells": referenced_cells,
                "cell_urls": cell_urls,
                "excerpt": ", ".join(f"{name}: {value}" for name, value in source.get("values", {}).items()),
            })
        app.state.table_results[result_id] = {
            "csv_path": result.get("csv_path"),
            "table_id": request.table_id,
            "filename": filename,
            "sheet": sheet,
            "source_rows": {int(source["row"]): source for source in source_rows},
        }
        return {
            **{key: value for key, value in result.items() if key != "csv_path"},
            "result_id": result_id,
            "csv_url": f"/api/table-results/{result_id}.csv" if result.get("csv_path") else None,
            "source_rows": linked_sources,
        }

    @app.post("/api/tables/ask")
    def ask_table(request: TableAskRequest) -> dict[str, object]:
        from rag_workbench.table_answers import TableAnswerError, answer_table

        question = request.question.strip()
        if not question:
            raise HTTPException(status_code=400, detail="请输入表格问题。")
        if len(question) > 2000:
            raise HTTPException(status_code=400, detail="问题不能超过 2000 个字符。")
        table = get_table(request.table_id)
        result_id = uuid4().hex
        result_directory = table_directory / "results" / result_id
        try:
            result = answer_table(
                table["path"],
                question,
                sheet=request.sheet,
                column_mapping=request.column_mapping,
                out=result_directory,
            )
        except TableAnswerError as error:
            raise HTTPException(status_code=400, detail=str(error)) from error

        source_rows = result.get("source_rows", [])
        app.state.table_results[result_id] = {
            "csv_path": result.get("csv_path"),
            "table_id": request.table_id,
            "filename": table["filename"],
            "sheet": result.get("sheet"),
            "source_rows": {int(source["row"]): source for source in source_rows},
        }
        linked_sources = [
            {
                **source,
                "id": f"{request.table_id}-{source['row']}",
                "title": table["filename"],
                "location": f"Row {source['row']}",
                "url": f"/table-source/{result_id}/{source['row']}",
                "excerpt": ", ".join(f"{name}: {value}" for name, value in source.get("values", {}).items()),
            }
            for source in source_rows
        ]
        return {
            **{key: value for key, value in result.items() if key != "csv_path"},
            "result_id": result_id,
            "csv_url": f"/api/table-results/{result_id}.csv" if result.get("csv_path") else None,
            "source_rows": linked_sources,
        }

    @app.get("/api/table-results/{result_id}.csv")
    def download_table_result(result_id: str) -> FileResponse:
        result = app.state.table_results.get(result_id)
        if result is None or not result.get("csv_path"):
            raise HTTPException(status_code=404, detail="找不到表格结果。")
        path = Path(result["csv_path"])
        if not path.is_file():
            raise HTTPException(status_code=404, detail="找不到表格结果文件。")
        return FileResponse(path, media_type="text/csv", filename=f"table-answer-{result_id}.csv")

    @app.get("/table-source/{result_id}/{row_number}", response_class=HTMLResponse, include_in_schema=False)
    def table_source(
        result_id: str,
        row_number: int,
        sheet: str | None = None,
        cell: str | None = None,
    ) -> HTMLResponse:
        source_sheet = sheet
        result = app.state.table_results.get(result_id)
        source = result and result["source_rows"].get(row_number)
        filename = result.get("filename") if result else None
        if source is None:
            table = collection.table_record_by_id(result_id)
            if table is None:
                raise HTTPException(status_code=404, detail="找不到来源行。")
            from rag_workbench.table_answers import TableAnswerError, source_row

            try:
                source = source_row(table["path"], row_number, sheet=source_sheet)
            except TableAnswerError as error:
                raise HTTPException(status_code=404, detail=str(error)) from error
            filename = table["filename"]
        if source is None:
            raise HTTPException(status_code=404, detail="找不到来源行。")
        table_id = str((result or {}).get("table_id") or result_id)
        table_record = collection.table_record_by_id(table_id)
        if table_record is None:
            table_record = app.state.table_uploads.get(table_id)
        table_metadata = (table_record or {}).get("metadata") or {}
        provenance = []
        source_path = table_metadata.get("source_path")
        imported_at = (table_record or {}).get("imported_at")
        if source_path:
            provenance.append(f"<p>原始路径：{html.escape(str(source_path))}</p>")
        if imported_at:
            provenance.append(f"<p>导入时间：{html.escape(str(imported_at))}</p>")
        if table_record and table_record.get("collection"):
            file_url = (
                f"/api/collections/{quote(str(table_record['collection']), safe='')}"
                f"/tables/{quote(table_id, safe='')}/file"
            )
            provenance.append(
                f"<p><a href='{file_url}' target='_blank' rel='noreferrer'>打开原始文件</a></p>"
            )
        title = html.escape(str(filename))
        sheet_title = html.escape(str(source_sheet or (result or {}).get("sheet") or "CSV"))
        values = source.get("values", {})
        coordinates = {
            item["column"]: item["coordinate"]
            for item in source.get("cells", [])
            if isinstance(item, dict) and item.get("column") and item.get("coordinate")
        }
        cell_rows = []
        for index, (name, value) in enumerate(values.items()):
            selected = cell == name
            class_name = " class='source-cell-selected'" if selected else ""
            coordinate = html.escape(str(coordinates.get(name, "")))
            cell_rows.append(
                f"<tr id='cell-{index}'{class_name}><th>{html.escape(str(name))}</th>"
                f"<td>{html.escape('' if value is None else str(value))}</td>"
                f"<td><code>{coordinate}</code></td></tr>"
            )
        cells = "".join(cell_rows)
        selected_coordinate = coordinates.get(cell) if cell else None
        cell_detail = f" · Cell {html.escape(cell)}" if cell else ""
        if selected_coordinate:
            cell_detail += f" ({html.escape(str(selected_coordinate))})"
        return HTMLResponse(
            "<!doctype html><html lang='en'><meta charset='utf-8'><meta name='viewport' content='width=device-width'>"
            f"<title>Source row {row_number} · {title}</title>"
            "<style>body{font:15px system-ui,sans-serif;max-width:800px;margin:48px auto;padding:0 20px;color:#17241f}"
            "h1{font-size:24px}p{color:#68756c}table{width:100%;border-collapse:collapse;margin-top:22px}"
            "th,td{text-align:left;padding:10px;border:1px solid #dfe5df}th{width:30%;background:#f4f6f3}"
            "td code{color:#748177;font-size:12px}"
            ".source-cell-selected th,.source-cell-selected td{background:#fff1c8;border-color:#d49c25}</style>"
            f"<body><main><p>{title} · {sheet_title}</p><h1>Source row {row_number}{cell_detail}</h1>"
            f"<table><tbody>{cells}</tbody></table>{''.join(provenance)}</main></body></html>"
        )

    @app.get("/api/search")
    def search(
        q: str = Query(default="", max_length=500),
        name: str = Query(default="default", alias="collection"),
        file: str | None = None,
        file_type: str | None = None,
        modified_after: str | None = None,
        modified_before: str | None = None,
        document_tags: list[str] = Query(default_factory=list),
        document_ids: list[int] | None = Query(default=None),
    ) -> dict[str, object]:
        selected = get_collection(name)
        try:
            scope = resolve_document_scope(selected, document_ids)
        except ValueError as error:
            raise HTTPException(status_code=400, detail=str(error)) from error
        results = selected.search(
            q, file=file, file_type=file_type,
            modified_after=modified_after, modified_before=modified_before,
            tags=document_tags,
            document_ids=scope["document_ids"],
        )
        sources = sources_with_annotations(selected, [passage_json(item) for item in results])
        for source in sources:
            source_file = str(source.get("file") or "")
            posix_path = Path(source_file)
            windows_path = PureWindowsPath(source_file)
            if posix_path.is_absolute() or windows_path.is_absolute():
                source["file"] = windows_path.name if windows_path.is_absolute() else posix_path.name
        scope["matched_document_ids"] = list(dict.fromkeys(
            source["document_id"] for source in sources if source["document_id"] is not None
        ))
        scope["result_count"] = len(sources)
        return {"results": sources, "source_scope": scope}

    @app.get("/api/source-preview/{passage_id}")
    def source_preview(
        passage_id: int,
        name: str = Query(default="default", alias="collection"),
    ) -> dict[str, object]:
        selected = get_collection(name)
        hit = selected.passage(passage_id)
        if hit is None:
            raise HTTPException(status_code=404, detail="找不到该资料集中的索引段落。")
        if hit.document_id is None:
            raise HTTPException(status_code=404, detail="找不到该段落所属的资料。")

        passages = selected.document_passages(hit.document_id)
        hit_index = next((index for index, passage in enumerate(passages) if passage.id == hit.id), None)
        if hit_index is None:
            raise HTTPException(status_code=404, detail="该段落已不在当前索引中。")

        def passage_context(passage: Passage) -> dict[str, object]:
            return {
                "id": passage.id,
                "text": passage.content,
                "location": passage.location,
                "page": passage.page,
                "region": passage.region,
            }

        original_file = Path(hit.path)
        document_record = selected.document_record(hit.path)
        original_file_available = bool(
            document_record
            and document_record.get("id") == hit.document_id
            and document_record.get("path") == hit.path
            and original_file.is_file()
            and original_file.suffix.lower() in SUPPORTED_SUFFIXES
        )
        text_origin = "index"
        message = "原始资料不可取得；以下段落与上下文仅为索引快照，非原文。"
        preview_passages = passages

        if original_file_available and document_record is not None:
            checksum = hashlib.sha256()
            try:
                with original_file.open("rb") as source_stream:
                    for block in iter(lambda: source_stream.read(1024 * 1024), b""):
                        checksum.update(block)
            except OSError:
                original_file_available = False

            if original_file_available:
                is_pdf = original_file.suffix.lower() == ".pdf"
                checksum_matches = checksum.hexdigest() == document_record.get("checksum")
                ocr_enabled = False
                if is_pdf and not checksum_matches:
                    checksum.update(b"\0local-rag-tesseract-ocr-v1")
                    checksum_matches = checksum.hexdigest() == document_record.get("checksum")
                    ocr_enabled = checksum_matches

                if checksum_matches and not (is_pdf and document_record.get("ocr_pages", 0)):
                    try:
                        extracted, _ = _read_document(original_file, ocr=ocr_enabled)
                        extracted_matches = len(extracted) == len(passages) and all(
                            item[0] == passage.content
                            and item[1] == passage.location
                            and (item[2] if len(item) > 2 else None) == passage.page
                            and (item[3] if len(item) > 3 else None) == passage.region
                            for item, passage in zip(extracted, passages, strict=True)
                        )
                    except (OSError, ValueError, RuntimeError, ImportError, PdfReadError):
                        extracted_matches = False
                    if extracted_matches:
                        text_origin = "pdf_text" if is_pdf else "original"
                        preview_passages = [
                            Passage(
                                id=passage.id,
                                document=passage.document,
                                title=passage.title,
                                content=item[0],
                                location=item[1],
                                page=item[2] if len(item) > 2 else None,
                                region=item[3] if len(item) > 3 else None,
                            )
                            for item, passage in zip(extracted, passages, strict=True)
                        ]
                        message = (
                            "原始资料校验成功；以下内容从文件重新读取，并与检索索引逐段核对。"
                            if not is_pdf
                            else "PDF 未变更；以下内容从 PDF 文本层重新提取并与索引逐段核对，不代表扫描页的视觉原文。"
                        )
                elif is_pdf and document_record.get("ocr_pages", 0):
                    text_origin = "ocr_index"
                    message = "以下是 PDF 扫描页的 OCR 识别与索引文本，不是视觉原文；可按页码查看 PDF 页面。"
                if text_origin == "index":
                    message = "原始资料文件已变更或无法与索引逐段对应；以下内容仅为索引快照，非原文。"
            else:
                message = "原始资料文件不可读取；以下内容仅为索引快照，非原文。"

        visible_hit = next(item for item in preview_passages if item.id == hit.id)
        visible_index = next(index for index, item in enumerate(preview_passages) if item.id == hit.id)
        return {
            "text_origin": text_origin,
            "original_file_available": original_file_available,
            "source_verified": text_origin in {"original", "pdf_text"},
            "message": message,
            "collection": selected.collection_name,
            "source": {
                "document_id": hit.document_id,
                "title": hit.title,
                "filename": original_file.name,
                "file_type": hit.file_type,
            },
            "hit": passage_context(visible_hit),
            "previous": passage_context(preview_passages[visible_index - 1]) if visible_index > 0 else None,
            "next": passage_context(preview_passages[visible_index + 1])
            if visible_index + 1 < len(preview_passages) else None,
        }

    @app.post("/api/ask")
    def ask(request: AskRequest) -> dict[str, object]:
        question = request.question.strip()
        if not question:
            raise HTTPException(status_code=400, detail="请输入问题。")
        if len(question) > 2000:
            raise HTTPException(status_code=400, detail="问题过长。")
        selected = get_collection(request.collection)
        try:
            scope = resolve_document_scope(selected, request.document_ids)
            selection = verify_selection(
                selected,
                request.selected_text,
                request.selected_passage_id,
                request.selected_start_offset,
                request.selected_end_offset,
            )
            if selection and request.document_tags:
                selected_tags = {tag.casefold() for tag in selected.passage_tags(selection[0].id)}
                requested_tags = {tag.strip().casefold() for tag in request.document_tags if tag.strip()}
                if not selected_tags.intersection(requested_tags):
                    raise HTTPException(
                        status_code=400,
                        detail="所选原文不属于当前标签筛选范围，请调整标签或重新选择原文。",
                    )
            if selection:
                result = answer_selection(
                    selected,
                    question,
                    selection,
                    start_offset=request.selected_start_offset,
                    end_offset=request.selected_end_offset,
                    history=[turn.model_dump() for turn in request.history],
                    file=request.file,
                    file_type=request.file_type,
                    modified_after=request.modified_after,
                    modified_before=request.modified_before,
                    document_tags=request.document_tags,
                    document_ids=scope["document_ids"],
                )
            else:
                if request.selected_start_offset is not None or request.selected_end_offset is not None:
                    raise HTTPException(status_code=400, detail="原文选区位置无效，请重新选择。")
                result = answer_question(
                    selected, question, file=request.file, file_type=request.file_type,
                    modified_after=request.modified_after, modified_before=request.modified_before,
                    document_tags=request.document_tags,
                    document_ids=scope["document_ids"],
                    history=[turn.model_dump() for turn in request.history],
                )
        except ValueError as error:
            raise HTTPException(status_code=400, detail=str(error)) from error
        result["sources"] = sources_with_annotations(selected, result["sources"])
        scope["matched_document_ids"] = list(dict.fromkeys(
            source["document_id"] for source in result["sources"] if source["document_id"] is not None
        ))
        scope["result_count"] = len(result["sources"])
        result["source_scope"] = scope
        return result

    @app.post("/api/knowledge-base-compare")
    def compare_knowledge_base_answers(request: KnowledgeBaseCompareRequest) -> dict[str, object]:
        try:
            result = compare_knowledge_bases(
                collection, request.question, request.collections,
                file=request.file, file_type=request.file_type,
                modified_after=request.modified_after, modified_before=request.modified_before,
            )
            for answer in result["results"]:
                selected = get_collection(answer["collection"])
                answer["sources"] = sources_with_annotations(selected, answer["sources"])
            return result
        except ValueError as error:
            raise HTTPException(status_code=400, detail=str(error)) from error

    def verified_answer_export(
        payload: AnswerExportRequest, http_request: Request, *, for_share: bool = False
    ) -> tuple[Collection, dict[str, object], str]:
        selected = get_collection(payload.collection)
        sources: list[dict[str, object]] = []
        for source in payload.sources:
            passage_id = source.get("id")
            if isinstance(passage_id, bool) or not isinstance(passage_id, int):
                raise HTTPException(status_code=400, detail="回答出处无效，请重新提问后导出。")
            passage = selected.passage(passage_id)
            if passage is None:
                raise HTTPException(status_code=400, detail="回答出处不属于当前知识库空间，请重新提问后导出。")
            verified_source = passage_json(passage)
            citation_number = source.get("citation_number")
            if citation_number is not None:
                if (
                    isinstance(citation_number, bool)
                    or not isinstance(citation_number, int)
                    or citation_number < 1
                ):
                    raise HTTPException(status_code=400, detail="回答引用编号无效，请重新提问后导出。")
                verified_source["citation_number"] = citation_number
            content_sha256 = source.get("content_sha256")
            current_hash = hashlib.sha256(passage.content.encode("utf-8")).hexdigest()
            if content_sha256 is not None:
                if content_sha256 != current_hash:
                    raise HTTPException(status_code=400, detail="回答出处已过期，请重新提问后导出。")
            else:
                # 兼容旧答案 JSON，并拒绝能从其原始来源信息识别出的陈旧出处。
                identity_fields = ("title", "file", "location", "excerpt", "modified_at")
                if any(
                    key in source and source[key] != verified_source.get(key)
                    for key in identity_fields
                ):
                    raise HTTPException(status_code=400, detail="回答出处已过期，请重新提问后导出。")
            verified_source["excerpt"] = passage.content
            verified_source["content_sha256"] = current_hash
            if not str(verified_source["url"]).partition("?")[2]:
                verified_source["url"] = f"{verified_source['url']}?collection={quote(payload.collection)}"
            if for_share:
                verified_source["url"] = f"{verified_source['url']}&content_sha256={current_hash}"
            sources.append(verified_source)
        return selected, {
            "question": payload.question,
            "collection": selected.collection_name,
            "answer": payload.answer,
            "mode": payload.mode,
            "sources": sources,
        }, str(http_request.base_url)

    @app.post("/api/answer-preview")
    def preview_answer(payload: AnswerExportRequest, http_request: Request) -> dict[str, str]:
        _selected, session, base_url = verified_answer_export(payload, http_request)
        try:
            markdown = render_answer_markdown(session, base_url=base_url)
        except ValueError as error:
            raise HTTPException(status_code=400, detail=str(error)) from error
        return {"markdown": markdown}

    @app.post("/api/answer-export")
    def export_answer(payload: AnswerExportRequest, http_request: Request) -> Response:
        selected, session, base_url = verified_answer_export(payload, http_request)
        try:
            markdown = render_answer_markdown(session, base_url=base_url)
        except ValueError as error:
            raise HTTPException(status_code=400, detail=str(error)) from error
        return Response(
            content=markdown,
            media_type="text/markdown",
            headers={"Content-Disposition": 'attachment; filename="answer-note.md"'},
        )

    @app.post("/api/citations-preview")
    def preview_citations(payload: AnswerExportRequest, http_request: Request) -> dict[str, str]:
        _selected, session, base_url = verified_answer_export(payload, http_request)
        try:
            markdown = render_citation_list_markdown(session, base_url=base_url)
        except ValueError as error:
            raise HTTPException(status_code=400, detail=str(error)) from error
        return {"markdown": markdown}

    @app.post("/api/citations-export")
    def export_citations(payload: AnswerExportRequest, http_request: Request) -> Response:
        _selected, session, base_url = verified_answer_export(payload, http_request)
        try:
            markdown = render_citation_list_markdown(session, base_url=base_url)
        except ValueError as error:
            raise HTTPException(status_code=400, detail=str(error)) from error
        return Response(
            content=markdown,
            media_type="text/markdown",
            headers={"Content-Disposition": 'attachment; filename="citation-list.md"'},
        )

    @app.post("/api/source-pack-export")
    def export_source_pack(payload: AnswerExportRequest, http_request: Request) -> Response:
        if not payload.sources:
            raise HTTPException(status_code=400, detail="请至少选择一条引用后再导出资料包。")
        _selected, session, base_url = verified_answer_export(payload, http_request)
        try:
            markdown = render_source_pack_markdown(session, base_url=base_url)
        except ValueError as error:
            raise HTTPException(status_code=400, detail=str(error)) from error
        return Response(
            content=markdown,
            media_type="text/markdown",
            headers={"Content-Disposition": 'attachment; filename="source-pack.md"'},
        )

    @app.post("/api/answer-export.docx")
    def export_answer_docx(payload: AnswerExportRequest, http_request: Request) -> Response:
        from rag_workbench.answer_doc_export import render_answer_docx

        _selected, session, base_url = verified_answer_export(payload, http_request)
        try:
            document = render_answer_docx(session, base_url=base_url)
        except ValueError as error:
            raise HTTPException(status_code=400, detail=str(error)) from error
        return Response(
            content=document,
            media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            headers={"Content-Disposition": 'attachment; filename="answer.docx"'},
        )

    def answer_share_response(share: dict[str, object], http_request: Request) -> dict[str, object]:
        token = str(share["token"])
        base_url = str(http_request.base_url).rstrip("/")
        return {
            **share,
            "url": f"{base_url}/s/{quote(token, safe='')}",
            "download_url": f"{base_url}/s/{quote(token, safe='')}/download",
        }

    def matching_answer_share(
        selected: Collection,
        session: dict[str, object],
        source_fields: tuple[str, ...] = (
            "id", "citation_number", "title", "location", "excerpt", "page", "region"
        ),
    ) -> dict[str, object] | None:
        from rag_workbench.answer_share import list_shares

        def source_identity(source: dict[str, object]) -> tuple[object, ...]:
            return tuple(source.get(field) for field in source_fields)

        expected_sources = [
            source_identity(source)
            for source in session["sources"]
        ]
        for share in list_shares(selected):
            if share.get("revoked_at"):
                continue
            if (
                share.get("question") == session["question"]
                and share.get("answer") == session["answer"]
                and share.get("mode") == session["mode"]
                and [source_identity(source) for source in share["sources"]]
                == expected_sources
                and all(
                    "content_sha256" not in source
                    or source["content_sha256"] == published_source.get("content_sha256")
                    for source, published_source in zip(session["sources"], share["sources"])
                )
            ):
                return share
        return None

    @app.post("/api/answer-shares/preview")
    def preview_answer_share(
        payload: AnswerExportRequest, http_request: Request
    ) -> dict[str, str]:
        from rag_workbench.answer_share import render_share_html

        _selected, session, base_url = verified_answer_export(payload, http_request, for_share=True)
        try:
            page = render_share_html(session, base_url=base_url, preview=True)
        except ValueError as error:
            raise HTTPException(status_code=400, detail=str(error)) from error
        return {"html": page}

    @app.post("/api/answer-shares/status")
    def answer_share_status(
        payload: AnswerExportRequest, http_request: Request
    ) -> dict[str, object]:
        selected = get_collection(payload.collection)
        share = matching_answer_share(
            selected,
            payload.model_dump(),
            source_fields=("id", "citation_number", "title", "location"),
        )
        return {"share": answer_share_response(share, http_request) if share else None}

    @app.post("/api/answer-shares")
    def create_answer_share(
        payload: AnswerExportRequest, http_request: Request
    ) -> dict[str, object]:
        from rag_workbench.answer_share import create_share

        selected, session, base_url = verified_answer_export(payload, http_request, for_share=True)
        share = matching_answer_share(selected, session)
        if share is None:
            try:
                share = create_share(selected, session, base_url=base_url)
            except ValueError as error:
                raise HTTPException(status_code=400, detail=str(error)) from error
        return {"share": answer_share_response(share, http_request)}

    def answer_share_html(token: str) -> str:
        from rag_workbench.answer_share import get_share, render_share_html

        share = get_share(collection, token)
        if share is None:
            raise HTTPException(status_code=404, detail="分享页面不存在或已撤销。")
        session = {key: share[key] for key in ("question", "collection", "answer", "mode", "sources")}
        try:
            return render_share_html(session)
        except ValueError as error:
            raise HTTPException(status_code=500, detail="分享页面无法生成。") from error

    @app.get("/s/{token}", response_class=HTMLResponse, include_in_schema=False)
    def open_answer_share(token: str) -> HTMLResponse:
        return HTMLResponse(answer_share_html(token), headers={"Cache-Control": "no-store"})

    @app.get("/s/{token}/download", include_in_schema=False)
    def download_answer_share(token: str) -> Response:
        return Response(
            content=answer_share_html(token),
            media_type="text/html",
            headers={
                "Content-Disposition": f'attachment; filename="answer-share-{token}.html"',
                "Cache-Control": "no-store",
            },
        )

    @app.delete("/api/answer-shares/{token}")
    def revoke_answer_share(
        token: str,
        name: str = Query(default="default", alias="collection"),
    ) -> dict[str, str]:
        from rag_workbench.answer_share import revoke_share

        selected = get_collection(name)
        if not revoke_share(selected, token):
            raise HTTPException(status_code=404, detail="找不到此分享页面。")
        return {"deleted": token}

    @app.get("/api/answer-bookmarks")
    def answer_bookmarks(
        name: str = Query(default="default", alias="collection"),
        topic: str | None = Query(default=None, max_length=200),
        query: str | None = Query(default=None, max_length=500),
    ) -> dict[str, object]:
        selected = get_collection(name)
        all_bookmarks = list_bookmarks(selected)
        topics = sorted(
            {str(bookmark["topic"]) for bookmark in all_bookmarks if bookmark["topic"]},
            key=str.casefold,
        )
        matching_bookmarks = search_bookmarks(
            selected, query or "", bookmarks=all_bookmarks
        )
        selected_topic = topic.strip() if topic is not None else ""
        bookmarks = (
            [bookmark for bookmark in matching_bookmarks if bookmark["topic"] == selected_topic]
            if selected_topic
            else matching_bookmarks
        )
        return {
            "collection": selected.collection_name,
            "bookmarks": bookmarks,
            "topics": topics,
        }

    @app.get("/api/chat-pins")
    def chat_pins(
        name: str = Query(default="default", alias="collection"),
    ) -> dict[str, object]:
        selected = get_collection(name)
        return {"collection": selected.collection_name, "pins": list_pins(selected)}

    @app.post("/api/chat-pins")
    def create_chat_pin(payload: ChatPinCreateRequest) -> dict[str, object]:
        selected = get_collection(payload.collection)
        sources = verified_answer_sources(selected, payload.sources)
        try:
            pin = create_pin(
                selected,
                payload.question,
                payload.answer,
                sources,
                mode=payload.mode,
            )
        except ValueError as error:
            raise HTTPException(status_code=400, detail=str(error)) from error
        return {"pin": pin}

    @app.delete("/api/chat-pins/{pin_id}")
    def remove_chat_pin(
        pin_id: int,
        name: str = Query(default="default", alias="collection"),
    ) -> dict[str, int]:
        selected = get_collection(name)
        if not delete_pin(selected, pin_id):
            raise HTTPException(status_code=404, detail="找不到此收藏问答。")
        return {"deleted": pin_id}

    @app.post("/api/answer-bookmarks")
    def create_answer_bookmark(payload: AnswerBookmarkCreateRequest) -> dict[str, object]:
        selected = get_collection(payload.collection)
        sources = verified_answer_sources(selected, payload.sources)
        try:
            bookmark = create_bookmark(
                selected,
                payload.question,
                payload.answer,
                sources,
                mode=payload.mode,
                topic=payload.topic,
                note=payload.note,
            )
        except ValueError as error:
            raise HTTPException(status_code=400, detail=str(error)) from error
        return {"bookmark": bookmark}

    @app.get("/api/answer-bookmarks/{bookmark_id}")
    def answer_bookmark(
        bookmark_id: int,
        name: str = Query(default="default", alias="collection"),
    ) -> dict[str, object]:
        selected = get_collection(name)
        bookmark = get_bookmark(selected, bookmark_id)
        if bookmark is None:
            raise HTTPException(status_code=404, detail="找不到此问答笔记。")
        return {"bookmark": bookmark}

    @app.patch("/api/answer-bookmarks/{bookmark_id}")
    def edit_answer_bookmark(
        bookmark_id: int,
        payload: AnswerBookmarkUpdateRequest,
        name: str = Query(default="default", alias="collection"),
    ) -> dict[str, object]:
        selected = get_collection(name)
        bookmark = update_bookmark(
            selected, bookmark_id, topic=payload.topic, note=payload.note
        )
        if bookmark is None:
            raise HTTPException(status_code=404, detail="找不到此问答笔记。")
        return {"bookmark": bookmark}

    @app.delete("/api/answer-bookmarks/{bookmark_id}")
    def remove_answer_bookmark(
        bookmark_id: int,
        name: str = Query(default="default", alias="collection"),
    ) -> dict[str, int]:
        selected = get_collection(name)
        if not delete_bookmark(selected, bookmark_id):
            raise HTTPException(status_code=404, detail="找不到此问答笔记。")
        return {"deleted": bookmark_id}

    @app.get("/api/answer-bookmarks/{bookmark_id}/export")
    def export_answer_bookmark(
        bookmark_id: int,
        http_request: Request,
        name: str = Query(default="default", alias="collection"),
    ) -> Response:
        selected = get_collection(name)
        bookmark = get_bookmark(selected, bookmark_id)
        if bookmark is None:
            raise HTTPException(status_code=404, detail="找不到此问答笔记。")
        for source in bookmark["sources"]:
            source_type = str(source.get("file_type") or "").lower().lstrip(".")
            route = "audio" if source_type in {"wav", "mp3", "m4a", "flac", "ogg"} else "source"
            source["url"] = f"/{route}/{source['id']}"
            if selected.collection_name != "default":
                source["url"] += f"?collection={quote(selected.collection_name, safe='')}"
        markdown = render_bookmark_markdown(
            bookmark, base_url=str(http_request.base_url)
        )
        filename = quote(f"问答笔记-{bookmark_id}.md", safe="")
        return Response(
            content=markdown,
            media_type="text/markdown",
            headers={
                "Content-Disposition": (
                    f'attachment; filename="answer-bookmark-{bookmark_id}.md"; '
                    f"filename*=UTF-8''{filename}"
                )
            },
        )

    @app.get("/api/answer-notes")
    def answer_notes(
        name: str = Query(default="default", alias="collection"),
        query: str | None = Query(default=None, max_length=500),
    ) -> dict[str, object]:
        selected = get_collection(name)
        notes = [
            answer_note_with_source_links(selected, note)
            for note in list_notes(selected, query or "")
        ]
        return {"collection": selected.collection_name, "notes": notes}

    @app.post("/api/answer-notes")
    def save_answer_note(payload: AnswerNoteCreateRequest) -> dict[str, object]:
        selected = get_collection(payload.collection)
        verified_sources = verified_answer_sources(selected, payload.sources)
        snapshots = []
        for index, (requested, verified) in enumerate(
            zip(payload.sources, verified_sources, strict=True), start=1
        ):
            citation_index = requested.get(
                "citation_index", requested.get("citation_number", index)
            )
            if (
                isinstance(citation_index, bool)
                or not isinstance(citation_index, int)
                or citation_index < 1
            ):
                raise HTTPException(status_code=400, detail="引用编号无效，请重新选择引用。")
            verified["citation_index"] = citation_index
            verified["content_sha256"] = hashlib.sha256(
                str(verified["excerpt"]).encode("utf-8")
            ).hexdigest()
            selected_excerpt = requested.get("selected_excerpt")
            if selected_excerpt is not None:
                if not isinstance(selected_excerpt, str):
                    raise HTTPException(status_code=400, detail="选中的引用片段格式无效。")
                verified["selected_excerpt"] = selected_excerpt
            snapshots.append(verified)
        try:
            note = create_note(
                selected,
                payload.question,
                payload.answer,
                snapshots,
                title=payload.title,
                mode=payload.mode,
            )
        except ValueError as error:
            raise HTTPException(status_code=400, detail=str(error)) from error
        return {"note": answer_note_with_source_links(selected, note)}

    @app.get("/api/answer-notes/{note_id}")
    def answer_note(
        note_id: int,
        name: str = Query(default="default", alias="collection"),
    ) -> dict[str, object]:
        selected = get_collection(name)
        note = get_note(selected, note_id)
        if note is None:
            raise HTTPException(status_code=404, detail="找不到这条问答笔记。")
        return {"note": answer_note_with_source_links(selected, note)}

    @app.patch("/api/answer-notes/{note_id}")
    def edit_answer_note(
        note_id: int,
        payload: AnswerNoteUpdateRequest,
        name: str = Query(default="default", alias="collection"),
    ) -> dict[str, object]:
        selected = get_collection(name)
        try:
            note = update_note(selected, note_id, title=payload.title)
        except ValueError as error:
            raise HTTPException(status_code=400, detail=str(error)) from error
        if note is None:
            raise HTTPException(status_code=404, detail="找不到这条问答笔记。")
        return {"note": answer_note_with_source_links(selected, note)}

    @app.delete("/api/answer-notes/{note_id}")
    def remove_answer_note(
        note_id: int,
        name: str = Query(default="default", alias="collection"),
    ) -> dict[str, int]:
        selected = get_collection(name)
        if not delete_note(selected, note_id):
            raise HTTPException(status_code=404, detail="找不到这条问答笔记。")
        return {"deleted": note_id}

    @app.get("/api/answer-notes/{note_id}/export")
    def export_answer_note(
        note_id: int,
        http_request: Request,
        name: str = Query(default="default", alias="collection"),
    ) -> Response:
        selected = get_collection(name)
        note = get_note(selected, note_id)
        if note is None:
            raise HTTPException(status_code=404, detail="找不到这条问答笔记。")
        note = answer_note_with_source_links(selected, note)
        markdown = render_note_markdown(note, base_url=str(http_request.base_url))
        filename = quote(f"知识笔记-{note_id}.md", safe="")
        return Response(
            content=markdown,
            media_type="text/markdown",
            headers={
                "Content-Disposition": (
                    f'attachment; filename="answer-note-{note_id}.md"; '
                    f"filename*=UTF-8''{filename}"
                )
            },
        )

    @app.post("/api/faq/build")
    def build_faq(request: FaqBuildRequest) -> dict[str, object]:
        questions = [question.strip() for question in request.questions if question.strip()]
        if not questions:
            raise HTTPException(status_code=400, detail="请至少输入一个问题。")
        if any(len(question) > 2000 for question in questions):
            raise HTTPException(status_code=400, detail="问题过长。")
        from .faq import build_faq as build_collection_faq

        selected = get_collection(request.collection)
        try:
            return build_collection_faq(selected, questions, request.documents)
        except ValueError as error:
            raise HTTPException(status_code=400, detail=str(error)) from error

    @app.post("/api/faq/export")
    def export_faq(request: FaqExportRequest) -> dict[str, object]:
        from .faq import faq_html, faq_markdown

        if request.format == "html":
            return {
                "content": faq_html(request.items, request.collection),
                "filename": "faq.html",
                "content_type": "text/html;charset=utf-8",
            }
        if request.format in {"md", "markdown"}:
            return {
                "content": faq_markdown(request.items, request.collection),
                "filename": "faq.md",
                "content_type": "text/markdown;charset=utf-8",
            }
        raise HTTPException(status_code=400, detail="格式必须是 html 或 markdown。")

    @app.get("/api/glossaries")
    def glossaries(name: str = Query(default="default", alias="collection")) -> dict[str, object]:
        from rag_workbench.glossaries import list_glossaries

        return {"glossaries": list_glossaries(get_collection(name))}

    @app.post("/api/glossaries/candidates")
    def glossary_candidates(request: GlossaryCandidatesRequest) -> dict[str, object]:
        from rag_workbench.glossaries import extract_candidates

        try:
            candidates = extract_candidates(get_collection(request.collection), request.documents)
        except ValueError as error:
            raise HTTPException(status_code=400, detail=str(error)) from error
        return {"candidates": candidates}

    @app.post("/api/glossaries")
    def create_glossary_route(request: GlossaryCreateRequest) -> dict[str, object]:
        from rag_workbench.glossaries import create_glossary

        try:
            return create_glossary(get_collection(request.collection), request.title, request.entries)
        except ValueError as error:
            raise HTTPException(status_code=400, detail=str(error)) from error

    @app.get("/api/glossaries/{glossary_id}")
    def get_glossary_route(
        glossary_id: str,
        name: str = Query(default="default", alias="collection"),
    ) -> dict[str, object]:
        from rag_workbench.glossaries import get_glossary

        glossary = get_glossary(get_collection(name), glossary_id)
        if glossary is None:
            raise HTTPException(status_code=404, detail="找不到术语表。")
        return glossary

    @app.get("/api/glossaries/{glossary_id}/entries")
    def search_glossary_entries(
        glossary_id: str,
        query: str = Query(default=""),
        name: str = Query(default="default", alias="collection"),
    ) -> dict[str, object]:
        from rag_workbench.glossaries import get_glossary, search_entries

        glossary = get_glossary(get_collection(name), glossary_id)
        if glossary is None:
            raise HTTPException(status_code=404, detail="找不到术语表。")
        return {"entries": search_entries(glossary, query)}

    @app.patch("/api/glossaries/{glossary_id}/entries/{entry_id}")
    def update_glossary_entry(
        glossary_id: str, entry_id: str, request: GlossaryEntryUpdateRequest
    ) -> dict[str, object]:
        from rag_workbench.glossaries import update_entry

        fields = request.model_dump(exclude={"collection"}, exclude_unset=True)
        try:
            return update_entry(get_collection(request.collection), glossary_id, entry_id, fields)
        except ValueError as error:
            raise HTTPException(status_code=400, detail=str(error)) from error

    @app.post("/api/glossaries/{glossary_id}/entries")
    def add_glossary_entry(glossary_id: str, request: GlossaryEntryRequest) -> dict[str, object]:
        from rag_workbench.glossaries import add_entry

        try:
            entry = request.model_dump(exclude={"collection"})
            return add_entry(get_collection(request.collection), glossary_id, entry)
        except ValueError as error:
            raise HTTPException(status_code=400, detail=str(error)) from error

    @app.post("/api/glossaries/{glossary_id}/merge")
    def merge_glossary_entries(glossary_id: str, request: GlossaryMergeRequest) -> dict[str, object]:
        from rag_workbench.glossaries import merge_entries

        try:
            return merge_entries(
                get_collection(request.collection), glossary_id, request.target_id, request.source_ids
            )
        except ValueError as error:
            raise HTTPException(status_code=400, detail=str(error)) from error

    @app.get("/api/glossaries/{glossary_id}/export")
    def export_glossary(
        glossary_id: str,
        format: str = Query(default="markdown"),
        name: str = Query(default="default", alias="collection"),
    ) -> Response:
        from rag_workbench.glossaries import export_csv, export_markdown, get_glossary

        glossary = get_glossary(get_collection(name), glossary_id)
        if glossary is None:
            raise HTTPException(status_code=404, detail="找不到术语表。")
        title = str(glossary.get("title") or "术语表")
        if format in {"md", "markdown"}:
            content = export_markdown(glossary)
            extension = "md"
            media_type = "text/markdown; charset=utf-8"
        elif format == "csv":
            content = "\ufeff" + export_csv(glossary)
            extension = "csv"
            media_type = "text/csv; charset=utf-8"
        else:
            raise HTTPException(status_code=400, detail="格式必须是 markdown 或 csv。")
        filename = quote(f"{title}.{extension}", safe="")
        return Response(
            content=content,
            media_type=media_type,
            headers={"Content-Disposition": f'attachment; filename="glossary.{extension}"; filename*=UTF-8\'\'{filename}'},
        )

    @app.get("/api/faq-books")
    def faq_books(name: str = Query(default="default", alias="collection")) -> dict[str, object]:
        from rag_workbench.faq_books import list_books

        return {"books": list_books(get_collection(name))}

    @app.post("/api/faq-books")
    def create_faq_book(request: FaqBookRequest) -> dict[str, object]:
        from rag_workbench.faq_books import create_book

        try:
            return create_book(get_collection(request.collection), request.title)
        except ValueError as error:
            raise HTTPException(status_code=400, detail=str(error)) from error

    @app.get("/api/faq-books/{book_id}")
    def get_faq_book(
        book_id: str,
        name: str = Query(default="default", alias="collection"),
    ) -> dict[str, object]:
        from rag_workbench.faq_books import get_book

        try:
            book = get_book(get_collection(name), book_id)
        except ValueError as error:
            raise HTTPException(status_code=404, detail=str(error)) from error
        if book is None:
            raise HTTPException(status_code=404, detail="找不到 FAQ 文集。")
        return book

    @app.patch("/api/faq-books/{book_id}")
    def rename_faq_book(book_id: str, request: FaqBookRequest) -> dict[str, object]:
        from rag_workbench.faq_books import update_book

        try:
            book = update_book(get_collection(request.collection), book_id, request.title)
        except ValueError as error:
            raise HTTPException(status_code=400, detail=str(error)) from error
        if book is None:
            raise HTTPException(status_code=404, detail="找不到 FAQ 文集。")
        return book

    @app.delete("/api/faq-books/{book_id}")
    def remove_faq_book(
        book_id: str,
        name: str = Query(default="default", alias="collection"),
    ) -> dict[str, object]:
        from rag_workbench.faq_books import delete_book

        if not delete_book(get_collection(name), book_id):
            raise HTTPException(status_code=404, detail="找不到 FAQ 文集。")
        return {"deleted": book_id}

    @app.post("/api/faq-books/{book_id}/items")
    def add_faq_book_item(book_id: str, request: FaqBookItemRequest) -> dict[str, object]:
        from rag_workbench.faq_books import add_item

        try:
            book = add_item(
                get_collection(request.collection), book_id, request.question,
                request.answer, request.sources,
            )
        except ValueError as error:
            raise HTTPException(status_code=400, detail=str(error)) from error
        if book is None:
            raise HTTPException(status_code=404, detail="找不到 FAQ 文集。")
        return book

    @app.patch("/api/faq-books/{book_id}/items/{item_id}")
    def edit_faq_book_item(
        book_id: str, item_id: str, request: FaqBookItemUpdateRequest
    ) -> dict[str, object]:
        from rag_workbench.faq_books import update_item

        try:
            book = update_item(
                get_collection(request.collection), book_id, item_id,
                request.question, request.answer,
            )
        except ValueError as error:
            raise HTTPException(status_code=400, detail=str(error)) from error
        if book is None:
            raise HTTPException(status_code=404, detail="找不到 FAQ 文集条目。")
        return book

    @app.put("/api/faq-books/{book_id}/order")
    def reorder_faq_book_items(book_id: str, request: FaqBookOrderRequest) -> dict[str, object]:
        from rag_workbench.faq_books import reorder_items

        try:
            book = reorder_items(get_collection(request.collection), book_id, request.item_ids)
        except ValueError as error:
            raise HTTPException(status_code=400, detail=str(error)) from error
        if book is None:
            raise HTTPException(status_code=404, detail="找不到 FAQ 文集。")
        return book

    @app.delete("/api/faq-books/{book_id}/items/{item_id}")
    def remove_faq_book_item(
        book_id: str,
        item_id: str,
        name: str = Query(default="default", alias="collection"),
    ) -> dict[str, object]:
        from rag_workbench.faq_books import delete_item

        try:
            book = delete_item(get_collection(name), book_id, item_id)
        except ValueError as error:
            raise HTTPException(status_code=404, detail=str(error)) from error
        if book is None:
            raise HTTPException(status_code=404, detail="找不到 FAQ 文集条目。")
        return book

    @app.get("/api/faq-books/{book_id}/export")
    def export_faq_book(
        book_id: str,
        format: str = Query(default="markdown"),
        name: str = Query(default="default", alias="collection"),
    ) -> Response:
        from rag_workbench.faq_books import export_book, get_book

        try:
            book = get_book(get_collection(name), book_id)
        except ValueError as error:
            raise HTTPException(status_code=404, detail=str(error)) from error
        if book is None:
            raise HTTPException(status_code=404, detail="找不到 FAQ 文集。")
        try:
            content, filename, content_type = export_book(book, format)
        except ValueError as error:
            raise HTTPException(status_code=400, detail=str(error)) from error
        extension = "html" if format in {"html", "网页"} else "md"
        safe_filename = f"faq-book.{extension}"
        return Response(
            content=content,
            media_type=content_type,
            headers={
                "Content-Disposition": (
                    f'attachment; filename="{safe_filename}"; '
                    f"filename*=UTF-8''{quote(filename, safe='')}"
                )
            },
        )

    @app.get("/api/study-cards")
    def study_card_decks(name: str = Query(default="default", alias="collection")) -> dict[str, object]:
        from rag_workbench.study_cards import list_decks

        return {"decks": list_decks(get_collection(name))}

    @app.post("/api/study-cards")
    def create_study_card_deck(request: StudyCardsRequest) -> dict[str, object]:
        from rag_workbench.study_cards import create_deck, create_deck_from_passages

        try:
            if request.passages:
                if request.documents:
                    raise HTTPException(status_code=400, detail="请只选择文档或引用片段中的一种来源。")
                return create_deck_from_passages(
                    get_collection(request.collection),
                    request.topic,
                    request.passages,
                    count=request.count,
                )
            if not request.documents:
                raise HTTPException(status_code=400, detail="请选择至少一份文档或一个引用片段。")
            return create_deck(
                get_collection(request.collection),
                request.topic,
                request.documents,
                count=request.count,
            )
        except ValueError as error:
            raise HTTPException(status_code=400, detail=str(error)) from error
        except RuntimeError as error:
            raise HTTPException(status_code=502, detail=str(error)) from error

    @app.get("/api/study-cards/{deck_id}")
    def read_study_card_deck(
        deck_id: str, name: str = Query(default="default", alias="collection")
    ) -> dict[str, object]:
        from rag_workbench.study_cards import get_deck

        deck = get_deck(get_collection(name), deck_id)
        if deck is None:
            raise HTTPException(status_code=404, detail="找不到学习卡组。")
        return deck

    @app.put("/api/study-cards/{deck_id}/cards/{card_id}")
    def save_study_card(
        deck_id: str,
        card_id: str,
        request: StudyCardUpdateRequest,
        name: str = Query(default="default", alias="collection"),
    ) -> dict[str, object]:
        from rag_workbench.study_cards import update_card

        try:
            deck = update_card(
                get_collection(name),
                deck_id,
                card_id,
                question=request.question,
                answer=request.answer,
                status=request.status,
            )
        except ValueError as error:
            raise HTTPException(status_code=400, detail=str(error)) from error
        if deck is None:
            raise HTTPException(status_code=404, detail="找不到学习卡片。")
        return deck

    @app.delete("/api/study-cards/{deck_id}/cards/{card_id}")
    def remove_study_card(
        deck_id: str,
        card_id: str,
        name: str = Query(default="default", alias="collection"),
    ) -> dict[str, object]:
        from rag_workbench.study_cards import delete_card

        deck = delete_card(get_collection(name), deck_id, card_id)
        if deck is None:
            raise HTTPException(status_code=404, detail="找不到学习卡片。")
        return deck

    @app.get("/api/study-cards/{deck_id}/export")
    def export_study_card_deck(
        deck_id: str,
        format: str = "tsv",
        name: str = Query(default="default", alias="collection"),
    ) -> dict[str, str]:
        from rag_workbench.study_cards import export_deck, get_deck

        deck = get_deck(get_collection(name), deck_id)
        if deck is None:
            raise HTTPException(status_code=404, detail="找不到学习卡组。")
        try:
            content, filename, content_type = export_deck(deck, format)
        except ValueError as error:
            raise HTTPException(status_code=400, detail=str(error)) from error
        return {"content": content, "filename": filename, "content_type": content_type}

    @app.post("/api/compare")
    def compare(request: CompareRequest) -> dict[str, object]:
        question = request.question.strip()
        if not question:
            raise HTTPException(status_code=400, detail="请输入比较问题。")
        if len(question) > 2000:
            raise HTTPException(status_code=400, detail="问题过长。")
        if request.document_a_id == request.document_b_id:
            raise HTTPException(status_code=400, detail="请选择两份不同的资料。")
        try:
            return compare_documents(
                get_collection(request.collection),
                request.document_a_id,
                request.document_b_id,
                question,
                synthesize=request.synthesize,
            )
        except ValueError as error:
            raise HTTPException(status_code=404, detail=str(error)) from error

    @app.post("/api/source-compare")
    def source_compare(request: SourceCompareRequest) -> dict[str, object]:
        from rag_workbench.source_compare import compare_sources

        question = request.question.strip()
        document_ids = request.document_ids
        if not question:
            raise HTTPException(status_code=400, detail="请输入比较问题")
        if len(question) > 2000:
            raise HTTPException(status_code=400, detail="比较问题不能超过 2000 个字符")
        if not 2 <= len(document_ids) <= 4:
            raise HTTPException(status_code=400, detail="请选择 2 到 4 份不同资料")
        if len(set(document_ids)) != len(document_ids):
            raise HTTPException(status_code=400, detail="请勿重复选择同一份资料")
        dimensions = [dimension.strip() for dimension in request.dimensions if dimension.strip()]
        if len(dimensions) > 12 or any(len(dimension) > 100 for dimension in dimensions):
            raise HTTPException(status_code=400, detail="最多可填写 12 个比较维度，每个维度不超过 100 个字符")
        try:
            return compare_sources(
                get_collection(request.collection),
                document_ids,
                question,
                dimensions=dimensions or None,
                synthesize=request.synthesize,
            )
        except ValueError as error:
            raise HTTPException(status_code=404, detail=str(error)) from error

    @app.post("/api/document-compare")
    def document_version_compare(request: DocumentVersionCompareRequest) -> dict[str, object]:
        try:
            return compare_document_versions(
                get_collection(request.collection),
                request.document_a_id,
                request.document_b_id,
            )
        except ValueError as error:
            raise HTTPException(status_code=404, detail=str(error)) from error

    @app.post("/api/comparison-matrices")
    def create_comparison_matrix(request: ComparisonMatrixRequest) -> dict[str, object]:
        from rag_workbench.comparison_matrices import create_matrix

        try:
            return create_matrix(
                get_collection(request.collection),
                request.document_ids,
                request.question,
                dimensions=request.dimensions or None,
                limit=request.limit,
                synthesize=request.synthesize,
            )
        except ValueError as error:
            raise HTTPException(status_code=400, detail=str(error)) from error
        except RuntimeError as error:
            raise HTTPException(status_code=502, detail=str(error)) from error

    @app.get("/api/comparison-matrices")
    def comparison_matrices(name: str = Query(default="default", alias="collection")) -> dict[str, object]:
        from rag_workbench.comparison_matrices import list_matrices

        return {"matrices": list_matrices(get_collection(name))}

    @app.get("/api/comparison-matrices/{matrix_id}")
    def read_comparison_matrix(
        matrix_id: str, name: str = Query(default="default", alias="collection")
    ) -> dict[str, object]:
        from rag_workbench.comparison_matrices import get_matrix

        matrix = get_matrix(get_collection(name), matrix_id)
        if matrix is None:
            raise HTTPException(status_code=404, detail="未找到这张比较表")
        return matrix

    @app.patch("/api/comparison-matrices/{matrix_id}/cells")
    def update_comparison_matrix_cell(
        matrix_id: str, request: ComparisonCellUpdateRequest
    ) -> dict[str, object]:
        from rag_workbench.comparison_matrices import update_cell

        try:
            matrix = update_cell(
                get_collection(request.collection),
                matrix_id,
                request.dimension_index,
                request.document_id,
                request.value,
            )
        except ValueError as error:
            raise HTTPException(status_code=400, detail=str(error)) from error
        if matrix is None:
            raise HTTPException(status_code=404, detail="未找到这张比较表")
        return matrix

    @app.get("/api/comparison-matrices/{matrix_id}/export")
    def export_comparison_matrix(
        matrix_id: str,
        request: Request,
        format: str = "markdown",
        name: str = Query(default="default", alias="collection"),
    ) -> Response:
        from rag_workbench.comparison_matrices import export_csv, export_markdown, get_matrix

        matrix = get_matrix(get_collection(name), matrix_id)
        if matrix is None:
            raise HTTPException(status_code=404, detail="未找到这张比较表")
        if format == "markdown":
            content = export_markdown(matrix, str(request.base_url))
            filename = f"比较表-{matrix_id}.md"
            media_type = "text/markdown; charset=utf-8"
            fallback = f"comparison-matrix-{matrix_id}.md"
        elif format == "csv":
            content = export_csv(matrix, str(request.base_url))
            filename = f"比较表-{matrix_id}.csv"
            media_type = "text/csv; charset=utf-8"
            fallback = f"comparison-matrix-{matrix_id}.csv"
        else:
            raise HTTPException(status_code=400, detail="导出格式须为 markdown 或 csv")
        disposition = (
            f'attachment; filename="{fallback}"; '
            f"filename*=UTF-8''{quote(filename, safe='')}"
        )
        return Response(
            content=content,
            media_type=media_type,
            headers={"Content-Disposition": disposition},
        )

    @app.get("/source/{passage_id}", response_class=HTMLResponse, include_in_schema=False)
    def source(
        passage_id: int,
        name: str = Query(default="default", alias="collection"),
        content_sha256: str | None = None,
        selection_start: int | None = None,
        selection_end: int | None = None,
    ) -> HTMLResponse:
        passage = get_collection(name).passage(passage_id)
        if passage is None:
            raise HTTPException(status_code=404, detail="找不到原文片段")
        if (selection_start is not None and selection_start < 0) or (
            selection_end is not None and selection_end < 0
        ):
            raise HTTPException(status_code=422, detail="原文选区位置无效")
        if content_sha256 is not None and content_sha256 != hashlib.sha256(
            passage.content.encode("utf-8")
        ).hexdigest():
            return HTMLResponse(
                '<!doctype html><html lang="zh-CN"><meta charset="utf-8">'
                '<link rel="icon" href="data:,">'
                '<title>原文已更新</title><h1>原文已更新</h1>'
                '<p>请返回分享页查看生成时的引用快照。</p></html>',
                status_code=410,
            )
        title = html.escape(passage.title)
        location = html.escape(passage.location)
        body = html.escape(passage.content)
        if (
            selection_start is not None
            and selection_end is not None
            and selection_start < selection_end <= len(passage.content)
            and passage.content[selection_start:selection_end].strip()
        ):
            body = (
                html.escape(passage.content[:selection_start])
                + "<mark id='selection-highlight'>"
                + html.escape(passage.content[selection_start:selection_end])
                + "</mark>"
                + html.escape(passage.content[selection_end:])
            )
        document = next(
            (
                item
                for item in get_collection(name).document_catalog()
                if item["path"] == passage.path
            ),
            None,
        )
        metadata = passage.metadata or {}
        original_location = html.escape(str(metadata.get("source_path") or passage.path))
        provenance_view = f"<p>原始位置：<code>{original_location}</code></p>"
        if document is not None and document.get("imported_at"):
            provenance_view += f"<p>导入时间：{html.escape(str(document['imported_at']))}</p>"
        original_url = str(metadata.get("source_url") or "")
        try:
            parsed_url = urlsplit(original_url)
            valid_source_url = parsed_url.scheme.lower() in {"http", "https"} and bool(parsed_url.netloc)
        except ValueError:
            valid_source_url = False
        if valid_source_url:
            escaped_url = html.escape(original_url, quote=True)
            provenance_view += (
                f"<p>来源地址：<a href='{escaped_url}' target='_blank' rel='noreferrer'>"
                f"{escaped_url}</a></p>"
            )
        original_file_url = f"/source/{passage.id}/file?collection={quote(passage.collection, safe='')}"
        provenance_view += f"<p><a href='{original_file_url}' target='_blank' rel='noreferrer'>打开原始文件</a></p>"
        document_tags_editor = ""
        if document is not None:
            current_tags = html.escape(", ".join(document.get("tags", [])), quote=True)
            document_tags_editor = (
                "<section class='source-document-tags' aria-labelledby='source-document-tags-title'>"
                "<h2 id='source-document-tags-title'>文档标签</h2>"
                "<p>标签用于按主题限定问答范围，多个标签用逗号分隔。</p>"
                f"<form id='source-document-tags-form' data-document-id='{document['id']}' "
                f"data-collection='{html.escape(passage.collection, quote=True)}'>"
                "<label for='source-document-tags-input'>标签</label>"
                f"<input id='source-document-tags-input' value='{current_tags}' "
                "placeholder='例如：合同，产品，会议'>"
                "<button type='submit'>保存标签</button>"
                "<span id='source-document-tags-status' role='status' aria-live='polite'></span>"
                "</form></section>"
            )
            document_tags_script = (
                "<script>document.querySelector('#source-document-tags-form')?.addEventListener('submit',async event=>{"
                "event.preventDefault();const form=event.currentTarget;const button=form.querySelector('button');"
                "const status=document.querySelector('#source-document-tags-status');const input=document.querySelector('#source-document-tags-input');"
                "const tags=[...new Set(input.value.split(/[,，]/).map(tag=>tag.trim()).filter(Boolean))];"
                "button.disabled=true;status.textContent='正在保存…';"
                "try{const response=await fetch(`/api/documents/${form.dataset.documentId}/tags?collection=${encodeURIComponent(form.dataset.collection)}`,{"
                "method:'PATCH',headers:{'Content-Type':'application/json'},body:JSON.stringify({tags})});"
                "const result=await response.json();if(!response.ok)throw new Error(result.detail||'保存失败');"
                "input.value=(result.document.tags||[]).join('，');status.textContent=tags.length?'标签已保存':'已清除标签';"
                "}catch(error){status.textContent=error.message;}finally{button.disabled=false;}});</script>"
            )
        else:
            document_tags_script = ""
        source_text_attributes = (
            f"id='annotation-source-text' data-passage-id='{passage.id}' "
            f"data-collection='{html.escape(passage.collection, quote=True)}'"
        )
        page_view = ""
        transcript_view = (
            "<section class='source-transcript' id='source-text-view'><h2>引用片段</h2>"
            f"<pre {source_text_attributes}>{body}</pre></section>"
        )
        original_note_view = ""
        original_note_link = ""
        if (
            passage.file_type in {"md", "markdown"}
            and passage.metadata
            and passage.metadata.get("obsidian")
        ):
            original_path = Path(passage.path)
            if original_path.is_file():
                original_text = html.escape(
                    original_path.read_text(encoding="utf-8", errors="replace")
                )
                original_note_link = " · <a href='#source-original'>打开完整原文</a>"
                original_note_view = (
                    "<section class='source-original-note' id='source-original'>"
                    "<h2>原始 Markdown 笔记</h2>"
                    f"<pre>{original_text}</pre></section>"
                )
        if passage.file_type == "pdf" and passage.page:
            page = int(passage.page)
            page_url = f"/source/{passage.id}/pdf?collection={quote(passage.collection)}#page={page}&toolbar=0&view=FitH"
            page_passages = get_collection(name).page_passages(passage.path, page)
            page_text = "\n\n".join(item.content.strip() for item in page_passages if item.content.strip())
            transcript = html.escape(page_text or passage.content)
            if importlib.util.find_spec("pypdfium2") is not None:
                image_url = f"/source/{passage.id}/page.png?collection={quote(passage.collection)}"
                region = getattr(passage, "region", None)
                highlight = ""
                if region:
                    x = _fraction(region.get("x", 0))
                    y = _fraction(region.get("y", 0))
                    width = _fraction(region.get("width", 0))
                    height = _fraction(region.get("height", 0))
                    highlight = (
                        "<span class='page-region-highlight' aria-label='识别到的文字区域' "
                        f"style='left:{x:.4%};top:{y:.4%};width:{width:.4%};height:{height:.4%}'></span>"
                    )
                page_view = (
                    "<section class='source-page-section' id='source-page-view' aria-label='扫描页依据'>"
                    f"<h2>扫描页 {page}</h2>"
                    "<div class='source-page-image-wrap'>"
                    f"<img class='source-page-image' src='{image_url}' alt='PDF 扫描页 {page}'>"
                    f"{highlight}</div>"
                    "<p class='source-page-caption'>高亮区域标示了识别出的原文片段。</p>"
                    f"<a class='source-pdf-link' href='{page_url}' target='_blank' rel='noreferrer'>打开原始 PDF 第 {page} 页</a>"
                    "</section>"
                )
            else:
                page_view = (
                    "<section class='source-page-section' id='source-page-view' aria-label='PDF 页面依据'>"
                    f"<h2>PDF 第 {page} 页</h2>"
                    f"<iframe class='source-page-pdf' title='PDF 第 {page} 页' src='{page_url}'></iframe>"
                    f"<a class='source-pdf-link' href='{page_url}' target='_blank' rel='noreferrer'>打开原始 PDF 第 {page} 页</a>"
                    "</section>"
                )
            transcript_view = (
                "<section class='source-transcript' id='source-text-view' aria-label='页面识别文字' hidden>"
                f"<h2>第 {page} 页识别文字</h2><pre>{transcript}</pre>"
                "<h2>引用片段</h2>"
                f"<pre {source_text_attributes}>{body}</pre></section>"
            )
        annotation_context = json.dumps(
            {"collection": passage.collection, "passageId": passage.id}, ensure_ascii=False
        ).replace("<", "\\u003c")
        return HTMLResponse(
            "<!doctype html><html lang='zh-CN'><meta charset='utf-8'>"
            "<meta name='viewport' content='width=device-width,initial-scale=1'>"
            "<link rel='icon' href='data:,'>"
            f"<title>{title} · 原文依据</title><link rel='stylesheet' href='/static/styles.css'>"
            "<body class='source-page-body'><main class='source-page-workspace'>"
            f"<p><a href='/?collection={quote(passage.collection, safe='')}'>← 返回资料工作台</a></p><h1>{title}</h1>"
            f"<p>知识库空间：{html.escape(passage.collection)}</p>"
            f"{provenance_view}"
            f"<small class='source-location'>{location}</small>{original_note_link}{document_tags_editor}"
            + (
                "<nav class='source-view-tabs' aria-label='来源显示方式'>"
                "<button type='button' data-source-view='page' aria-pressed='true'>扫描页预览</button>"
                "<button type='button' data-source-view='text' aria-pressed='false'>识别文字</button></nav>"
                f"{page_view}{transcript_view}"
                "<script>document.querySelectorAll('[data-source-view]').forEach(button=>button.addEventListener('click',()=>{"
                "const text=button.dataset.sourceView==='text';"
                "document.querySelector('#source-page-view').hidden=text;"
                "document.querySelector('#source-text-view').hidden=!text;"
                "document.querySelectorAll('[data-source-view]').forEach(item=>item.setAttribute('aria-pressed',String(item===button)));"
                "}));"
                "if(location.hash==='#annotation-source-text')document.querySelector('[data-source-view=text]').click();"
                "</script>"
                if passage.file_type == "pdf" and passage.page else transcript_view
            )
            + original_note_view
            + document_tags_script
            + f"<script>window.sourceAnnotationContext={annotation_context};</script>"
            + "<script src='/static/source-annotations.js' defer></script>"
            + "</main></body></html>"
        )

    @app.get("/source/{passage_id}/file", include_in_schema=False)
    def source_file(passage_id: int, name: str = Query(default="default", alias="collection")) -> FileResponse:
        passage = get_collection(name).passage(passage_id)
        if passage is None:
            raise HTTPException(status_code=404, detail="找不到原始资料。")
        path = Path(passage.path)
        if not path.is_file():
            raise HTTPException(status_code=404, detail="原始资料已不可用。")
        filename = str((passage.metadata or {}).get("original_filename") or path.name)
        return FileResponse(path, filename=filename, content_disposition_type="inline")

    @app.get("/source/{passage_id}/pdf", include_in_schema=False)
    def source_pdf(passage_id: int, name: str = Query(default="default", alias="collection")) -> FileResponse:
        passage = get_collection(name).passage(passage_id)
        if passage is None or passage.file_type != "pdf":
            raise HTTPException(status_code=404, detail="找不到 PDF 来源。")
        path = Path(passage.path)
        if not path.is_file():
            raise HTTPException(status_code=404, detail="原始 PDF 已不可用。")
        return FileResponse(path, media_type="application/pdf", filename=path.name, content_disposition_type="inline")

    @app.get("/source/{passage_id}/page.png", include_in_schema=False)
    def source_page_image(passage_id: int, name: str = Query(default="default", alias="collection")) -> Response:
        passage = get_collection(name).passage(passage_id)
        if passage is None or passage.file_type != "pdf" or not passage.page:
            raise HTTPException(status_code=404, detail="找不到 PDF 页面。")
        path = Path(passage.path)
        if not path.is_file():
            raise HTTPException(status_code=404, detail="原始 PDF 已不可用。")
        return pdf_page_image_response(path, int(passage.page))

    from .audio_web import create_audio_router

    app.include_router(create_audio_router(get_collection))
    if STATIC_DIR.is_dir():
        app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
    return app


def seed_demo(collection: Collection) -> dict[str, object]:
    if collection.counts()["documents"] > 0:
        return {"imported": 0, "documents": collection.counts()["documents"], "passages": 0, "errors": []}
    demo_path = Path(__file__).parent / "demo_documents"
    return import_path(collection, demo_path)


def _fraction(value: object) -> float:
    try:
        return max(0.0, min(float(value), 1.0))
    except (TypeError, ValueError):
        return 0.0
