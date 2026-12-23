"""Tests for the parts of ingestion that need no database: parsing files and failure messages."""

import pytest
from pypdf.errors import FileNotDecryptedError

from app.config import Settings
from app.ingest.chunker import DocInfo
from app.ingest.loaders import load_pages
from app.ingest.pipeline import NO_TEXT_MESSAGE, IngestError, describe_failure, parse_file

SETTINGS = Settings(_env_file=None)
DOC = DocInfo(document_id="doc-1", source="data/uploads/notes.md", title="notes")


def test_a_text_file_becomes_chunks_without_articles(tmp_path):
    path = tmp_path / "notes.md"
    path.write_text("# Notes\n\nThe President is elected by Parliament.", encoding="utf-8")
    articles, chunks = parse_file(path, DOC, SETTINGS)
    assert articles == []
    assert chunks[0].text.startswith("notes\n\n# Notes")
    assert chunks[0].metadata["doc_title"] == "notes" and chunks[0].metadata["page"] is None


def test_a_file_without_text_is_refused(tmp_path):
    path = tmp_path / "blank.txt"
    path.write_text(" \n\n \n")
    with pytest.raises(IngestError, match="No text found"):
        parse_file(path, DOC, SETTINGS)


def test_text_files_lose_the_byte_order_mark(tmp_path):
    path = tmp_path / "bom.txt"
    path.write_bytes(b"\xef\xbb\xbfHello")
    assert load_pages(path) == [("Hello", None)]


@pytest.mark.parametrize(
    "error, expected",
    [
        (IngestError(NO_TEXT_MESSAGE), NO_TEXT_MESSAGE),
        (FileNotDecryptedError("needs a password"), "protected by a password"),
        (RuntimeError("connection reset"), "server log"),  # no internals for the user
    ],
)
def test_failure_messages_are_for_people(error, expected):
    assert expected in describe_failure(error)
