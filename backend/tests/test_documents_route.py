"""Tests for the documents routes and POST /ingest: no database, no embedding model.

The SQL helpers and the ingestion pipeline are swapped for small fakes that
record what the routes asked them to do. Files go to a temporary folder.
"""

import uuid
from datetime import UTC, datetime
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.config import Settings
from app.ingest.pipeline import NO_TEXT_MESSAGE, IngestError, IngestReport
from app.limits import AnswerCache
from app.routes import documents as route

ADMIN_TOKEN = "test-admin-token"
NOTES = b"Some notes about Article 27."


class FakeDocumentsTable:
    """Stands in for the ``documents`` table."""

    def __init__(self):
        self.rows: dict[str, dict] = {}
        self.deleted: list[str] = []

    def add(self, source: str, *, title="notes", status="ready") -> dict:
        row = {
            "id": uuid.uuid4(),
            "title": title,
            "source": source,
            "status": status,
            "chunk_count": 3,
            "error": None,
            "created_at": datetime.now(UTC),
        }
        self.rows[str(row["id"])] = row
        return row

    def by_source(self, source: str) -> dict | None:
        return next((r for r in self.rows.values() if r["source"] == source), None)


@pytest.fixture
def env(tmp_path, monkeypatch):
    settings = Settings(
        _env_file=None,  # tests must not depend on the developer's .env files
        ADMIN_TOKEN=ADMIN_TOKEN,
        DATA_DIR=tmp_path,
        MAX_UPLOAD_MB=1,
    )
    table = FakeDocumentsTable()
    ingested: list[tuple[str, str | None]] = []  # (file name, title) per ingest_path call

    async def upsert_document(engine, title, source):
        row = table.by_source(source) or table.add(source)
        row.update(title=title, status="processing", error=None)
        return str(row["id"])

    async def ingest_path(path, *, title=None, **_):
        ingested.append((path.name, title))
        if "scan" in path.name:
            raise IngestError(NO_TEXT_MESSAGE)
        source = route.source_label(path)
        return IngestReport("id", title or path.stem, source, 3, 3, 0, 0, 0.1)

    async def list_documents(engine):
        return list(table.rows.values())

    async def get_document(engine, document_id):
        return table.rows.get(document_id)

    async def find_document_by_source(engine, source):
        return table.by_source(source)

    async def delete_document(engine, settings, document_id):
        table.deleted.append(document_id)
        table.rows.pop(document_id)

    for name, fake in {
        "get_settings": lambda: settings,
        "upsert_document": upsert_document,
        "ingest_path": ingest_path,
        "list_documents": list_documents,
        "get_document": get_document,
        "find_document_by_source": find_document_by_source,
        "delete_document": delete_document,
    }.items():
        monkeypatch.setattr(route, name, fake)

    app = FastAPI()
    app.include_router(route.router)
    app.state.engine = app.state.read_engine = app.state.store = app.state.embeddings = None
    app.state.answer_cache = AnswerCache(ttl_seconds=60)
    return SimpleNamespace(
        client=TestClient(app), app=app, settings=settings, table=table, ingested=ingested
    )


def upload(env, name="notes.txt", content=NOTES):
    return env.client.post("/documents/upload", files={"file": (name, content, "text/plain")})


def label(env, folder, name):
    """The ``source`` the pipeline would store for data/<folder>/<name>."""
    return route.source_label(getattr(env.settings, folder) / name)


# --- upload -----------------------------------------------------------------


def test_upload_saves_the_file_and_ingests_it_in_the_background(env):
    env.app.state.answer_cache.put("old question", "old answer", [])
    response = upload(env, "My Notes.TXT")
    assert response.status_code == 202
    body = response.json()
    assert (body["title"], body["status"], body["uploaded"]) == ("My Notes", "processing", True)
    assert (env.settings.uploads_dir / "My Notes.txt").read_bytes() == NOTES
    assert env.ingested == [("My Notes.txt", "My Notes")]
    assert env.app.state.answer_cache.get("old question") is None  # documents changed


@pytest.mark.parametrize(
    "name, content, status",
    [
        ("report.docx", NOTES, 415),
        ("no-extension", NOTES, 415),
        ("notes.txt", b"", 400),
        ("notes.txt", b"  \n ", 400),
        ("big.txt", b"x" * (1024 * 1024 + 1), 413),  # MAX_UPLOAD_MB is 1 here
    ],
)
def test_upload_rejects_unusable_files(env, name, content, status):
    response = upload(env, name, content)
    assert response.status_code == status
    assert response.json()["detail"]  # a message the page can show
    assert env.ingested == [] and not env.settings.uploads_dir.exists()


def test_upload_cannot_write_outside_the_uploads_folder(env):
    assert upload(env, "../../evil.txt").status_code == 202
    assert [p.name for p in env.settings.uploads_dir.iterdir()] == ["evil.txt"]
    assert not (env.settings.DATA_DIR.parent / "evil.txt").exists()


def test_upload_waits_while_the_same_file_is_processing(env):
    env.table.add(label(env, "uploads_dir", "notes.txt"), status="processing")
    assert upload(env).status_code == 409
    assert env.ingested == []


def test_a_failed_ingestion_does_not_break_the_upload_response(env):
    response = upload(env, "scan.txt")
    assert response.status_code == 202  # the reason is stored on the row, not raised
    assert env.ingested == [("scan.txt", "scan")]


@pytest.mark.parametrize(
    "given, expected",
    [
        ("notes.txt", "notes.txt"),
        ("Report FINAL.PDF", "Report FINAL.pdf"),
        ("../../app/main.md", "main.md"),
        ("C:\\Users\\me\\a b.txt", "a b.txt"),
        ('we<ird>:"na|me?.md', "we_ird_na_me.md"),
        ("আমার নোট.txt", "আমার নোট.txt"),  # Bangla names stay readable
        (".txt", "txt"),
        ("", "upload"),
    ],
)
def test_safe_filename(given, expected):
    assert route.safe_filename(given) == expected


# --- list and delete ------------------------------------------------------------


def test_list_marks_which_documents_were_uploaded(env):
    env.table.add(label(env, "raw_dir", "constitution_en.html"), title="Constitution")
    env.table.add(label(env, "uploads_dir", "notes.txt"), title="notes")
    got = env.client.get("/documents").json()
    assert {d["title"]: d["uploaded"] for d in got} == {"Constitution": False, "notes": True}


def test_delete_removes_an_upload_with_its_file(env):
    path = env.settings.uploads_dir / "notes.txt"
    path.parent.mkdir(parents=True)
    path.write_bytes(NOTES)
    row = env.table.add(label(env, "uploads_dir", "notes.txt"))
    env.app.state.answer_cache.put("q", "a", [])

    assert env.client.delete(f"/documents/{row['id']}").status_code == 204
    assert env.table.deleted == [str(row["id"])]
    assert not path.exists()
    assert env.app.state.answer_cache.get("q") is None


def test_delete_keeps_files_in_data_raw(env):
    path = env.settings.raw_dir / "constitution_en.html"
    path.parent.mkdir(parents=True)
    path.write_text("<html></html>")
    row = env.table.add(label(env, "raw_dir", "constitution_en.html"))
    assert env.client.delete(f"/documents/{row['id']}").status_code == 204
    assert path.exists()  # `make ingest` can bring it back


def test_delete_refuses_unknown_busy_and_malformed_ids(env):
    busy = env.table.add(label(env, "uploads_dir", "notes.txt"), status="processing")
    assert env.client.delete(f"/documents/{uuid.uuid4()}").status_code == 404
    assert env.client.delete(f"/documents/{busy['id']}").status_code == 409
    assert env.client.delete("/documents/not-an-id").status_code == 422
    assert env.table.deleted == []


# --- POST /ingest -----------------------------------------------------------------


def test_ingest_needs_the_admin_token(env):
    assert env.client.post("/ingest").status_code == 401
    assert env.client.post("/ingest", headers={"X-Admin-Token": "wrong"}).status_code == 403
    env.settings.ADMIN_TOKEN = SecretStr("")  # no token configured: switched off for everyone
    assert env.client.post("/ingest", headers={"X-Admin-Token": ""}).status_code == 503
    assert env.ingested == []


def test_ingest_reingests_every_supported_file_in_data_raw(env):
    raw = env.settings.raw_dir
    raw.mkdir(parents=True)
    for name in ("a.txt", "scan.md", "ignored.docx"):
        (raw / name).write_text("text")

    response = env.client.post("/ingest", headers={"X-Admin-Token": ADMIN_TOKEN})
    assert response.status_code == 200
    results = {r["source"].rsplit("/", 1)[-1]: r for r in response.json()["documents"]}
    assert results.keys() == {"a.txt", "scan.md"}
    assert results["a.txt"]["total_chunks"] == 3 and results["a.txt"]["error"] is None
    assert results["scan.md"]["error"] == NO_TEXT_MESSAGE  # one bad file doesn't stop the rest
