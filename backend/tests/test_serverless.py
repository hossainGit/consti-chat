"""What changes when SERVERLESS is on, as it is for the public site on Vercel."""

import asyncio
import uuid
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.config import Settings
from app.prefix import PathPrefix
from app.routes import chat, documents, health


@pytest.fixture
def client(monkeypatch):
    settings = Settings(_env_file=None, SERVERLESS=True)
    app = FastAPI()
    app.add_middleware(PathPrefix, prefix="/api")  # as in vercel_app.py
    for module in (chat, documents, health):
        monkeypatch.setattr(module, "get_settings", lambda: settings)
        app.include_router(module.router)
    app.state.http = None
    return TestClient(app)


def test_uploads_are_refused(client):
    response = client.post("/api/documents/upload", files={"file": ("a.txt", b"hi", "text/plain")})
    assert response.status_code == 403


def test_deletes_are_refused(client):
    assert client.delete(f"/api/documents/{uuid.uuid4()}").status_code == 403


def test_ingest_is_off_without_an_admin_token(client):
    assert client.post("/api/ingest").status_code == 503


def test_health_gives_no_details(client, monkeypatch):
    async def check(_):
        return {"ok": True, "key": "abcdefgh...", "postgres": "17"}

    monkeypatch.setattr(health, "_check_database", check)
    monkeypatch.setattr(health, "_check_gateway", check)
    body = client.get("/api/health").json()
    assert body["database"] == body["gateway"] == {"ok": True}


def test_rate_limit_uses_the_visitors_address(client):
    request = SimpleNamespace(
        headers={"x-real-ip": "203.0.113.7"}, client=SimpleNamespace(host="10.0.0.1")
    )
    assert chat.client_ip(request) == "203.0.113.7"


async def _save(saved, *row):
    saved.append(row)


def test_chat_log_is_saved_before_the_response_ends(client, monkeypatch):
    saved = []
    monkeypatch.setattr(chat, "save_chat_log", lambda *row: _save(saved, *row))
    asyncio.run(chat.log_chat(None, "q", "a", [], 1))
    assert saved == [(None, "q", "a", [], 1)]
