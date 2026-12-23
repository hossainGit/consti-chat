"""Documents: upload, list, delete, and re-ingest the data/raw folder.

    GET    /documents                  every document, newest first
    POST   /documents/upload           a PDF, Markdown or text file (max 10 MB)
    DELETE /documents/{id}             the document and all its chunks
    POST   /ingest                     re-ingest data/raw (needs X-Admin-Token)

An upload is saved to data/uploads/ and answered at once with status
``processing``. Ingestion (parse, chunk, embed, insert) then runs in the
background; the documents page polls GET /documents until the status turns
``ready`` or ``failed``.
"""

import asyncio
import logging
import re
import secrets
import uuid
from dataclasses import asdict
from datetime import datetime
from pathlib import Path
from typing import Annotated, Literal

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    File,
    Header,
    HTTPException,
    Request,
    UploadFile,
)
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from app.config import Settings, get_settings
from app.ingest.loaders import SUPPORTED_SUFFIXES
from app.ingest.pipeline import (
    IngestError,
    describe_failure,
    ingest_path,
    ingestible_files,
    source_label,
    upsert_document,
)

router = APIRouter(tags=["documents"])
log = logging.getLogger("constichat.documents")

DOCUMENT_COLUMNS = "id, title, source, status, chunk_count, error, created_at"


class DocumentOut(BaseModel):
    id: uuid.UUID
    title: str
    source: str  # where the file lives, relative to the repo, e.g. data/uploads/notes.pdf
    status: Literal["pending", "processing", "ready", "failed"]
    chunk_count: int
    error: str | None  # why it failed, when status is "failed"
    created_at: datetime
    uploaded: bool  # came in through the upload form (the Constitution did not)


class IngestedFile(BaseModel):
    source: str
    title: str | None = None
    total_chunks: int = 0
    added: int = 0  # new chunks embedded and stored
    removed: int = 0  # chunks whose text is gone from the file
    articles: int = 0  # Constitution articles stored for the citation panel
    seconds: float = 0
    error: str | None = None  # set when this file failed; the others still run


class IngestResult(BaseModel):
    documents: list[IngestedFile]


def require_uploads_enabled() -> None:
    """The public site is read-only: there is no sign-in, so anyone could change it."""
    if get_settings().SERVERLESS:
        raise HTTPException(403, "Documents can't be added or removed on the public site.")


# --- GET /documents ---------------------------------------------------------


@router.get("/documents")
async def get_documents(request: Request) -> list[DocumentOut]:
    rows = await list_documents(request.app.state.read_engine)
    return [to_document_out(row, get_settings()) for row in rows]


# --- POST /documents/upload --------------------------------------------------


@router.post("/documents/upload", status_code=202, dependencies=[Depends(require_uploads_enabled)])
async def upload_document(
    request: Request, background: BackgroundTasks, file: Annotated[UploadFile, File()]
) -> DocumentOut:
    settings = get_settings()
    state = request.app.state
    original = file.filename or ""
    name = safe_filename(original)

    if Path(name).suffix not in SUPPORTED_SUFFIXES:
        raise HTTPException(415, "Upload a PDF, Markdown (.md) or text (.txt) file.")
    max_bytes = settings.MAX_UPLOAD_MB * 1024 * 1024
    data = await file.read(max_bytes + 1)  # one byte more tells us it is too big
    if len(data) > max_bytes:
        raise HTTPException(413, f"The file is larger than {settings.MAX_UPLOAD_MB} MB.")
    if not data.strip():
        raise HTTPException(400, "The file is empty.")

    path = settings.uploads_dir / name
    source = source_label(path)
    existing = await find_document_by_source(state.read_engine, source)
    if existing and existing["status"] == "processing":
        raise HTTPException(409, f"{name} is still being processed. Try again when it's ready.")

    # Same file name as an earlier upload: the new file replaces it (ingestion
    # keeps unchanged chunks and swaps the rest).
    path.parent.mkdir(parents=True, exist_ok=True)
    await asyncio.to_thread(path.write_bytes, data)
    title = Path(original.replace("\\", "/")).stem.strip()[:200] or Path(name).stem
    document_id = await upsert_document(state.engine, title, source)
    background.add_task(ingest_upload, request.app, path, title)

    row = await get_document(state.read_engine, document_id)
    return to_document_out(row, settings)


async def ingest_upload(app, path: Path, title: str) -> None:
    """Runs after the upload response is sent. A failure is stored on the document row."""
    state = app.state
    try:
        report = await ingest_path(
            path,
            engine=state.engine,
            store=state.store,
            embeddings=state.embeddings,
            settings=get_settings(),
            title=title,
        )
        log.info(
            "Ingested %s: %d chunks (%d new) in %.1f s",
            report.source,
            report.total_chunks,
            report.added,
            report.seconds,
        )
    except IngestError as exc:  # a problem with the file, not with the server
        log.warning("Could not ingest %s: %s", path.name, exc)
    except Exception:
        log.exception("Ingesting %s failed", path.name)
    finally:
        state.answer_cache.clear()  # saved answers may not match the documents any more


# --- DELETE /documents/{id} --------------------------------------------------


@router.delete(
    "/documents/{document_id}", status_code=204, dependencies=[Depends(require_uploads_enabled)]
)
async def remove_document(document_id: uuid.UUID, request: Request) -> None:
    settings = get_settings()
    state = request.app.state
    row = await get_document(state.read_engine, str(document_id))
    if row is None:
        raise HTTPException(404, "That document doesn't exist (it may be deleted already).")
    if row["status"] == "processing":
        raise HTTPException(
            409, "This document is still being processed. Delete it once it's ready."
        )

    await delete_document(state.engine, settings, str(document_id))
    state.answer_cache.clear()
    # An uploaded file goes too. Files in data/raw stay: `make ingest` would
    # bring them back, which is how you restore the Constitution.
    if to_document_out(row, settings).uploaded:
        path = settings.uploads_dir / Path(row["source"]).name
        path.unlink(missing_ok=True)
    log.info("Deleted document %s (%s)", document_id, row["source"])


# --- POST /ingest --------------------------------------------------------------


def require_admin_token(x_admin_token: Annotated[str | None, Header()] = None) -> None:
    """Only someone who knows ADMIN_TOKEN (from backend/.env) may re-ingest."""
    expected = get_settings().ADMIN_TOKEN.get_secret_value()
    if not expected:
        raise HTTPException(503, "POST /ingest is switched off: set ADMIN_TOKEN in backend/.env.")
    if not x_admin_token:
        raise HTTPException(401, "Send the admin token in the X-Admin-Token header.")
    # compare_digest takes as long for a near miss as for a wild guess, so
    # response times give nothing away about the real token.
    if not secrets.compare_digest(x_admin_token.encode(), expected.encode()):
        raise HTTPException(403, "Wrong admin token.")


@router.post("/ingest", dependencies=[Depends(require_admin_token)])
async def ingest_raw_folder(request: Request) -> IngestResult:
    """Re-ingest every file in data/raw. Unchanged chunks are skipped, so this is quick."""
    settings = get_settings()
    state = request.app.state
    files = ingestible_files(settings.raw_dir) if settings.raw_dir.is_dir() else []
    results = []
    for path in files:
        try:
            report = await ingest_path(
                path,
                engine=state.engine,
                store=state.store,
                embeddings=state.embeddings,
                settings=settings,
            )
            results.append(IngestedFile(**asdict(report)))
        except Exception as exc:
            log.exception("Re-ingesting %s failed", path.name)
            results.append(IngestedFile(source=source_label(path), error=describe_failure(exc)))
    state.answer_cache.clear()
    return IngestResult(documents=results)


# --- Helpers -------------------------------------------------------------------

# Characters Windows forbids in file names, plus control characters. Everything
# else (including Bangla script, with its vowel signs) is kept as it is.
UNSAFE_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]+')


def safe_filename(name: str) -> str:
    """The file's own name, in characters that are safe on every OS.

    Drops any folder part, so "../../app/main.py" can't escape data/uploads.
    """
    name = Path(name.replace("\\", "/")).name
    stem, suffix = Path(name).stem, Path(name).suffix.lower()
    stem = UNSAFE_CHARS.sub("_", stem).strip(" ._") or "upload"
    return f"{stem[:100]}{suffix}"


def to_document_out(row: dict, settings: Settings) -> DocumentOut:
    uploads = source_label(settings.uploads_dir) + "/"
    return DocumentOut(**row, uploaded=row["source"].startswith(uploads))


async def list_documents(engine: AsyncEngine) -> list[dict]:
    async with engine.connect() as conn:
        result = await conn.execute(
            text(f"SELECT {DOCUMENT_COLUMNS} FROM documents ORDER BY created_at DESC")
        )
        return [dict(row) for row in result.mappings()]


async def get_document(engine: AsyncEngine, document_id: str) -> dict | None:
    async with engine.connect() as conn:
        result = await conn.execute(
            text(f"SELECT {DOCUMENT_COLUMNS} FROM documents WHERE id = :id"), {"id": document_id}
        )
        row = result.mappings().first()
        return dict(row) if row else None


async def find_document_by_source(engine: AsyncEngine, source: str) -> dict | None:
    async with engine.connect() as conn:
        result = await conn.execute(
            text(f"SELECT {DOCUMENT_COLUMNS} FROM documents WHERE source = :source"),
            {"source": source},
        )
        row = result.mappings().first()
        return dict(row) if row else None


async def delete_document(engine: AsyncEngine, settings: Settings, document_id: str) -> None:
    """Remove the document's chunks and its row together (one transaction).

    Its rows in ``articles`` go with it (ON DELETE CASCADE).
    """
    async with engine.begin() as conn:
        await conn.execute(
            text(f'DELETE FROM "{settings.vector_table}" WHERE document_id = :id'),
            {"id": document_id},
        )
        await conn.execute(text("DELETE FROM documents WHERE id = :id"), {"id": document_id})
