"""HTTP API and browser entry point."""

from __future__ import annotations

import html
import os
import threading
from pathlib import Path

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from .answer import answer_question
from .document_compare import compare_documents
from .ingest import import_path
from .storage import Collection, passage_json

STATIC_DIR = Path(__file__).parent / "static"


class ImportRequest(BaseModel):
    path: str
    collection: str = "default"


class CollectionRequest(BaseModel):
    name: str


class RenameCollectionRequest(BaseModel):
    new_name: str


class AskRequest(BaseModel):
    question: str
    collection: str = "default"
    file: str | None = None
    file_type: str | None = None
    modified_after: str | None = None
    modified_before: str | None = None


class CompareRequest(BaseModel):
    document_a_id: int
    document_b_id: int
    question: str
    synthesize: bool = True
    collection: str = "default"


class FaqBuildRequest(BaseModel):
    collection: str = "default"
    questions: list[str]
    documents: list[int] | None = None


class FaqExportRequest(BaseModel):
    collection: str = "default"
    items: list[dict[str, object]]
    format: str


def database_path() -> str:
    configured = os.environ.get("LOCAL_RAG_DB")
    if configured:
        return str(Path(configured).expanduser())
    return str(Path.home() / ".local" / "share" / "local-rag" / "collection.sqlite3")


def create_app(db_path: str | Path | None = None) -> FastAPI:
    collection = Collection(db_path or database_path())
    progress = {"active": False, "current": "", "completed": 0, "total": 0}
    last_import: dict[str, object] | None = None
    progress_lock = threading.Lock()

    app = FastAPI(title="Local RAG Workbench", docs_url=None, redoc_url=None)
    app.state.collection = collection

    def get_collection(name: str) -> Collection:
        try:
            return collection.for_collection(name)
        except (KeyError, ValueError) as error:
            raise HTTPException(status_code=404, detail=f"Collection not found: {name}") from error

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
        }

    @app.get("/api/collections")
    def collections() -> dict[str, object]:
        return {"collections": collection.list_collections()}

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
                {"id": document["id"], "title": document["title"], "path": document["path"]}
                for document in selected.documents()
            ]
        }

    @app.delete("/api/documents")
    def remove_document(
        name: str = Query(default="default", alias="collection"), path: str = Query(...)
    ) -> dict[str, object]:
        try:
            return get_collection(name).remove_document(path)
        except ValueError as error:
            raise HTTPException(status_code=404, detail=str(error)) from error

    @app.post("/api/import")
    def import_documents(request: ImportRequest) -> dict[str, object]:
        with progress_lock:
            if progress["active"]:
                raise HTTPException(status_code=409, detail="An import is already in progress")
            progress.update(active=True, current="", completed=0, total=0)

        def update_progress(current: str, completed: int, total: int) -> None:
            with progress_lock:
                progress.update(current=current, completed=completed, total=total)

        try:
            selected = get_collection(request.collection)
            result = import_path(selected, request.path, update_progress)
            with progress_lock:
                nonlocal last_import
                last_import = result
            return result
        except ValueError as error:
            raise HTTPException(status_code=400, detail=str(error)) from error
        finally:
            with progress_lock:
                progress["active"] = False

    @app.get("/api/search")
    def search(
        q: str = Query(default="", max_length=500),
        name: str = Query(default="default", alias="collection"),
        file: str | None = None,
        file_type: str | None = None,
        modified_after: str | None = None,
        modified_before: str | None = None,
    ) -> dict[str, object]:
        selected = get_collection(name)
        results = selected.search(
            q, file=file, file_type=file_type,
            modified_after=modified_after, modified_before=modified_before,
        )
        return {"results": [passage_json(item) for item in results]}

    @app.post("/api/ask")
    def ask(request: AskRequest) -> dict[str, object]:
        question = request.question.strip()
        if not question:
            raise HTTPException(status_code=400, detail="Enter a question")
        if len(question) > 2000:
            raise HTTPException(status_code=400, detail="Question is too long")
        selected = get_collection(request.collection)
        return answer_question(
            selected, question, file=request.file, file_type=request.file_type,
            modified_after=request.modified_after, modified_before=request.modified_before,
        )

    @app.post("/api/faq/build")
    def build_faq(request: FaqBuildRequest) -> dict[str, object]:
        questions = [question.strip() for question in request.questions if question.strip()]
        if not questions:
            raise HTTPException(status_code=400, detail="Enter at least one question")
        if any(len(question) > 2000 for question in questions):
            raise HTTPException(status_code=400, detail="A question is too long")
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
        raise HTTPException(status_code=400, detail="Format must be html or markdown")

    @app.post("/api/compare")
    def compare(request: CompareRequest) -> dict[str, object]:
        question = request.question.strip()
        if not question:
            raise HTTPException(status_code=400, detail="Enter a comparison question")
        if len(question) > 2000:
            raise HTTPException(status_code=400, detail="Question is too long")
        if request.document_a_id == request.document_b_id:
            raise HTTPException(status_code=400, detail="Choose two different documents")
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

    @app.get("/source/{passage_id}", response_class=HTMLResponse, include_in_schema=False)
    def source(passage_id: int, name: str = Query(default="default", alias="collection")) -> HTMLResponse:
        passage = get_collection(name).passage(passage_id)
        if passage is None:
            raise HTTPException(status_code=404, detail="Passage not found")
        title = html.escape(passage.title)
        location = html.escape(passage.location)
        body = html.escape(passage.content)
        return HTMLResponse(
            "<!doctype html><html lang='en'><meta charset='utf-8'>"
            "<meta name='viewport' content='width=device-width,initial-scale=1'>"
            f"<title>{title} · Local RAG evidence</title>"
            "<style>body{font:17px/1.65 system-ui,sans-serif;max-width:760px;margin:8vh auto;padding:0 24px;color:#18242b}"
            "a{color:#006f69}small{color:#496068}pre{white-space:pre-wrap;font:inherit;background:#f0f5f2;padding:24px;border-radius:12px}</style>"
            f"<p><a href='/'>← Local RAG Workbench</a></p><h1>{title}</h1>"
            f"<small>{location}</small><pre>{body}</pre></html>"
        )

    if STATIC_DIR.is_dir():
        app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
    return app


def seed_demo(collection: Collection) -> dict[str, object]:
    if collection.counts()["documents"] > 0:
        return {"imported": 0, "documents": collection.counts()["documents"], "passages": 0, "errors": []}
    demo_path = Path(__file__).parent / "demo_documents"
    return import_path(collection, demo_path)
