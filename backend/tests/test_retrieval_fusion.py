"""Retrieval fusion: how search results from two routes become one list.

No database. The RRF tests call langchain-postgres' own fusion function with
the settings the app gives it; the ``retrieve`` tests use a fake vector store
that answers the two queries ``retrieve`` makes and records what it was asked.
"""

import asyncio

from langchain_core.documents import Document

from app.config import Settings
from app.db import hybrid_search_config
from app.rag.retrieval import keyword_query, retrieve

SETTINGS = Settings(_env_file=None)


# --- Reciprocal rank fusion (vector search + full-text search) ---


def row(chunk_id: str, distance: float) -> dict:
    """A search result row as the library passes it to the fusion function (id first)."""
    return {"id": chunk_id, "content": chunk_id, "distance": distance}


def fuse(vector_rows: list[dict], keyword_rows: list[dict]) -> list[str]:
    """Fuse two result lists exactly as the app's hybrid search does; return the ids."""
    config = hybrid_search_config(SETTINGS)
    fused = config.fusion_function(vector_rows, keyword_rows, **config.fusion_function_parameters)
    return [r["id"] for r in fused]


def test_rrf_puts_a_chunk_both_searches_found_first():
    # Vector search: a is closest (lowest distance). Full-text: c ranks best.
    vector = [row("a", 0.10), row("b", 0.20), row("c", 0.30)]
    keyword = [row("c", 0.90), row("d", 0.50)]
    ids = fuse(vector, keyword)
    # c: 1/(60+2) + 1/(60+0) beats a's 1/(60+0); b and d tie at 1/(60+1).
    assert ids[:2] == ["c", "a"]
    assert set(ids[2:]) == {"b", "d"}


def test_rrf_keeps_the_top_5():
    vector = [row(f"v{i}", 0.1 * i) for i in range(4)]
    keyword = [row(f"k{i}", 1 - 0.1 * i) for i in range(4)]
    ids = fuse(vector, keyword)
    assert len(ids) == 5
    assert set(ids[:2]) == {"v0", "k0"}  # the two first places lead


# --- retrieve(): named articles first, then search hits ---


class FakeStore:
    """Stands in for PGVectorStore: answers ``aget`` and the similarity search."""

    def __init__(self, stored: list[tuple[str, str, int]], search_hits: list[str]):
        self.stored = stored  # (chunk id, article_no, chunk_index), in table order
        self.search_hits = search_hits  # chunk ids, best first
        self.aget_where: dict | None = None
        self.search_args: dict | None = None

    async def aget(self, where: dict) -> dict:
        self.aget_where = where
        article_where = where["$and"][0] if "$and" in where else where
        wanted = article_where["article_no"]["$in"]
        rows = [r for r in self.stored if r[1] in wanted]
        return {
            "ids": [r[0] for r in rows],
            "documents": [f"text of {r[0]}" for r in rows],
            "metadatas": [{"article_no": r[1], "chunk_index": r[2]} for r in rows],
        }

    async def asimilarity_search_with_score(self, query, k, filter=None, hybrid_search_config=None):
        self.search_args = dict(query=query, k=k, filter=filter, config=hybrid_search_config)
        return [
            (Document(id=i, page_content=f"text of {i}", metadata={"article_no": i}), 0.03)
            for i in self.search_hits[:k]
        ]


def run_retrieve(store: FakeStore, question: str, **kwargs):
    return asyncio.run(retrieve(store, SETTINGS, question, **kwargs))


def test_named_articles_come_first_then_search_hits_without_repeats():
    # Article 28 is stored as two pieces, second piece first in the table.
    store = FakeStore(
        stored=[("27-0", "27", 0), ("28-1", "28", 1), ("28-0", "28", 0)],
        search_hits=["27-0", "39-0", "40-0", "41-0", "42-0"],
    )
    chunks = run_retrieve(store, "Compare Article 28 and Article 27")

    # In the order the question names them, pieces in text order; 27-0 is
    # not repeated; the list is cut back to k=5.
    assert [c.id for c in chunks] == ["28-0", "28-1", "27-0", "39-0", "40-0"]
    assert [c.match for c in chunks] == ["named"] * 3 + ["search"] * 2


def test_every_named_chunk_is_kept_even_past_k():
    stored = [(f"102-{i}", "102", i) for i in range(6)]  # one long article in 6 pieces
    store = FakeStore(stored=stored, search_hits=["44-0", "102-0"])
    chunks = run_retrieve(store, "What does Article 102 say?", k=5)
    assert [c.id for c in chunks] == [f"102-{i}" for i in range(6)]


def test_without_named_articles_only_search_runs():
    store = FakeStore(stored=[], search_hits=["39-0", "43-0"])
    question = "What does the constitution say about freedom of the press?"
    chunks = run_retrieve(store, question)

    assert store.aget_where is None  # no article named, so no lookup
    assert [c.id for c in chunks] == ["39-0", "43-0"]
    config = store.search_args["config"]
    assert config.fts_query == keyword_query(question)  # filler words removed
    assert config.primary_top_k == 8 and config.secondary_top_k == 8


def test_document_filter_reaches_both_routes():
    store = FakeStore(stored=[("27-0", "27", 0)], search_hits=["27-0"])
    run_retrieve(store, "What does Article 27 say?", document_ids=["doc-1"])

    only = {"document_id": {"$in": ["doc-1"]}}
    assert store.aget_where == {"$and": [{"article_no": {"$in": ["27"]}}, only]}
    assert store.search_args["filter"] == only
