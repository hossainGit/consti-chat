"""Tests for POST /chat (Server-Sent Events) with a fake RAG chain: no database, no model."""

import json

import httpx
import openai
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.limits import AnswerCache, RateLimiter
from app.rag.prompts import NO_DOCUMENTS_ANSWER
from app.rag.retrieval import RetrievedChunk
from app.routes import chat as chat_route

ART_27 = RetrievedChunk(
    id="c1",
    text="Article 27: Equality before law\nPart III\n\n27. All citizens are equal before law.",
    metadata={
        "article_no": "27",
        "article_title": "Equality before law",
        "part": "Part III",
        "doc_title": "Constitution",
        "page": None,
    },
    score=1.0,
    match="named",
)


class FakeRag:
    def __init__(self, pieces=("", "All citizens ", "are equal [Art. 27]."), chunks=(ART_27,)):
        self.pieces, self.chunks = pieces, list(chunks)
        self.error: Exception | None = None
        self.prepared: list[str] = []
        self.document_ids: list[list[str]] = []

    async def prepare(self, question, history, document_ids=()):
        self.prepared.append(question)
        self.document_ids.append(list(document_ids))
        return f"standalone: {question}" if history else question, self.chunks

    async def stream_answer(self, standalone, chunks):
        if self.error:
            raise self.error
        for piece in self.pieces:
            yield piece


@pytest.fixture
def setup(monkeypatch):
    app = FastAPI()
    app.include_router(chat_route.router)
    app.state.rag = FakeRag()
    app.state.limiter = RateLimiter(limit=3)
    app.state.answer_cache = AnswerCache(ttl_seconds=60)
    app.state.engine = None
    saved = []
    # record what would be written to chat_logs instead of touching a database
    monkeypatch.setattr(chat_route, "save_chat_log", lambda *args: saved.append(args))
    monkeypatch.setattr(chat_route, "run_in_background", lambda _: None)
    return TestClient(app), app, saved


def events(response) -> list[tuple[str, object]]:
    """Parse an SSE body into (event, data) pairs."""
    parsed = []
    for block in response.text.strip().split("\n\n"):
        fields = dict(line.split(": ", 1) for line in block.splitlines() if ": " in line)
        if "event" in fields:
            parsed.append((fields["event"], json.loads(fields["data"])))
    return parsed


def ask(client, question="What does Article 27 say?", history=()):
    return client.post("/chat", json={"question": question, "history": list(history)})


def test_streams_tokens_then_sources_then_done(setup):
    client, _, saved = setup
    response = ask(client)
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    got = events(response)
    assert [e for e, _ in got] == ["token", "token", "sources", "done"]  # empty piece skipped
    assert "".join(d for e, d in got if e == "token") == "All citizens are equal [Art. 27]."
    sources = got[2][1]
    assert sources[0]["citation"] == "Art. 27" and sources[0]["score"] == 1.0
    assert got[3][1]["cached"] is False
    question, answer, logged_sources, _latency = saved[0][1:]
    assert (question, answer) == ("What does Article 27 say?", "All citizens are equal [Art. 27].")
    assert logged_sources == sources


def test_repeated_question_comes_from_the_cache(setup):
    client, app, saved = setup
    ask(client)
    got = events(ask(client, "  what does ARTICLE 27 say? "))
    assert [e for e, _ in got] == ["token", "sources", "done"]
    assert got[0][1] == "All citizens are equal [Art. 27]."
    assert got[2][1]["cached"] is True
    assert len(app.state.rag.prepared) == 1  # the second question never reached the chain
    assert len(saved) == 2  # cached answers are logged too


def test_follow_ups_are_never_cached(setup):
    client, app, _ = setup
    history = [{"role": "user", "content": "Tell me about Article 27"}]
    for _ in range(2):
        event, info = events(ask(client, "And article 28?", history))[-1]
        assert event == "done" and info["cached"] is False
    assert info["standalone_question"] == "standalone: And article 28?"
    assert len(app.state.rag.prepared) == 2


def test_too_many_questions_get_http_429(setup):
    client, _, _ = setup
    for i in range(3):
        assert ask(client, f"question {i}").status_code == 200
    response = ask(client, "one too many")
    assert response.status_code == 429
    assert int(response.headers["Retry-After"]) > 0
    assert "3 questions per minute" in response.json()["detail"]


def test_gateway_rate_limit_becomes_an_error_event(setup):
    client, app, saved = setup
    fake_response = httpx.Response(429, request=httpx.Request("POST", "https://gateway/x"))
    app.state.rag.error = openai.RateLimitError("busy", response=fake_response, body=None)
    got = events(ask(client))
    assert got == [("error", {"status": 429, "message": chat_route.BUSY_MESSAGE})]
    assert saved == [] and app.state.answer_cache.get("What does Article 27 say?") is None


def test_no_documents_answer_when_nothing_is_ingested(setup):
    client, app, _ = setup
    app.state.rag.chunks = []
    got = events(ask(client))
    assert got[0] == ("token", NO_DOCUMENTS_ANSWER)
    assert got[1] == ("sources", [])


def test_empty_question_is_rejected(setup):
    client, _, _ = setup
    assert ask(client, "").status_code == 422


DOC_ID = "6f1c2a43-8a8e-4d55-9a2f-0d7f3c1e9b10"


def test_document_ids_reach_retrieval_and_skip_the_cache(setup):
    client, app, _ = setup
    body = {"question": "What does Article 27 say?", "document_ids": [DOC_ID]}
    for _ in range(2):
        event, info = events(client.post("/chat", json=body))[-1]
        assert event == "done" and info["cached"] is False
    assert app.state.rag.document_ids == [[DOC_ID], [DOC_ID]]
    assert app.state.answer_cache.get("What does Article 27 say?") is None


def test_document_ids_must_be_ids(setup):
    client, _, _ = setup
    body = {"question": "What does Article 27 say?", "document_ids": ["../etc"]}
    assert client.post("/chat", json=body).status_code == 422
