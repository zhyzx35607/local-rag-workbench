"""Audio transcript and local playback routes for the browser workspace."""

from __future__ import annotations

import hashlib
import mimetypes
import re
from collections.abc import Callable, Iterator
from pathlib import Path
from urllib.parse import quote

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import FileResponse, HTMLResponse, Response, StreamingResponse

from .storage import Collection

STATIC_DIR = Path(__file__).parent / "static"
AUDIO_TYPES = {"wav", "mp3", "m4a", "flac", "ogg"}
AUDIO_MEDIA_TYPES = {
    "wav": "audio/wav",
    "mp3": "audio/mpeg",
    "m4a": "audio/mp4",
    "flac": "audio/flac",
    "ogg": "audio/ogg",
}


def create_audio_router(get_collection: Callable[[str], Collection]) -> APIRouter:
    """Create routes bound to the application's collection resolver."""
    router = APIRouter()

    def audio_source(collection: Collection, passage_id: int) -> tuple[dict[str, object], list[dict[str, object]]]:
        with collection._connect() as connection:
            tables = {
                row["name"]
                for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")
            }
            if "audio_segments" not in tables:
                raise HTTPException(status_code=404, detail="Audio passage not found")
            row = connection.execute(
                """SELECT d.id AS document_id, d.path, d.title, d.file_type, c.name AS collection,
                          p.id AS passage_id
                   FROM passages p
                   JOIN documents d ON d.id = p.document_id
                   JOIN collections c ON c.id = d.collection_id
                   JOIN audio_segments a ON a.passage_id = p.id
                   WHERE p.id = ? AND c.name = ?""",
                (passage_id, collection.collection_name),
            ).fetchone()
            if row is None or row["file_type"] not in AUDIO_TYPES:
                raise HTTPException(status_code=404, detail="Audio passage not found")
            segment_rows = connection.execute(
                """SELECT p.id, p.content, p.location, a.start_seconds, a.end_seconds, a.segment_index
                   FROM audio_segments a
                   JOIN passages p ON p.id = a.passage_id
                   JOIN documents d ON d.id = p.document_id
                   WHERE d.id = ?
                   ORDER BY a.segment_index""",
                (row["document_id"],),
            ).fetchall()
        source = dict(row)
        segments = [
            {
                "id": item["id"],
                "text": item["content"],
                "location": item["location"],
                "start_seconds": item["start_seconds"],
                "end_seconds": item["end_seconds"],
                "segment_index": item["segment_index"],
            }
            for item in segment_rows
        ]
        return source, segments

    def selected_collection(name: str) -> Collection:
        try:
            return get_collection(name)
        except (KeyError, ValueError) as error:
            raise HTTPException(status_code=404, detail=f"Collection not found: {name}") from error

    @router.get("/audio/{passage_id}", response_class=HTMLResponse, include_in_schema=False)
    def audio_reader(
        passage_id: int,
        name: str = Query(default="default", alias="collection"),
        content_sha256: str | None = None,
    ) -> HTMLResponse:
        _, segments = audio_source(selected_collection(name), passage_id)
        current = next(segment for segment in segments if segment["id"] == passage_id)
        if content_sha256 is not None and content_sha256 != hashlib.sha256(
            str(current["text"]).encode("utf-8")
        ).hexdigest():
            return HTMLResponse(
                '<!doctype html><html lang="zh-CN"><meta charset="utf-8">'
                '<title>原文已更新</title><h1>原文已更新</h1>'
                '<p>请返回分享页查看生成时的引用快照。</p></html>',
                status_code=410,
            )
        reader_file = STATIC_DIR / "audio-reader.html"
        return HTMLResponse(reader_file.read_text(encoding="utf-8"))

    @router.get("/api/audio/{passage_id}")
    def transcript(
        passage_id: int,
        name: str = Query(default="default", alias="collection"),
        t: float | None = Query(default=None, ge=0),
    ) -> dict[str, object]:
        source, segments = audio_source(selected_collection(name), passage_id)
        current = next(segment for segment in segments if segment["id"] == passage_id)
        seek_seconds = t if t is not None else current["start_seconds"]
        chosen = next(
            (
                segment
                for segment in segments
                if segment["start_seconds"] <= seek_seconds < segment["end_seconds"]
            ),
            current,
        )
        filename = Path(str(source["path"])).name
        collection_name = quote(str(source["collection"]), safe="")
        return {
            "passage_id": passage_id,
            "title": source["title"],
            "filename": filename,
            "collection": source["collection"],
            "audio_url": f"/audio/{passage_id}/file?collection={collection_name}",
            "seek_seconds": seek_seconds,
            "current_segment": chosen,
            "segments": segments,
        }

    @router.get("/audio/{passage_id}/file", include_in_schema=False)
    def audio_file(
        passage_id: int,
        request: Request,
        name: str = Query(default="default", alias="collection"),
    ) -> Response:
        source, _ = audio_source(selected_collection(name), passage_id)
        path = Path(str(source["path"]))
        if not path.is_file():
            raise HTTPException(status_code=404, detail="Original audio recording is no longer available")
        file_type = str(source["file_type"])
        media_type = AUDIO_MEDIA_TYPES.get(file_type, mimetypes.guess_type(path.name)[0] or "application/octet-stream")
        size = path.stat().st_size
        headers = {"Accept-Ranges": "bytes"}
        range_header = request.headers.get("range")
        if not range_header:
            return FileResponse(
                path,
                media_type=media_type,
                filename=path.name,
                content_disposition_type="inline",
                headers=headers,
            )

        match = re.fullmatch(r"bytes=(\d*)-(\d*)", range_header.strip())
        if not match or size == 0:
            raise HTTPException(status_code=416, detail="Invalid audio byte range", headers={"Content-Range": f"bytes */{size}"})
        first, last = match.groups()
        if first:
            start = int(first)
            end = int(last) if last else size - 1
        else:
            suffix = int(last or 0)
            if suffix <= 0:
                raise HTTPException(status_code=416, detail="Invalid audio byte range", headers={"Content-Range": f"bytes */{size}"})
            start, end = max(0, size - suffix), size - 1
        if start >= size or end < start:
            raise HTTPException(status_code=416, detail="Audio byte range is outside the recording", headers={"Content-Range": f"bytes */{size}"})
        end = min(end, size - 1)
        length = end - start + 1

        def chunks() -> Iterator[bytes]:
            with path.open("rb") as recording:
                recording.seek(start)
                remaining = length
                while remaining:
                    chunk = recording.read(min(64 * 1024, remaining))
                    if not chunk:
                        break
                    remaining -= len(chunk)
                    yield chunk

        headers.update({
            "Content-Length": str(length),
            "Content-Range": f"bytes {start}-{end}/{size}",
        })
        return StreamingResponse(chunks(), status_code=206, media_type=media_type, headers=headers)

    return router
