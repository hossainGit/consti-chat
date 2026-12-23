"""Spot the articles a question names: "Article 27", "Art. 2A", "articles 27 and 28".

When a user names an article we do not need similarity search to find it:
we fetch it straight from the database by its ``article_no`` and put it
first in the context. This module only does the spotting.
"""

import re

MAX_REFS = 5  # "Articles 1 to 150" should not pull half the Constitution into the prompt

# The keyword ("article", "articles", "art", "art.", "arts") and a list of
# numbers after it. A number may carry a letter (2A, 141B) and clause marks
# such as "(1)(a)". Numbers in the list are joined by commas, "and", "or",
# "&", or a range word ("to", "through", "-").
_NUMBER = r"\d+[a-z]?\b(?:\s*\([^)]*\))*"
_SEPARATOR = r"\s*(?:,|and|or|&|to|through|-|–)\s*"
_REF_RE = re.compile(
    rf"\b(?:articles?|arts?)\.?\s*({_NUMBER}(?:{_SEPARATOR}{_NUMBER})*)",
    re.IGNORECASE,
)
_TOKEN_RE = re.compile(r"\d+[a-z]?|to|through|[-–]", re.IGNORECASE)
_PREAMBLE_RE = re.compile(r"\bpreamble\b", re.IGNORECASE)


def find_article_refs(question: str) -> list[str]:
    """Article numbers named in ``question``, in order of appearance, without repeats.

    >>> find_article_refs("Compare art. 2a with Articles 27(1) and 28")
    ['2A', '27', '28']
    >>> find_article_refs("What do articles 36 to 38 protect?")
    ['36', '37', '38']
    """
    found: list[tuple[int, str]] = []  # (position in the question, article number)
    for match in _REF_RE.finditer(question):
        listed = re.sub(r"\([^)]*\)", " ", match.group(1))  # drop clause marks "(1)"
        for no in _expand(_TOKEN_RE.findall(listed)):
            found.append((match.start(), no))
    preamble = _PREAMBLE_RE.search(question)
    if preamble:
        found.append((preamble.start(), "Preamble"))

    refs: list[str] = []
    for _, no in sorted(found, key=lambda item: item[0]):  # stable: keeps list order
        if no not in refs:
            refs.append(no)
    return refs[:MAX_REFS]


def _expand(tokens: list[str]) -> list[str]:
    """Turn ["36", "to", "38"] into ["36", "37", "38"]; uppercase letters ("2a" -> "2A")."""
    numbers: list[str] = []
    i = 0
    while i < len(tokens):
        token = tokens[i].upper()
        if token[0].isdigit():
            numbers.append(token)
        elif numbers and numbers[-1].isdigit() and i + 1 < len(tokens) and tokens[i + 1].isdigit():
            start, end = int(numbers[-1]), int(tokens[i + 1])
            if 0 < end - start <= MAX_REFS:  # a short, forward range only
                numbers.extend(str(n) for n in range(start + 1, end + 1))
                i += 1  # the range end is already added
        i += 1
    return numbers
