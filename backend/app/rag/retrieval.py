"""Find the chunks that best answer a question.

Two routes, merged:

1. **Named articles.** If the question names articles ("Article 27",
   "Art. 2A"), fetch their chunks straight from the table by ``article_no``.
2. **Hybrid search.** Vector similarity (top 8) and Postgres full-text
   search (top 8), merged with reciprocal rank fusion (RRF) into the top 5.
   langchain-postgres runs both SQL queries and the fusion for us.

Named articles come first; search hits fill the rest, without repeats.
"""

import asyncio
import re
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal

from langchain_postgres import PGVectorStore

from app.config import Settings
from app.db import RRF_K, hybrid_search_config
from app.rag.article_refs import find_article_refs

TOP_K = 5
SNIPPET_CHARS = 280
SearchMode = Literal["hybrid", "vector", "keyword"]

# Words that say *how* someone asks rather than *what* they ask about.
# Postgres full-text search (plainto_tsquery) keeps only chunks that contain
# EVERY word of the query, so one such word ("say", "constitution") can make
# the right article fail to match. Postgres itself already drops stop words
# like "what", "does" and "the".
FILLER_WORDS = frozenset(
    """say says said tell explain describe mean means meaning according
    constitution constitutional bangladesh please provision provisions
    provide provides provided regarding article articles art arts""".split()
)


@dataclass
class RetrievedChunk:
    id: str
    text: str  # the chunk as stored: heading line(s), blank line, article text
    metadata: dict
    score: float  # 0..1, see _hybrid_score
    match: Literal["named", "search"]  # asked for by number, or found by search

    @property
    def citation(self) -> str:
        return citation_label(self.metadata)


def citation_label(meta: dict) -> str:
    """The label the model must cite: "Art. 27", "Preamble", "Some Report, p. 4"."""
    no = meta.get("article_no")
    if no == "Preamble":
        return "Preamble"
    if no:
        return f"Art. {no}"
    title = meta.get("doc_title") or "Document"
    return f"{title}, p. {meta['page']}" if meta.get("page") else title


def keyword_query(question: str) -> str:
    """The question minus filler words, for the full-text half of hybrid search."""
    words = re.findall(r"[\w'-]+", question)
    kept = [w for w in words if w.lower() not in FILLER_WORDS]
    return " ".join(kept) or question


async def retrieve(
    store: PGVectorStore,
    settings: Settings,
    question: str,
    *,
    k: int = TOP_K,
    mode: SearchMode = "hybrid",
    use_refs: bool = True,
    filter_keywords: bool = True,
    document_ids: Sequence[str] = (),
) -> list[RetrievedChunk]:
    """Named articles first, then the best search hits; at least ``k`` chunks if found.

    ``document_ids`` limits both routes to those documents; empty means all.
    """
    refs = find_article_refs(question) if use_refs else []
    only = document_filter(document_ids)
    named, found = await asyncio.gather(  # two independent DB round trips, run together
        fetch_articles(store, refs, only=only),
        search(
            store, settings, question, k=k, mode=mode, filter_keywords=filter_keywords, only=only
        ),
    )
    seen = {c.id for c in named}
    merged = named + [c for c in found if c.id not in seen]
    return merged[: max(k, len(named))]


def document_filter(document_ids: Sequence[str]) -> dict | None:
    """A langchain-postgres metadata filter for "only these documents" (None: no limit)."""
    if not document_ids:
        return None
    return {"document_id": {"$in": [str(i) for i in document_ids]}}


async def fetch_articles(
    store: PGVectorStore, article_nos: list[str], *, only: dict | None = None
) -> list[RetrievedChunk]:
    """Every chunk of the given articles, in the order asked, then in text order."""
    if not article_nos:
        return []
    where = {"article_no": {"$in": article_nos}}
    if only:
        where = {"$and": [where, only]}
    rows = await store.aget(where=where)
    chunks = [
        RetrievedChunk(id=id_, text=text, metadata=meta, score=1.0, match="named")
        for id_, text, meta in zip(rows["ids"], rows["documents"], rows["metadatas"], strict=True)
    ]
    order = {no: i for i, no in enumerate(article_nos)}
    chunks.sort(key=lambda c: (order[c.metadata["article_no"]], c.metadata.get("chunk_index") or 0))
    return chunks


async def search(
    store: PGVectorStore,
    settings: Settings,
    query: str,
    *,
    k: int = TOP_K,
    mode: SearchMode = "hybrid",
    filter_keywords: bool = True,
    only: dict | None = None,
) -> list[RetrievedChunk]:
    """Similarity search. ``mode`` "vector" and "keyword" exist to compare in the eval.

    ``only`` is a metadata filter (see ``document_filter``); it applies to the
    vector and the keyword half alike.
    """
    if mode == "vector":
        config = None  # plain vector search; the score is a cosine distance
    else:
        config = hybrid_search_config(
            settings,
            fts_query=keyword_query(query) if filter_keywords else query,
            vector_k=0 if mode == "keyword" else 8,  # LIMIT 0 switches the vector half off
        )
    results = await store.asimilarity_search_with_score(
        query, k=k, filter=only, hybrid_search_config=config
    )
    return [
        RetrievedChunk(
            id=doc.id or "",
            text=doc.page_content,
            metadata=doc.metadata,
            score=1 - distance if mode == "vector" else _hybrid_score(distance),
            match="search",
        )
        for doc, distance in results
    ]


def _hybrid_score(rrf: float) -> float:
    """Scale an RRF score to 0..1.

    RRF gives a chunk 1 / (60 + rank) for each list it appears in (rank 0 is
    the best). A chunk ranked first by both vector and keyword search gets
    2/60, which we call 1.0; first in only one list is 0.5.
    """
    return round(min(1.0, rrf * RRF_K / 2), 3)


def snippet(chunk_text: str, limit: int = SNIPPET_CHARS) -> str:
    """The start of the article text (without the heading), cut at a word."""
    body = " ".join(chunk_text.split("\n\n", 1)[-1].split())
    if len(body) <= limit:
        return body
    return body[:limit].rsplit(" ", 1)[0] + " ..."


def to_sources(chunks: list[RetrievedChunk]) -> list[dict]:
    """One source per citation label (a long article's parts share one), best first."""
    sources: dict[str, dict] = {}
    for c in chunks:
        if c.citation in sources:
            sources[c.citation]["score"] = max(sources[c.citation]["score"], c.score)
            continue
        m = c.metadata
        sources[c.citation] = {
            "citation": c.citation,
            "article_no": m.get("article_no"),
            "article_title": m.get("article_title"),
            "part": m.get("part"),
            "doc_title": m.get("doc_title"),
            "page": m.get("page"),
            "snippet": snippet(c.text),
            "score": c.score,
        }
    return list(sources.values())
