"""Local audio transcription and searchable collection ingestion."""

from __future__ import annotations

import hashlib
import importlib
import os
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from local_rag.storage import Collection

SUPPORTED_AUDIO_SUFFIXES = {
    ".flac", ".m4a", ".mp3", ".ogg", ".wav",
}
DEFAULT_MODEL = "base.en"


@dataclass(frozen=True)
class TranscriptSegment:
    text: str
    start: float
    end: float
    index: int


def _audio_error() -> ValueError:
    return ValueError(
        "Audio transcription needs the optional faster-whisper dependency. "
        "Install it with `pip install 'local-rag-workbench[audio]'` or `uv sync --extra audio`."
    )


def transcribe_audio(
    path: str | Path,
    *,
    model: str = DEFAULT_MODEL,
    device: str = "cpu",
    compute_type: str = "int8",
) -> list[TranscriptSegment]:
    """Transcribe a local recording with faster-whisper and retain segment timing."""
    audio_path = Path(path).expanduser().resolve()
    if not audio_path.is_file():
        raise ValueError(f"Audio file does not exist: {audio_path}")
    if audio_path.suffix.lower() not in SUPPORTED_AUDIO_SUFFIXES:
        raise ValueError(f"Unsupported audio format '{audio_path.suffix}'.")
    try:
        faster_whisper = importlib.import_module("faster_whisper")
    except ImportError as error:
        raise _audio_error() from error

    try:
        engine = faster_whisper.WhisperModel(model, device=device, compute_type=compute_type)
        raw_segments, _info = engine.transcribe(str(audio_path), vad_filter=True)
        segments = [
            TranscriptSegment(
                text=segment.text.strip(),
                start=max(0.0, float(segment.start)),
                end=max(0.0, float(segment.end)),
                index=index,
            )
            for index, segment in enumerate(raw_segments)
            if segment.text and segment.text.strip()
        ]
    except (OSError, RuntimeError, ValueError) as error:
        raise ValueError(f"Could not transcribe {audio_path.name}: {error}") from error
    if not segments:
        raise ValueError(f"No speech was recognized in {audio_path.name}.")
    return segments


def _timestamp(seconds: float) -> str:
    milliseconds = round(seconds * 1000)
    hours, remainder = divmod(milliseconds, 3_600_000)
    minutes, remainder = divmod(remainder, 60_000)
    whole_seconds, milliseconds = divmod(remainder, 1000)
    return f"{hours:02d}:{minutes:02d}:{whole_seconds:02d}.{milliseconds:03d}"


def _create_segment_table(collection: Collection) -> None:
    with collection._connect() as connection:
        connection.execute(
            """CREATE TABLE IF NOT EXISTS audio_segments (
                   passage_id INTEGER PRIMARY KEY REFERENCES passages(id) ON DELETE CASCADE,
                   start_seconds REAL NOT NULL,
                   end_seconds REAL NOT NULL,
                   segment_index INTEGER NOT NULL
               )"""
        )


def persist_audio_segments(
    collection: Collection,
    audio_path: str | Path,
    segments: Iterable[TranscriptSegment],
) -> None:
    """Attach exact timings to the just-indexed audio document's passages."""
    canonical = str(Path(audio_path).expanduser().resolve())
    segment_list = list(segments)
    _create_segment_table(collection)
    with collection._connect() as connection:
        collection_id = collection._collection_id(connection)
        document = connection.execute(
            "SELECT id FROM documents WHERE collection_id=? AND path=?",
            (collection_id, canonical),
        ).fetchone()
        if document is None:
            raise ValueError(f"Audio document was not indexed: {canonical}")
        passages = connection.execute(
            "SELECT id FROM passages WHERE document_id=? ORDER BY id",
            (document["id"],),
        ).fetchall()
        if len(passages) != len(segment_list):
            raise ValueError("Transcript segments do not match the indexed passages")
        connection.executemany(
            """INSERT OR REPLACE INTO audio_segments
               (passage_id,start_seconds,end_seconds,segment_index) VALUES (?,?,?,?)""",
            [
                (passage["id"], segment.start, segment.end, segment.index)
                for passage, segment in zip(passages, segment_list, strict=True)
            ],
        )


def import_audio(
    collection: Collection,
    path: str | Path,
    *,
    on_progress: Callable[[str, int, int], None] | None = None,
    model_name: str | None = None,
    device: str = "cpu",
    compute_type: str = "int8",
    force: bool = False,
) -> dict[str, object]:
    """Transcribe a recording and add timestamped passages to a collection."""
    audio_path = Path(path).expanduser().resolve()
    if not audio_path.is_file():
        raise ValueError(f"Audio file does not exist: {audio_path}")
    if audio_path.suffix.lower() not in SUPPORTED_AUDIO_SUFFIXES:
        supported = ", ".join(sorted(SUPPORTED_AUDIO_SUFFIXES))
        raise ValueError(f"Unsupported audio format '{audio_path.suffix}'. Supported: {supported}")

    selected_model = model_name or os.environ.get("LOCAL_RAG_AUDIO_MODEL") or DEFAULT_MODEL
    if on_progress:
        on_progress(audio_path.name, 0, 1)
    stat = audio_path.stat()
    checksum_hash = hashlib.sha256()
    with audio_path.open("rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            checksum_hash.update(block)
    checksum_hash.update(f"\0faster-whisper\0{selected_model}".encode())
    checksum = checksum_hash.hexdigest()
    canonical = str(audio_path)
    existing = collection.document_record(canonical)
    if existing and existing["checksum"] == checksum and not force:
        with collection._connect() as connection:
            collection_id = collection._collection_id(connection)
            count = connection.execute(
                """SELECT COUNT(*) FROM audio_segments s JOIN passages p ON p.id=s.passage_id
                   JOIN documents d ON d.id=p.document_id WHERE d.path=? AND d.collection_id=?""",
                (canonical, collection_id),
            ).fetchone()[0]
        if count:
            if on_progress:
                on_progress(audio_path.name, 1, 1)
            return {
                "imported": 0,
                "unchanged": 1,
                "removed": 0,
                "documents": collection.counts()["documents"],
                "passages": 0,
                "segments": int(count),
                "model": selected_model,
                "errors": [],
            }

    segments = transcribe_audio(
        audio_path, model=selected_model, device=device, compute_type=compute_type
    )
    modified_at = datetime.fromtimestamp(stat.st_mtime, timezone.utc).isoformat(timespec="seconds")
    passages = [
        (segment.text, f"{_timestamp(segment.start)}–{_timestamp(segment.end)}")
        for segment in segments
    ]
    collection.add_document(
        canonical,
        audio_path.name,
        audio_path.suffix.lower().lstrip("."),
        passages,
        modified_at=modified_at,
        mtime_ns=stat.st_mtime_ns,
        size=stat.st_size,
        checksum=checksum,
    )
    persist_audio_segments(collection, audio_path, segments)
    if on_progress:
        on_progress(audio_path.name, 1, 1)
    return {
        "imported": 1,
        "unchanged": 0,
        "removed": 0,
        "documents": collection.counts()["documents"],
        "passages": len(segments),
        "segments": len(segments),
        "model": selected_model,
        "path": canonical,
        "errors": [],
    }


def audio_segment(collection: Collection, passage_id: int) -> dict[str, object] | None:
    """Return exact playback timing for a transcript passage, if it is audio."""
    with collection._connect() as connection:
        tables = {
            row["name"]
            for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")
        }
        if "audio_segments" not in tables:
            return None
        collection_id = collection._collection_id(connection)
        row = connection.execute(
            """SELECT s.passage_id,s.start_seconds,s.end_seconds,s.segment_index,
                      d.id AS document_id,d.path,d.title,d.file_type
               FROM audio_segments s JOIN passages p ON p.id=s.passage_id
               JOIN documents d ON d.id=p.document_id
               WHERE s.passage_id=? AND d.collection_id=?""",
            (passage_id, collection_id),
        ).fetchone()
    return dict(row) if row else None


__all__ = [
    "SUPPORTED_AUDIO_SUFFIXES",
    "TranscriptSegment",
    "audio_segment",
    "import_audio",
    "persist_audio_segments",
    "transcribe_audio",
]
