"""Tests for the pure helpers around retrieval (no database, no model)."""

import pytest

from app.rag.article_refs import find_article_refs
from app.rag.prompts import format_context, format_history
from app.rag.retrieval import (
    RetrievedChunk,
    _hybrid_score,
    citation_label,
    document_filter,
    keyword_query,
    snippet,
    to_sources,
)


@pytest.mark.parametrize(
    ("question", "refs"),
    [
        ("What does Article 27 say?", ["27"]),
        ("Explain Art. 102", ["102"]),
        ("art 2a and Art. 2A", ["2A"]),  # letters uppercased, repeats dropped
        ("Article 27(1)(a) and article 28(2)", ["27", "28"]),  # clause marks ignored
        ("arts 36, 37 & 38", ["36", "37", "38"]),
        ("articles 36 to 38", ["36", "37", "38"]),  # short range expanded
        ("Articles 1 to 150", ["1", "150"]),  # long range: only its ends
        ("the preamble and article 8", ["Preamble", "8"]),
        ("an article in the newspaper", []),
        ("Part III, fundamental rights", []),
    ],
)
def test_find_article_refs(question, refs):
    assert find_article_refs(question) == refs


def test_find_article_refs_caps_the_count():
    assert len(find_article_refs("Articles 1, 2, 3, 4, 5, 6, 7")) == 5


def test_keyword_query_drops_filler_words():
    question = "What does the Constitution say about freedom of religion?"
    assert keyword_query(question) == "What does the about freedom of religion"
    assert keyword_query("constitution") == "constitution"  # never returns empty


def test_document_filter():
    assert document_filter([]) is None  # no ids: search every document
    assert document_filter(["a", "b"]) == {"document_id": {"$in": ["a", "b"]}}


def test_citation_labels():
    assert citation_label({"article_no": "27"}) == "Art. 27"
    assert citation_label({"article_no": "Preamble"}) == "Preamble"
    assert citation_label({"article_no": None, "doc_title": "Notes", "page": 4}) == "Notes, p. 4"
    assert citation_label({"article_no": None, "doc_title": "Notes", "page": None}) == "Notes"


def test_hybrid_score_scale():
    assert _hybrid_score(2 / 60) == 1.0  # first in both lists
    assert _hybrid_score(1 / 60) == 0.5  # first in one list only


def chunk(no, text, score, idx=0, notes=()):
    meta = {"article_no": no, "article_title": "T", "part": "P", "doc_title": "D", "page": None}
    meta |= {"chunk_index": idx, "amendment_notes": list(notes)}
    return RetrievedChunk(id=f"{no}-{idx}", text=text, metadata=meta, score=score, match="search")


def test_sources_merge_parts_of_one_article_and_keep_best_score():
    chunks = [chunk("152", "Article 152\n\npart one", 0.4), chunk("152", "x\n\npart two", 0.9, 1)]
    chunks.append(chunk("27", "Article 27\n\nAll citizens are equal.", 0.5))
    sources = to_sources(chunks)
    assert [s["citation"] for s in sources] == ["Art. 152", "Art. 27"]
    assert sources[0]["score"] == 0.9
    assert sources[0]["snippet"] == "part one"  # heading removed


def test_snippet_cuts_at_a_word():
    assert snippet("H\n\n" + "word " * 100, limit=22) == "word word word word ..."


def test_context_has_labels_and_amendment_notes():
    notes = ["Substituted in 2011."]
    text = format_context([chunk("2A", "Article 2A\n\nIslam.", 1.0, notes=notes)])
    assert text == "[Art. 2A]\nArticle 2A\n\nIslam.\nAmendment notes: Substituted in 2011."


def test_history_keeps_recent_turns_and_cuts_long_ones():
    class Turn:
        def __init__(self, role, content):
            self.role, self.content = role, content

    turns = [Turn("user", f"q{i}") for i in range(10)] + [Turn("assistant", "a" * 1000)]
    lines = format_history(turns).splitlines()
    assert len(lines) == 6
    assert lines[0] == "User: q5"
    assert lines[-1].startswith("Assistant: aaa") and lines[-1].endswith(" ...")
