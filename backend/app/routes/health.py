"""GET /health: is the database reachable, and does the gateway accept our key?"""

import asyncio

import httpx
from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app.config import get_settings, mask

router = APIRouter(tags=["health"])


@router.get("/health")
async def health(request: Request) -> JSONResponse:
    settings = get_settings()
    # Run both checks at the same time; neither depends on the other.
    database, gateway = await asyncio.gather(
        _check_database(request), _check_gateway(request.app.state.http)
    )
    ok = database["ok"] and gateway["ok"]
    if settings.SERVERLESS:  # public: no key prefix, versions or error details
        database, gateway = {"ok": database["ok"]}, {"ok": gateway["ok"]}
    body = {
        "status": "ok" if ok else "degraded",
        "database": database,
        "gateway": gateway,
        "chat_model": settings.CHAT_MODEL,
        "embeddings": {
            "provider": settings.EMBEDDINGS_PROVIDER,
            "dimension": settings.EMBEDDING_DIM,
            "table": settings.vector_table,
        },
    }
    return JSONResponse(body, status_code=200 if ok else 503)


# One query instead of three: every round trip to the database costs time.
DATABASE_SQL = text(
    "SELECT current_setting('server_version') AS pg,"
    " (SELECT extversion FROM pg_extension WHERE extname = 'vector') AS pgvector,"
    " to_regclass(:table) IS NOT NULL AS vector_table_exists"
)


async def _check_database(request: Request) -> dict:
    try:
        async with request.app.state.read_engine.connect() as conn:
            row = (await conn.execute(DATABASE_SQL, {"table": get_settings().vector_table})).one()
        return {
            "ok": True,
            "postgres": row.pg,
            "pgvector": row.pgvector,
            "vector_table_exists": row.vector_table_exists,
        }
    except Exception as exc:  # report the problem instead of crashing /health
        return {"ok": False, "error": f"{type(exc).__name__}: {exc}"[:300]}


async def _check_gateway(client: httpx.AsyncClient) -> dict:
    """List models with our key. This costs nothing and needs no tokens."""
    settings = get_settings()
    key = settings.EXPLABS_API_KEY.get_secret_value()
    if not key:
        return {"ok": False, "error": "EXPLABS_API_KEY is not set"}
    try:
        resp = await client.get(
            f"{settings.EXPLABS_BASE_URL}/models",
            headers={"Authorization": f"Bearer {key}"},
        )
        if resp.status_code != 200:
            return {"ok": False, "key": mask(key), "error": f"HTTP {resp.status_code}"}
        ids = {m["id"] for m in resp.json().get("data", [])}
        return {
            "ok": True,
            "key": mask(key),
            "model_count": len(ids),
            "chat_model_listed": settings.CHAT_MODEL in ids,
        }
    except httpx.HTTPError as exc:
        return {"ok": False, "key": mask(key), "error": f"{type(exc).__name__}: {exc}"[:300]}
