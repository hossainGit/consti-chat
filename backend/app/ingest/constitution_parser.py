"""Parse the Constitution's English print view from bdlaws.minlaw.gov.bd.

How the page is built (checked against data/raw/constitution_en.html):

* Each article is a ``div.row.lineremoves`` holding
  ``div.txt-head`` (the marginal heading, i.e. the article title) and
  ``div.txt-details`` (the article body, starting with "27." or "[2A.").
* A Part or Chapter heading (``div.act-part-group`` / ``div.act-chapter-group``)
  sits *inside* the first article row of that Part/Chapter.
* Clauses inside a body are separated by ``div.clbr`` blocks.
* Footnote markers are ``span.footnote`` elements. Their ``title`` attribute
  holds the amendment note ("Article 2A was substituted by ..."). We move
  those notes into ``amendment_notes`` and remove the markers from the text.
* The preamble is a separate ``div.row.lineremove`` block before the articles.
* Three rows are omitted provisions without a printed number
  (Article 58A, Chapter IIA and Part VIA). They are kept, marked ``omitted``,
  so the chatbot can say they were omitted.

The parser only reads text. It never follows links or runs anything from the page.
"""

import re
from dataclasses import dataclass, field

from bs4 import BeautifulSoup, Tag

# "27. ...", "[2A. ...", "141C. ..." -> "27", "2A", "141C"
ARTICLE_NO_RE = re.compile(r"^\[?\s*(\d+[A-Z]*)\s*\.")
# "Article 58A was omitted by ..." -> "58A"
OMITTED_NO_RE = re.compile(r"\bArticle\s+(\d+[A-Z]*)\s+was\s+omitted", re.IGNORECASE)
ZERO_WIDTH_RE = re.compile("[​-‏⁠﻿]")


@dataclass
class Article:
    article_no: str | None  # "27", "2A", "Preamble"; None for an unnumbered omitted provision
    article_title: str  # marginal heading, e.g. "Equality before law"
    part: str | None  # "Part III - FUNDAMENTAL RIGHTS"
    chapter: str | None  # "Chapter I - THE PRESIDENT"
    body: str
    amendment_notes: list[str] = field(default_factory=list)
    position: int = 0  # order inside the Constitution (0 = preamble)
    omitted: bool = False


def parse_constitution(html: str) -> list[Article]:
    """Return the preamble followed by every article row, in document order."""
    soup = BeautifulSoup(html, "html.parser")
    articles: list[Article] = []

    preamble = _parse_preamble(soup)
    if preamble:
        articles.append(preamble)

    part: str | None = None
    chapter: str | None = None
    for row in soup.select("div.row.lineremoves"):
        # A Part/Chapter heading inside this row starts a new Part/Chapter.
        part_tag = row.find(class_="act-part-group")
        if part_tag:
            part = _heading(part_tag, "act-part-no", "act-part-name")
            chapter = None  # chapters never carry over into a new Part
        chapter_tag = row.find(class_="act-chapter-group")
        if chapter_tag:
            chapter = _heading(chapter_tag, "act-chapter-no", "act-chapter-name")

        details = row.find(class_="txt-details")
        notes = _pop_footnotes(details)
        body = _clean_text(details)
        title = _clean_text(row.find(class_="txt-head"))

        match = ARTICLE_NO_RE.match(body)
        omitted = match is None
        if match:
            article_no: str | None = match.group(1)
        else:
            # Omitted provision: the number, if any, is only in its footnote.
            found = next((m.group(1) for n in notes if (m := OMITTED_NO_RE.search(n))), None)
            article_no = found
            if chapter_tag:
                title = f"{chapter} (omitted)"
            elif part_tag:
                title = f"{part} (omitted)"
            elif article_no:
                title = f"Article {article_no} (omitted)"
            if body in ("[***]", ""):
                body = "[Omitted]"

        articles.append(
            Article(
                article_no=article_no,
                article_title=title,
                part=part,
                chapter=chapter,
                body=body,
                amendment_notes=notes,
                position=len(articles),
                omitted=omitted,
            )
        )
    return articles


def _parse_preamble(soup: BeautifulSoup) -> Article | None:
    """The preamble block is the ``lineremove`` row that mentions 'PREAMBLE'.

    The invocation above it starts in a separate centred block
    (``div.act-role-style``: "[BISMILLAH-AR-RAHMAN-AR-RAHIM") and continues
    in the preamble block, so both are joined.
    """
    for block in soup.select("div.row.lineremove"):
        if "PREAMBLE" in block.get_text():
            notes, parts = [], []
            invocation = soup.find(class_="act-role-style")
            if invocation:
                notes += _pop_footnotes(invocation)
                parts.append(_clean_text(invocation))
            notes += _pop_footnotes(block)
            parts.append(_clean_text(block))
            text = "\n".join(p for p in parts if p)
            # Drop the heading word "PREAMBLE" itself; keep everything else.
            text = re.sub(r"^\s*PREAMBLE\s*$", "", text, flags=re.MULTILINE)
            text = re.sub(r"\n{2,}", "\n", text).strip()
            return Article("Preamble", "Preamble", None, None, text, notes, position=0)
    return None


def _heading(tag: Tag, no_class: str, name_class: str) -> str:
    """'Part' + 'I' and 'THE REPUBLIC' -> 'Part I - THE REPUBLIC'."""
    _pop_footnotes(tag)  # heading footnotes are about the Part/Chapter as a whole
    number = _clean_text(tag.find(class_=no_class))
    name = _clean_text(tag.find(class_=name_class))
    return f"{number} - {name}" if name else number


def _pop_footnotes(node: Tag) -> list[str]:
    """Remove footnote markers from ``node`` and return their notes, in order."""
    notes = []
    for marker in node.find_all("span", class_="footnote"):
        note = " ".join((marker.get("title") or "").split())
        if note:
            notes.append(note)
        marker.decompose()
    return notes


def _clean_text(node: Tag | None) -> str:
    """Text of ``node`` with one line per paragraph/clause and tidy spaces.

    Without the newline insertions, the clauses of an article would run
    together, because the page separates them with empty ``div`` blocks.
    """
    if node is None:
        return ""
    for block in node.find_all(["div", "p", "br"]):
        block.insert_before("\n")
    text = ZERO_WIDTH_RE.sub("", node.get_text())
    text = text.replace("\xa0", " ")
    lines = (" ".join(line.split()) for line in text.splitlines())
    return "\n".join(line for line in lines if line)
