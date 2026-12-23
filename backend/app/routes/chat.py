"""POST /chat: answer a question about the Constitution, streamed as Server-Sent Events.

The response is a ``text/event-stream``. Events, in order:

    event: token     data: "Article 27 says"      (many: the answer, piece by piece)
    event: sources   data: [{"citation": "Art. 27", "article_no": "27", ...}]   (once)
    event: done      data: {"latency_ms": 2140, "cached": false, ...}           (once)

If something fails after the stream has started, an ``error`` event
(``{"status": 429|502|500, "message": "..."}``) replaces sources/done.
Too many questions from one IP get a plain HTTP 429 before any streaming.

Every answer is also saved to the ``chat_logs`` table.
"""

import json
import logging
import math
import time
import uuid
from collections.abc import AsyncIterable

import openai
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.sse import EventSourceResponse, ServerSentEvent
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from app.config import get_settings
from app.limits import AnswerCache, RateLimiter
from app.rag.chain import ChatTurn, RagChain
from app.rag.prompts import NO_DOCUMENTS_ANSWER
from app.rag.retrieval import to_sources
from app.tasks import run_in_background

router = APIRouter(tags=["chat"])
log = logging.getLogger("constichat.chat")

BUSY_MESSAGE = "The AI service is busy right now (rate limit). Please wait a minute and try again."
GATEWAY_MESSAGE = "The AI service returned an error. Please try again."
INTERNAL_MESSAGE = "Something went wrong while answering. Please try again."

SAVE_LOG_SQL = text(
    "INSERT INTO chat_logs (question, answer, sources, latency_ms) "
    "VALUES (:question, :answer, CAST(:sources AS jsonb), :latency_ms)"
)


class ChatRequest(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    history: list[ChatTurn] = Field(default_factory=list, max_length=40)
    # Search only these documents (ids from GET /documents). Empty: search all.
    document_ids: list[uuid.UUID] = Field(default_factory=list, max_length=50)


def client_ip(request: Request) -> str:
    # On Vercel every request arrives through its proxy, which puts the visitor's
    # address in X-Real-IP (and overwrites a faked one). Anywhere else anyone
    # could send that header, so use the direct peer address.
    if get_settings().SERVERLESS and (ip := request.headers.get("x-real-ip")):
        return ip
    return request.client.host if request.client else "unknown"


async def rate_limit(request: Request) -> None:
    """A dependency: runs before the stream starts, so it can still answer 429."""
    limiter: RateLimiter = request.app.state.limiter
    wait = limiter.check(client_ip(request))
    if wait:
        seconds = math.ceil(wait)
        raise HTTPException(
            status_code=429,
            detail=(
                f"You can ask {limiter.limit} questions per minute. "
                f"Please wait {seconds} seconds and try again."
            ),
            headers={"Retry-After": str(seconds)},
        )


@router.post("/chat", response_class=EventSourceResponse, dependencies=[Depends(rate_limit)])
async def chat(body: ChatRequest, request: Request) -> AsyncIterable[ServerSentEvent]:
    state = request.app.state
    rag: RagChain = state.rag
    cache: AnswerCache = state.answer_cache
    started = time.perf_counter()
    question = body.question.strip()
    document_ids = [str(i) for i in body.document_ids]
    # Cache only plain first questions: a follow-up depends on the conversation,
    # and a search limited to some documents can have a different answer.
    use_cache = not body.history and not document_ids

    cached = cache.get(question) if use_cache else None
    if cached:
        info = done_info(started, question, cached=True)
        await log_chat(state.engine, question, cached.answer, cached.sources, info["latency_ms"])
        yield ServerSentEvent(event="token", data=cached.answer)
        yield ServerSentEvent(event="sources", data=cached.sources)
        yield ServerSentEvent(event="done", data=info)
        return

    first_token_ms = None  # for the log line: where does the time go?
    try:
        standalone, chunks = await rag.prepare(question, body.history, document_ids)
        retrieval_ms = elapsed_ms(started)
        pieces: list[str] = []
        if not chunks:
            pieces.append(NO_DOCUMENTS_ANSWER)
            yield ServerSentEvent(event="token", data=NO_DOCUMENTS_ANSWER)
        else:
            async for piece in rag.stream_answer(standalone, chunks):
                if piece:  # the first chunk from the model is often empty
                    first_token_ms = first_token_ms or elapsed_ms(started)
                    pieces.append(piece)
                    yield ServerSentEvent(event="token", data=piece)
    except openai.RateLimitError:  # still 429 after all retries
        yield error_event(429, BUSY_MESSAGE)
        return
    except openai.APIError as exc:
        log.warning("Gateway error: %s", type(exc).__name__)
        yield error_event(502, GATEWAY_MESSAGE)
        return
    except Exception:
        log.exception("chat failed")
        yield error_event(500, INTERNAL_MESSAGE)
        return

    answer = "".join(pieces).strip()
    sources = to_sources(chunks)
    yield ServerSentEvent(event="sources", data=sources)

    info = done_info(started, standalone, cached=False)
    if use_cache and chunks and answer:
        cache.put(question, answer, sources)
    await log_chat(state.engine, question, answer, sources, info["latency_ms"])
    log.info(
        "chat: %d sources; retrieval %d ms, first token %s ms, total %d ms",
        len(sources),
        retrieval_ms,
        first_token_ms,
        info["latency_ms"],
    )
    yield ServerSentEvent(event="done", data=info)


def elapsed_ms(started: float) -> int:
    return int((time.perf_counter() - started) * 1000)


def done_info(started: float, standalone: str, *, cached: bool) -> dict:
    return {"latency_ms": elapsed_ms(started), "cached": cached, "standalone_question": standalone}


def error_event(status: int, message: str) -> ServerSentEvent:
    return ServerSentEvent(event="error", data={"status": status, "message": message})


async def log_chat(*row) -> None:
    """Save the chat log, in the background where that is possible.

    Saving takes a database round trip, which should not delay the "done"
    event. Vercel can pause a function once its response ends, though, so
    there we wait (the database is close by, so it is quick).
    """
    saving = save_chat_log(*row)
    if get_settings().SERVERLESS:
        await saving
    else:
        run_in_background(saving)


async def save_chat_log(
    engine: AsyncEngine, question: str, answer: str, sources: list[dict], latency_ms: int
) -> None:
    """One row per answered question. A failure here must not break the chat."""
    try:
        async with engine.begin() as conn:
            await conn.execute(
                SAVE_LOG_SQL,
                {
                    "question": question,
                    "answer": answer,
                    "sources": json.dumps(sources),
                    "latency_ms": latency_ms,
                },
            )
    except Exception:
        log.exception("Could not save the chat log")
