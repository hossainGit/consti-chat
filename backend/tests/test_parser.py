"""Tests for the Constitution HTML parser."""

from pathlib import Path

import pytest

from app.config import REPO_DIR
from app.ingest.constitution_parser import parse_constitution

FIXTURE = Path(__file__).parent / "fixtures" / "constitution_sample.html"
REAL_FILE = REPO_DIR / "data" / "raw" / "constitution_en.html"


@pytest.fixture(scope="module")
def articles():
    return parse_constitution(FIXTURE.read_text(encoding="utf-8"))


def by_no(articles, no):
    return next(a for a in articles if a.article_no == no)


def test_finds_preamble_and_every_row(articles):
    assert [a.article_no for a in articles] == ["Preamble", "1", "2A", "48", "58A", "55"]
    assert [a.position for a in articles] == [0, 1, 2, 3, 4, 5]


def test_preamble_joins_invocation_and_drops_heading_word(articles):
    pre = articles[0]
    assert pre.body.startswith("[BISMILLAH\n(In the name of the Creator.)]")
    assert "PREAMBLE" not in pre.body
    assert pre.amendment_notes == ["Invocation note.", "Preamble wording note."]


def test_part_heading_inside_first_row_applies_to_that_row(articles):
    assert by_no(articles, "1").part == "Part I - THE REPUBLIC"
    assert by_no(articles, "2A").part == "Part I - THE REPUBLIC"
    # a footnote marker inside the Part heading does not leak into the name
    assert by_no(articles, "48").part == "Part IV - THE EXECUTIVE"


def test_chapter_is_set_and_cleared_by_a_new_part(articles):
    assert by_no(articles, "1").chapter is None
    assert by_no(articles, "48").chapter == "Chapter I - THE PRESIDENT"
    assert by_no(articles, "55").chapter == "Chapter I - THE PRESIDENT"


def test_inserted_article_number_and_footnote(articles):
    a = by_no(articles, "2A")
    assert a.article_title == "The state religion"
    assert a.body == "[2A. The state religion of the Republic is Islam.]"  # marker "5" removed
    assert a.amendment_notes == ["Article 2A was substituted by the Fifteenth Amendment."]
    assert not a.omitted


def test_clauses_are_separate_lines_and_zero_width_chars_removed(articles):
    body = by_no(articles, "48").body
    assert body.splitlines() == [
        "48. (1) There shall be a President of Bangladesh.",
        "(2) The President shall act on advice.",
    ]


def test_omitted_provision_takes_number_from_its_note(articles):
    a = by_no(articles, "58A")
    assert a.omitted
    assert a.body == "[Omitted]"
    assert a.article_title == "Article 58A (omitted)"


@pytest.mark.skipif(not REAL_FILE.exists(), reason="data/raw/constitution_en.html not downloaded")
def test_real_constitution_counts():
    articles = parse_constitution(REAL_FILE.read_text(encoding="utf-8"))
    numbered = [a for a in articles if a.article_no not in (None, "Preamble") and not a.omitted]
    assert len(articles) == 171
    assert len(numbered) == 167
    assert {"2A", "18A", "47A", "141A", "145A"} <= {a.article_no for a in numbered}
    assert by_no(articles, "27").article_title == "Equality before law"
    assert by_no(articles, "27").part == "Part III - FUNDAMENTAL RIGHTS"
