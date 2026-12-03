"""HTTP API and browser entry point."""

from __future__ import annotations

import html
import importlib.util
import os
import threading
from io import BytesIO
from pathlib import Path
from urllib.parse import quote
from uuid import uuid4

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import FileResponse, HTMLResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .answer import answer_question
from .document_compare import compare_documents
from .ingest import import_path, ocr_status
from .storage import Collection, passage_json

STATIC_DIR = Path(__file__).parent / "static"


class ImportRequest(BaseModel):
    path: str
    collection: str = "default"
    ocr: bool = False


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


class TableAskRequest(BaseModel):
    table_id: str
    question: str
    sheet: str | None = None
    column_mapping: dict[str, str] = Field(default_factory=dict)


class BatchAnswerRequest(BaseModel):
    collection: str = "default"
    filename: str = "questions.yaml"
    question_set: str
    offline: bool = False


class BatchQuestionRerunRequest(BaseModel):
    collection: str = "default"
    offline: bool = False


def database_path() -> str:
    configured = os.environ.get("LOCAL_RAG_DB")
    if configured:
        return str(Path(configured).expanduser())
    return str(Path.home() / ".local" / "share" / "local-rag" / "collection.sqlite3")


def create_app(db_path: str | Path | None = None) -> FastAPI:
    database_file = Path(db_path or database_path()).expanduser()
    collection = Collection(database_file)
    table_directory = database_file.parent / f"{database_file.name}.tables"
    progress = {"active": False, "current": "", "completed": 0, "total": 0}
    last_import: dict[str, object] | None = None
    progress_lock = threading.Lock()

    app = FastAPI(title="Local RAG Workbench", docs_url=None, redoc_url=None)
    app.state.collection = collection
    app.state.table_uploads = {}
    app.state.table_results = {}

    def get_collection(name: str) -> Collection:
        try:
            return collection.for_collection(name)
        except (KeyError, ValueError) as error:
            raise HTTPException(status_code=404, detail=f"Collection not found: {name}") from error

    def get_table(table_id: str) -> dict[str, object]:
        table = app.state.table_uploads.get(table_id)
        if table is None:
            raise HTTPException(status_code=404, detail="Table upload not found. Upload the file again to continue.")
        return table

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
                }
                for document in selected.documents()
            ]
        }

    @app.delete("/api/documents")
    def remove_document(
        path: str,
        name: str = Query(default="default", alias="collection"),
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
            result = import_path(selected, request.path, update_progress, ocr=request.ocr)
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
            raise HTTPException(status_code=400, detail="Choose a CSV or XLSX file")
        content = await request.body()
        if not content:
            raise HTTPException(status_code=400, detail="The selected table is empty")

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

    @app.post("/api/tables/ask")
    def ask_table(request: TableAskRequest) -> dict[str, object]:
        from rag_workbench.table_answers import TableAnswerError, answer_table

        question = request.question.strip()
        if not question:
            raise HTTPException(status_code=400, detail="Enter a table question")
        if len(question) > 2000:
            raise HTTPException(status_code=400, detail="A question must be 2000 characters or fewer")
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
            raise HTTPException(status_code=404, detail="Table result not found")
        path = Path(result["csv_path"])
        if not path.is_file():
            raise HTTPException(status_code=404, detail="Table result file not found")
        return FileResponse(path, media_type="text/csv", filename=f"table-answer-{result_id}.csv")

    @app.get("/table-source/{result_id}/{row_number}", response_class=HTMLResponse, include_in_schema=False)
    def table_source(result_id: str, row_number: int) -> HTMLResponse:
        result = app.state.table_results.get(result_id)
        source = result and result["source_rows"].get(row_number)
        if source is None:
            raise HTTPException(status_code=404, detail="Source row not found")
        title = html.escape(str(result["filename"]))
        sheet = html.escape(str(result.get("sheet") or "CSV"))
        values = source.get("values", {})
        cells = "".join(
            f"<tr><th>{html.escape(str(name))}</th><td>{html.escape(str(value))}</td></tr>"
            for name, value in values.items()
        )
        return HTMLResponse(
            "<!doctype html><html lang='en'><meta charset='utf-8'><meta name='viewport' content='width=device-width'>"
            f"<title>Source row {row_number} · {title}</title>"
            "<style>body{font:15px system-ui,sans-serif;max-width:800px;margin:48px auto;padding:0 20px;color:#17241f}"
            "h1{font-size:24px}p{color:#68756c}table{width:100%;border-collapse:collapse;margin-top:22px}"
            "th,td{text-align:left;padding:10px;border:1px solid #dfe5df}th{width:30%;background:#f4f6f3}</style>"
            f"<body><main><p>{title} · {sheet}</p><h1>Source row {row_number}</h1>"
            f"<table><tbody>{cells}</tbody></table></main></body></html>"
        )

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

    @app.get("/api/batch-answers")
    def batch_answer_runs(name: str = Query(default="default", alias="collection")) -> dict[str, object]:
        from rag_workbench.batch_answers import list_runs

        get_collection(name)
        return {"runs": list_runs(collection.for_collection(name))}

    @app.post("/api/batch-answers")
    def create_batch_answer_run(request: BatchAnswerRequest) -> dict[str, object]:
        from rag_workbench.batch_answers import parse_question_set, run_batch

        selected = get_collection(request.collection)
        try:
            question_set = parse_question_set(request.question_set, request.filename)
            return run_batch(
                selected,
                question_set["questions"],
                name=question_set["name"],
                offline=request.offline,
            )
        except (TypeError, ValueError) as error:
            raise HTTPException(status_code=400, detail=str(error)) from error

    @app.get("/api/batch-answers/{run_id}")
    def batch_answer_run(
        run_id: str,
        name: str = Query(default="default", alias="collection"),
    ) -> dict[str, object]:
        from rag_workbench.batch_answers import get_run

        selected = get_collection(name)
        run = get_run(selected, run_id)
        if run is None:
            raise HTTPException(status_code=404, detail="Batch run not found")
        return run

    @app.post("/api/batch-answers/{run_id}/questions/{question_index}/rerun")
    def rerun_batch_answer_question(
        run_id: str,
        question_index: int,
        request: BatchQuestionRerunRequest,
    ) -> dict[str, object]:
        from rag_workbench.batch_answers import rerun_question

        selected = get_collection(request.collection)
        try:
            return rerun_question(selected, run_id, question_index, offline=request.offline)
        except ValueError as error:
            raise HTTPException(status_code=400, detail=str(error)) from error

    @app.get("/api/batch-answers/{run_id}/export")
    def export_batch_answer_run(
        run_id: str,
        format: str = Query(...),
        name: str = Query(default="default", alias="collection"),
    ) -> Response:
        from rag_workbench.batch_answers import export_run, get_run

        selected = get_collection(name)
        run = get_run(selected, run_id)
        if run is None:
            raise HTTPException(status_code=404, detail="Batch run not found")
        try:
            content = export_run(run, format)
        except ValueError as error:
            raise HTTPException(status_code=400, detail=str(error)) from error
        content_types = {
            "markdown": ("text/markdown; charset=utf-8", "answer-pack.md"),
            "md": ("text/markdown; charset=utf-8", "answer-pack.md"),
            "csv": ("text/csv; charset=utf-8", "answer-pack.csv"),
            "html": ("text/html; charset=utf-8", "answer-pack.html"),
            "htm": ("text/html; charset=utf-8", "answer-pack.html"),
        }
        content_type, filename = content_types[format.lower()]
        return Response(
            content,
            media_type=content_type,
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )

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
        page_view = ""
        if passage.file_type == "pdf" and passage.page:
            page = int(passage.page)
            page_url = f"/source/{passage.id}/pdf?collection={quote(passage.collection)}#page={page}&toolbar=0&view=FitH"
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
                        "<span class='page-region-highlight' aria-label='Recognized text region' "
                        f"style='left:{x:.4%};top:{y:.4%};width:{width:.4%};height:{height:.4%}'></span>"
                    )
                page_view = (
                    "<section class='source-page-section' aria-label='Scanned page evidence'>"
                    f"<h2>Scanned page {page}</h2>"
                    "<div class='source-page-image-wrap'>"
                    f"<img class='source-page-image' src='{image_url}' alt='Scanned PDF page {page}'>"
                    f"{highlight}</div>"
                    "<p class='source-page-caption'>The highlighted area marks the recognized passage.</p>"
                    f"<a class='source-pdf-link' href='{page_url}' target='_blank' rel='noreferrer'>Open original PDF at page {page}</a>"
                    "</section>"
                )
            else:
                page_view = (
                    "<section class='source-page-section' aria-label='Scanned page evidence'>"
                    f"<h2>PDF page {page}</h2>"
                    f"<iframe class='source-page-pdf' title='PDF page {page}' src='{page_url}'></iframe>"
                    f"<a class='source-pdf-link' href='{page_url}' target='_blank' rel='noreferrer'>Open original PDF at page {page}</a>"
                    "</section>"
                )
        return HTMLResponse(
            "<!doctype html><html lang='en'><meta charset='utf-8'>"
            "<meta name='viewport' content='width=device-width,initial-scale=1'>"
            f"<title>{title} · Local RAG evidence</title><link rel='stylesheet' href='/static/styles.css'>"
            "<body class='source-page-body'><main class='source-page-workspace'>"
            f"<p><a href='/'>← Local RAG Workbench</a></p><h1>{title}</h1>"
            f"<small class='source-location'>{location}</small>{page_view}"
            "<section class='source-transcript'><h2>Recognized passage</h2>"
            f"<pre>{body}</pre></section></main></body></html>"
        )

    @app.get("/source/{passage_id}/pdf", include_in_schema=False)
    def source_pdf(passage_id: int, name: str = Query(default="default", alias="collection")) -> FileResponse:
        passage = get_collection(name).passage(passage_id)
        if passage is None or passage.file_type != "pdf":
            raise HTTPException(status_code=404, detail="PDF source not found")
        path = Path(passage.path)
        if not path.is_file():
            raise HTTPException(status_code=404, detail="Original PDF is no longer available")
        return FileResponse(path, media_type="application/pdf", filename=path.name, content_disposition_type="inline")

    @app.get("/source/{passage_id}/page.png", include_in_schema=False)
    def source_page_image(passage_id: int, name: str = Query(default="default", alias="collection")) -> Response:
        passage = get_collection(name).passage(passage_id)
        if passage is None or passage.file_type != "pdf" or not passage.page:
            raise HTTPException(status_code=404, detail="PDF page not found")
        try:
            import pypdfium2 as pdfium
        except ImportError as error:
            raise HTTPException(status_code=404, detail="PDF page rendering is unavailable") from error
        path = Path(passage.path)
        if not path.is_file():
            raise HTTPException(status_code=404, detail="Original PDF is no longer available")
        document = pdfium.PdfDocument(str(path))
        try:
            page_index = int(passage.page) - 1
            if page_index < 0 or page_index >= len(document):
                raise HTTPException(status_code=404, detail="PDF page not found")
            bitmap = document[page_index].render(scale=1.5)
            image = bitmap.to_pil()
            output = BytesIO()
            image.save(output, format="PNG")
        finally:
            document.close()
        return Response(output.getvalue(), media_type="image/png", headers={"Cache-Control": "private, max-age=300"})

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
