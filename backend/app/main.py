"""FastAPI application: startup work, CORS and routes.

Run it (from backend/) with:
    uv run uvicorn app.main:app --port 8000 --loop asyncio:SelectorEventLoop
The ``--loop`` flag is required on Windows (see app/db.py) and harmless elsewhere.
"""

import logging
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings, mask
from app.db import (
    autocommit,
    create_engine,
    create_pg_engine,
    create_vector_store,
    ensure_vector_table,
    run_migrations,
)
from app.embeddings import get_embeddings
from app.ingest.pipeline import fail_interrupted
from app.limits import AnswerCache, RateLimiter
from app.llm import get_chat_model
from app.rag.chain import RagChain
from app.rag.retrieval import retrieve
from app.routes import articles, chat, documents, health

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("constichat")


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Runs once at startup (before ``yield``) and once at shutdown (after)."""
    settings = get_settings()
    log.info(
        "Starting: chat model=%s, embeddings=%s, gateway key=%s",
        settings.CHAT_MODEL,
        settings.vector_table,
        mask(settings.EXPLABS_API_KEY),
    )
    engine = create_engine(settings)
    pg_engine = create_pg_engine(engine)

    applied = await run_migrations(engine)  # also runs CREATE EXTENSION vector
    log.info("Migrations applied this start: %s", applied or "none (up to date)")
    await ensure_vector_table(engine, pg_engine, settings)
    # Serverless copies start all the time and never ingest. One of them must not
    # mark a file as failed while your own computer is still processing it.
    if not settings.SERVERLESS and (interrupted := await fail_interrupted(engine)):
        log.warning("%d upload(s) were cut off by the last restart; marked failed", interrupted)

    # Loading the embedding model takes a moment, so do it once, here.
    embeddings = get_embeddings(settings)
    store = await create_vector_store(pg_engine, settings, embeddings)
    # Warm-up search: the first one loads the embedding model and opens the
    # database connections, which took ~6 s extra. Better here than for the
    # first user.
    await retrieve(store, settings, "warm up")

    app.state.engine = engine  # transactions: for writes that belong together
    app.state.read_engine = autocommit(engine)  # same pool, fewer round trips for reads
    app.state.pg_engine = pg_engine
    app.state.embeddings = embeddings  # uploads are embedded with the same model
    app.state.store = store
    app.state.rag = RagChain(store=store, settings=settings, llm=get_chat_model(settings))
    app.state.limiter = RateLimiter(limit=settings.CHAT_RATE_LIMIT_PER_MINUTE)
    app.state.answer_cache = AnswerCache(ttl_seconds=settings.ANSWER_CACHE_TTL_SECONDS)
    # One HTTP client for the whole app: it keeps connections open, so only
    # the first request pays for the TLS handshake.
    app.state.http = httpx.AsyncClient(timeout=15)
    yield
    await app.state.http.aclose()
    await engine.dispose()


app = FastAPI(title="ConstiChat API", version="0.1.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=get_settings().CORS_ORIGINS,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health.router)
app.include_router(chat.router)
app.include_router(articles.router)
app.include_router(documents.router)
