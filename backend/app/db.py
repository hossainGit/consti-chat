"""Database setup: engine, migrations and the vector table.

One SQLAlchemy ``AsyncEngine`` (psycopg3 driver) is shared by our own SQL
(migrations, documents, chat_logs, articles) and by langchain-postgres'
``PGEngine``/``PGVectorStore``. ``PGEngine.from_engine()`` wraps it without
starting a background thread, so everything runs on the app's event loop.

Windows note: psycopg's async mode does not work on Windows' default
"Proactor" event loop. The API therefore runs uvicorn with
``--loop asyncio:SelectorEventLoop``, and scripts use :func:`run_async`.
"""

import asyncio
import logging
import re
from collections.abc import Coroutine
from typing import Any

from langchain_core.embeddings import Embeddings
from langchain_postgres import Column, PGEngine, PGVectorStore
from langchain_postgres.v2.hybrid_search_config import (
    HybridSearchConfig,
    reciprocal_rank_fusion,
)
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from app.config import BACKEND_DIR, Settings

log = logging.getLogger(__name__)

MIGRATIONS_DIR = BACKEND_DIR / "migrations"

# Metadata that gets its own (indexable, filterable) column in the vector
# table. Anything else in a chunk's metadata, such as amendment_notes, goes
# into the JSON column ``langchain_metadata``.
METADATA_COLUMNS = [
    "document_id",
    "source",
    "doc_title",
    "part",
    "article_no",
    "article_title",
    "page",
    "chunk_index",
    "content_hash",
]
_COLUMN_TYPES = {"page": "INTEGER", "chunk_index": "INTEGER"}  # the rest are TEXT


def run_async[T](coro: Coroutine[Any, Any, T]) -> T:
    """``asyncio.run`` with an event loop that psycopg supports on every OS."""
    return asyncio.run(coro, loop_factory=asyncio.SelectorEventLoop)


def create_engine(settings: Settings) -> AsyncEngine:
    """Create the connection pool.

    ``pool_pre_ping`` matters on Neon: when the compute scales to zero, idle
    connections are closed, and pre-ping quietly replaces them.
    """
    return create_async_engine(
        settings.sqlalchemy_url,
        pool_size=5,
        max_overflow=5,
        pool_pre_ping=True,
        pool_recycle=300,
    )


def autocommit(engine: AsyncEngine) -> AsyncEngine:
    """The same pool, but every statement commits on its own (no transaction).

    By default each checkout opens a transaction: BEGIN before the first
    query and ROLLBACK when the connection goes back to the pool. Those are
    two extra network round trips, and at ~340 ms each to Neon in us-east-1
    they doubled search time (2.3 s -> 1.2 s without them). Use this for
    single read queries; keep ``engine.begin()`` for writes that must happen
    together.
    """
    return engine.execution_options(isolation_level="AUTOCOMMIT")


def create_pg_engine(engine: AsyncEngine) -> PGEngine:
    """Wrap our engine for langchain-postgres (no background thread/loop).

    Autocommit is safe here: the library runs every query on a connection of
    its own and commits each insert by itself anyway.
    """
    return PGEngine.from_engine(autocommit(engine))


async def run_migrations(engine: AsyncEngine) -> list[str]:
    """Enable pgvector and apply any new ``migrations/*.sql`` files, in order.

    Applied file names are remembered in ``schema_migrations``, so each file
    runs exactly once. ``--`` comments are removed first, then the file is
    split on ``;``. So keep migration files simple: no semicolons inside a
    statement (for example in a string literal or a function body).
    """
    applied_now: list[str] = []
    async with engine.begin() as conn:  # one transaction: all or nothing
        await conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
        await conn.execute(
            text(
                "CREATE TABLE IF NOT EXISTS schema_migrations ("
                " filename TEXT PRIMARY KEY,"
                " applied_at TIMESTAMPTZ NOT NULL DEFAULT now())"
            )
        )
        result = await conn.execute(text("SELECT filename FROM schema_migrations"))
        already_applied = set(result.scalars())

        for path in sorted(MIGRATIONS_DIR.glob("*.sql")):
            if path.name in already_applied:
                continue
            for statement in split_sql(path.read_text(encoding="utf-8")):
                await conn.execute(text(statement))
            await conn.execute(
                text("INSERT INTO schema_migrations (filename) VALUES (:f)"),
                {"f": path.name},
            )
            applied_now.append(path.name)
    return applied_now


def split_sql(sql: str) -> list[str]:
    """Split a migration file into statements, dropping ``--`` comments.

    Comments go first because they may contain semicolons themselves.
    """
    without_comments = re.sub(r"--[^\n]*", "", sql)
    return [s.strip() for s in without_comments.split(";") if s.strip()]


RRF_K = 60  # the usual reciprocal-rank-fusion constant: score = 1 / (60 + rank)


def hybrid_search_config(
    settings: Settings, *, fts_query: str = "", vector_k: int = 8, keyword_k: int = 8
) -> HybridSearchConfig:
    """Vector search (k=8) + Postgres full-text search (k=8), merged with
    reciprocal rank fusion, keeping the top 5. All of this runs inside
    langchain-postgres; we only configure it here.

    Make a new config for every search and pass the keyword text as
    ``fts_query``. The library writes into the config it is given (the
    first query's text and the result count), so a config shared between
    requests would leak one question's keywords into the next search.
    """
    return HybridSearchConfig(
        tsv_column="content_tsv",
        tsv_lang="pg_catalog.english",
        fts_query=fts_query,
        fusion_function=reciprocal_rank_fusion,
        fusion_function_parameters={"rrf_k": RRF_K, "fetch_top_k": 5},
        primary_top_k=vector_k,  # vector search candidates
        secondary_top_k=keyword_k,  # full-text search candidates
        index_name=f"{settings.vector_table}_tsv_idx",
    )


async def ensure_vector_table(engine: AsyncEngine, pg_engine: PGEngine, settings: Settings) -> bool:
    """Create the vector table and its full-text index if missing. True if created.

    No vector (HNSW) index: with a few hundred chunks an exact scan is fast
    and gives exact results. Add one if the table grows to many thousands.
    """
    table = settings.vector_table
    created = False
    if not await table_exists(engine, table):
        await pg_engine.ainit_vectorstore_table(
            table_name=table,
            vector_size=settings.EMBEDDING_DIM,
            metadata_columns=[
                Column(name, _COLUMN_TYPES.get(name, "TEXT")) for name in METADATA_COLUMNS
            ],
            hybrid_search_config=hybrid_search_config(settings),
        )
        log.info("Created vector table %s", table)
        created = True
    # GIN index makes the full-text half of hybrid search fast.
    async with engine.begin() as conn:
        await conn.execute(
            text(
                f'CREATE INDEX IF NOT EXISTS "{table}_tsv_idx" ON "{table}" USING GIN (content_tsv)'
            )
        )
    return created


async def create_vector_store(
    pg_engine: PGEngine, settings: Settings, embeddings: Embeddings
) -> PGVectorStore:
    """The LangChain vector store over our table, with hybrid search switched on."""
    return await PGVectorStore.create(
        engine=pg_engine,
        table_name=settings.vector_table,
        embedding_service=embeddings,
        metadata_columns=METADATA_COLUMNS,
        hybrid_search_config=hybrid_search_config(settings),
    )


async def table_exists(engine: AsyncEngine, table: str) -> bool:
    async with engine.connect() as conn:
        result = await conn.execute(text("SELECT to_regclass(:t) IS NOT NULL"), {"t": table})
        return bool(result.scalar())
