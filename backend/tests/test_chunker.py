"""Tests for chunking and the migration SQL splitter."""

from app.config import Settings
from app.db import split_sql
from app.ingest.chunker import DocInfo, chunk_articles, chunk_pages, content_hash, count_tokens
from app.ingest.constitution_parser import Article

DOC = DocInfo(document_id="doc-1", source="data/raw/test.html", title="Test Constitution")
SETTINGS = Settings(
    _env_file=None,  # tests must not depend on the developer's .env files
    CHUNK_MAX_TOKENS=60,
    CHUNK_SIZE_TOKENS=40,
    CHUNK_OVERLAP_TOKENS=5,
)


def article(no, body, title="A title", part="Part III - FUNDAMENTAL RIGHTS", chapter=None):
    return Article(no, title, part, chapter, body, ["a note"], position=7)


def test_short_article_is_one_chunk_with_heading_and_metadata():
    body = "27. All citizens are equal before law."
    chunks = chunk_articles([article("27", body)], DOC, SETTINGS)
    assert len(chunks) == 1
    c = chunks[0]
    assert c.text == f"Article 27: A title\nPart III - FUNDAMENTAL RIGHTS\n\n{body}"
    m = c.metadata
    assert (m["document_id"], m["source"], m["doc_title"]) == ("doc-1", DOC.source, DOC.title)
    assert (m["article_no"], m["article_title"], m["part"], m["page"]) == (
        "27",
        "A title",
        "Part III - FUNDAMENTAL RIGHTS",
        None,
    )
    assert m["chunk_index"] == 0
    assert m["content_hash"] == content_hash(c.text)
    assert m["amendment_notes"] == ["a note"]


def test_long_article_is_split_and_every_piece_keeps_article_metadata():
    body = "\n".join(f"({i}) This clause number {i} has several words in it." for i in range(1, 30))
    chunks = chunk_articles([article("152", body, title="Interpretation")], DOC, SETTINGS)
    assert len(chunks) > 1
    for i, c in enumerate(chunks, start=1):
        assert c.text.startswith(f"Article 152: Interpretation (part {i} of {len(chunks)})\n")
        assert c.metadata["article_no"] == "152"
        assert c.metadata["chunk_index"] == i - 1
        body_part = c.text.split("\n\n", 1)[1]
        assert count_tokens(body_part) <= SETTINGS.CHUNK_SIZE_TOKENS


def test_chapter_and_preamble_headings():
    pre = Article("Preamble", "Preamble", None, None, "We, the people.", [], 0)
    art = article("48", "48. The President.", title="The President", chapter="Chapter I - X")
    texts = [c.text for c in chunk_articles([pre, art], DOC, SETTINGS)]
    assert texts[0] == "Preamble\n\nWe, the people."
    assert texts[1].startswith(
        "Article 48: The President\nPart III - FUNDAMENTAL RIGHTS / Chapter I - X\n\n"
    )


def test_hash_is_stable_and_changes_with_text():
    a = chunk_articles([article("27", "Same text.")], DOC, SETTINGS)[0]
    b = chunk_articles([article("27", "Same text.")], DOC, SETTINGS)[0]
    c = chunk_articles([article("27", "Other text.")], DOC, SETTINGS)[0]
    assert a.metadata["content_hash"] == b.metadata["content_hash"]
    assert a.metadata["content_hash"] != c.metadata["content_hash"]


def test_generic_pages_keep_page_numbers_and_no_article_fields():
    chunks = chunk_pages([("First page text.", 1), ("Second page text.", 2)], DOC, SETTINGS)
    assert [c.metadata["page"] for c in chunks] == [1, 2]
    assert chunks[1].text == "Test Constitution (page 2)\n\nSecond page text."
    assert all(c.metadata["article_no"] is None for c in chunks)


def test_split_sql_ignores_semicolons_in_comments():
    sql = "-- notes; with a semicolon\nCREATE TABLE a (x int); -- trailing; comment\nSELECT 1;"
    assert split_sql(sql) == ["CREATE TABLE a (x int)", "SELECT 1"]
