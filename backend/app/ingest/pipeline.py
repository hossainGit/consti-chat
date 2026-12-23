"""Idempotent ingestion: file -> chunks -> embeddings -> Postgres.

For each file:

1. Upsert its row in ``documents`` (found by ``source`` path), status ``processing``.
2. Parse and chunk it (the Constitution HTML has its own parser).
3. Compare the new chunks' ``content_hash`` values with what is stored:
   * hashes already stored are skipped (no embedding, no insert);
   * stored hashes that no longer exist (the file changed) are deleted;
   * only new chunks are embedded and inserted.
4. For the Constitution, refresh the ``articles`` table (full text per article).
5. Mark the document ``ready`` with its chunk count, or ``failed`` with a
   short reason in ``documents.error`` that the documents page shows.

Running it twice on an unchanged file therefore adds and removes nothing.
"""

import asyncio
import json
import logging
import math
import time
import uuid
from dataclasses import dataclass
from pathlib import Path

from langchain_core.embeddings import Embeddings
from langchain_postgres import PGVectorStore
from pypdf.errors import PdfReadError
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from app.config import REPO_DIR, Settings
from app.ingest.chunker import Chunk, DocInfo, chunk_articles, chunk_pages
from app.ingest.constitution_parser import Article, parse_constitution
from app.ingest.loaders import SUPPORTED_SUFFIXES, load_pages

log = logging.getLogger(__name__)

CONSTITUTION_TITLE = "Constitution of the People's Republic of Bangladesh"
HTML_SUFFIXES = {".html", ".htm"}
# langchain-postgres inserts one row per database round trip. Running a few
# slices at once (each on its own pooled connection) makes ingestion several
# times faster on a far-away database.
INSERT_CONCURRENCY = 8

NO_TEXT_MESSAGE = (
    "No text found in this file. A scanned PDF (pictures of pages) can't be read; "
    "use one with selectable text."
)
INTERRUPTED_MESSAGE = "The server restarted while this file was being processed. Upload it again."


class IngestError(Exception):
    """A problem with the file itself. The message is shown to the user as is."""


@dataclass
class IngestReport:
    document_id: str
    title: str
    source: str
    total_chunks: int
    added: int
    removed: int
    articles: int
    seconds: float


def ingestible_files(folder: Path) -> list[Path]:
    """Files in ``folder`` that ingestion understands (HTML, PDF, MD, TXT)."""
    allowed = HTML_SUFFIXES | SUPPORTED_SUFFIXES
    return sorted(p for p in folder.iterdir() if p.is_file() and p.suffix.lower() in allowed)


def chunk_id(document_id: str, chunk: Chunk) -> str:
    """Same document + same text -> same id, every time."""
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"{document_id}/{chunk.metadata['content_hash']}"))


def source_label(path: Path) -> str:
    """Stable, readable id for a file: its path relative to the repo, e.g. data/raw/x.pdf."""
    try:
        return path.resolve().relative_to(REPO_DIR).as_posix()
    except ValueError:
        return path.resolve().as_posix()


async def ingest_path(
    path: Path,
    *,
    engine: AsyncEngine,
    store: PGVectorStore,
    embeddings: Embeddings,
    settings: Settings,
    title: str | None = None,
) -> IngestReport:
    started = time.perf_counter()
    is_constitution = path.suffix.lower() in HTML_SUFFIXES
    title = title or (CONSTITUTION_TITLE if is_constitution else path.stem)
    source = source_label(path)
    document_id = await upsert_document(engine, title, source)
    doc = DocInfo(document_id=document_id, source=source, title=title)

    try:
        # Parsing a long PDF keeps the CPU busy for a while. In a worker
        # thread it can't hold up the server's other requests (chat answers).
        articles, chunks = await asyncio.to_thread(parse_file, path, doc, settings)
        added, removed = await _sync_chunks(engine, store, embeddings, settings, doc, chunks)
        stored_articles = await _replace_articles(engine, document_id, articles) if articles else 0
        await _set_status(engine, document_id, "ready", len(chunks))
    except Exception as exc:
        await _set_status(engine, document_id, "failed", None, error=describe_failure(exc))
        raise

    return IngestReport(
        document_id=document_id,
        title=title,
        source=source,
        total_chunks=len(chunks),
        added=added,
        removed=removed,
        articles=stored_articles,
        seconds=round(time.perf_counter() - started, 1),
    )


def parse_file(path: Path, doc: DocInfo, settings: Settings) -> tuple[list[Article], list[Chunk]]:
    """Parse and chunk one file. Returns (articles, chunks); articles only for the Constitution."""
    articles: list[Article] = []
    if path.suffix.lower() in HTML_SUFFIXES:
        articles = parse_constitution(path.read_text(encoding="utf-8"))
        chunks = chunk_articles(articles, doc, settings)
    else:
        chunks = chunk_pages(load_pages(path), doc, settings)
    if not chunks:
        raise IngestError(NO_TEXT_MESSAGE)
    return articles, chunks


def describe_failure(exc: Exception) -> str:
    """A reason for a failed ingestion that makes sense to the person who uploaded the file."""
    if isinstance(exc, IngestError):
        return str(exc)
    if isinstance(exc, PdfReadError):
        return "This PDF couldn't be read. It may be damaged or protected by a password."
    return "Something went wrong while processing this file. The server log has the details."


async def upsert_document(engine: AsyncEngine, title: str, source: str) -> str:
    """Create the document's row, or reset an existing one to ``processing``. Returns its id."""
    async with engine.begin() as conn:
        result = await conn.execute(
            text(
                "INSERT INTO documents (title, source, status)"
                " VALUES (:title, :source, 'processing')"
                " ON CONFLICT (source) DO UPDATE SET title = EXCLUDED.title,"
                " status = 'processing', error = NULL"
                " RETURNING id"
            ),
            {"title": title, "source": source},
        )
        return str(result.scalar_one())


async def _set_status(
    engine: AsyncEngine,
    document_id: str,
    status: str,
    chunk_count: int | None,
    *,
    error: str | None = None,
) -> None:
    async with engine.begin() as conn:
        await conn.execute(
            text(
                "UPDATE documents SET status = :status, error = :error,"
                " chunk_count = COALESCE(:chunk_count, chunk_count) WHERE id = :id"
            ),
            {"status": status, "error": error, "chunk_count": chunk_count, "id": document_id},
        )


async def fail_interrupted(engine: AsyncEngine) -> int:
    """At startup: a file still ``processing`` was cut off by a restart. Mark it failed.

    Uploads are ingested inside the server process, so after a restart
    nothing is still working on them. Returns how many documents were marked.
    """
    async with engine.begin() as conn:
        result = await conn.execute(
            text(
                "UPDATE documents SET status = 'failed', error = :error"
                " WHERE status IN ('pending', 'processing')"
            ),
            {"error": INTERRUPTED_MESSAGE},
        )
        return result.rowcount


async def _sync_chunks(
    engine: AsyncEngine,
    store: PGVectorStore,
    embeddings: Embeddings,
    settings: Settings,
    doc: DocInfo,
    chunks: list[Chunk],
) -> tuple[int, int]:
    """Make the stored chunks of ``doc`` match ``chunks``. Returns (added, removed)."""
    table = settings.vector_table
    async with engine.connect() as conn:
        result = await conn.execute(
            text(f'SELECT content_hash FROM "{table}" WHERE document_id = :id'),
            {"id": doc.document_id},
        )
        stored = set(result.scalars())

    wanted = {c.metadata["content_hash"]: c for c in chunks}
    stale = stored - wanted.keys()
    new = [c for h, c in wanted.items() if h not in stored]

    if stale:
        async with engine.begin() as conn:
            await conn.execute(
                text(
                    f'DELETE FROM "{table}" WHERE document_id = :id AND content_hash = ANY(:hashes)'
                ),
                {"id": doc.document_id, "hashes": list(stale)},
            )

    if new:
        texts = [c.text for c in new]
        vectors = await embeddings.aembed_documents(texts)
        if len(vectors[0]) != settings.EMBEDDING_DIM:
            raise ValueError(
                f"Embedding model returned {len(vectors[0])} numbers, "
                f"but the table expects {settings.EMBEDDING_DIM} (EMBEDDING_DIM)"
            )
        metadatas = [c.metadata for c in new]
        ids = [chunk_id(doc.document_id, c) for c in new]
        size = math.ceil(len(new) / INSERT_CONCURRENCY)
        await asyncio.gather(
            *(
                store.aadd_embeddings(
                    texts[i : i + size],
                    vectors[i : i + size],
                    metadatas[i : i + size],
                    ids[i : i + size],
                )
                for i in range(0, len(new), size)
            )
        )
    return len(new), len(stale)


async def _replace_articles(engine: AsyncEngine, document_id: str, articles: list[Article]) -> int:
    """Store the full text of every numbered article (one transaction). Returns the row count."""
    rows = [
        {
            "document_id": document_id,
            "article_no": a.article_no,
            "part": a.part,
            "article_title": a.article_title,
            "body": a.body,
            "notes": json.dumps(a.amendment_notes),
            "position": a.position,
        }
        for a in articles
        if a.article_no  # unnumbered omitted provisions exist only as chunks
    ]
    async with engine.begin() as conn:
        await conn.execute(
            text("DELETE FROM articles WHERE document_id = :id"), {"id": document_id}
        )
        await conn.execute(
            text(
                "INSERT INTO articles (document_id, article_no, part, article_title, body,"
                " amendment_notes, position) VALUES (:document_id, :article_no, :part,"
                " :article_title, :body, CAST(:notes AS jsonb), :position)"
            ),
            rows,
        )
    return len(rows)
