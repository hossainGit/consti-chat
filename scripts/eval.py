"""Measure retrieval quality (and, optionally, answers) on data/eval/questions.jsonl.

Retrieval metrics, computed without any model calls (free and fast):

* hit@5: share of questions with an expected article among the top 5 sources
* MRR:   mean reciprocal rank, the average of 1/rank of the first expected
         article (1.0 if always first, 0.5 if always second, 0 if missed)

Several retrieval setups run side by side, so you can see what each part adds:

    vector        vector search only
    keyword       full-text search only
    hybrid-raw    vector + full text (RRF); full-text query = the whole question
    hybrid        vector + full text (RRF); full-text query = question minus filler words
    hybrid+prefix like hybrid, with the bge instruction prefix on the query vector
    full          hybrid + direct lookup of named articles (what /chat uses)

``--answers`` also asks the model each question (uses free-tier tokens, with
a pause between calls) and checks the answer: does it cite an expected
article? Are all its citations among the retrieved sources? Does it include
the "not legal advice" line? Does the unanswerable question get a refusal?

Results go to data/eval/results.md. Run from the repo root:

    uv run --project backend python scripts/eval.py
    uv run --project backend python scripts/eval.py --answers --delay 8
"""

import argparse
import asyncio
import json
import re
import sys
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))  # find `app`

from app.config import get_settings  # noqa: E402
from app.db import (  # noqa: E402
    create_engine,
    create_pg_engine,
    create_vector_store,
    hybrid_search_config,
    run_async,
    table_exists,
)
from app.embeddings import get_embeddings  # noqa: E402
from app.llm import get_chat_model  # noqa: E402
from app.rag.chain import RagChain  # noqa: E402
from app.rag.retrieval import citation_label, keyword_query, retrieve  # noqa: E402

sys.stdout.reconfigure(encoding="utf-8")

EVAL_DIR = Path(__file__).resolve().parents[1] / "data" / "eval"
TOP_N = 5
CONCURRENCY = 4  # questions searched at once (each search uses 1-2 DB connections)
# BAAI's suggested query instruction for bge-*-v1.5 retrieval. v1.5 is meant to
# work without it; the "hybrid+prefix" setup checks whether it helps here.
BGE_PREFIX = "Represent this sentence for searching relevant passages: "
SETUPS = ["vector", "keyword", "hybrid-raw", "hybrid", "hybrid+prefix", "full"]
REFUSAL_RE = re.compile(r"does not|doesn't|do not|not contain|no information|not answer", re.I)
CITATION_RE = re.compile(r"\[([^\[\]]+)\](?!\()")  # [label], but not a markdown link [x](url)


@dataclass
class Question:
    id: int
    kind: str
    question: str
    expected_articles: list[str]

    @property
    def expected(self) -> list[str]:
        """Expected articles as citation labels ("27" -> "Art. 27")."""
        return [citation_label({"article_no": no}) for no in self.expected_articles]


@dataclass
class SetupResult:
    ranked: dict[int, list[str]] = field(default_factory=dict)  # question id -> labels
    millis: list[float] = field(default_factory=list)


def load_questions(path: Path) -> list[Question]:
    lines = path.read_text(encoding="utf-8").splitlines()
    return [Question(**json.loads(line)) for line in lines if line.strip()]


def unique(labels: list[str]) -> list[str]:
    return list(dict.fromkeys(labels))  # keeps order, drops repeats


def first_hit_rank(ranked: list[str], expected: list[str]) -> int | None:
    """1-based rank of the first expected label within the top N, or None."""
    for rank, label in enumerate(ranked[:TOP_N], start=1):
        if label in expected:
            return rank
    return None


def scores(result: SetupResult, questions: list[Question]) -> tuple[float, float]:
    answerable = [q for q in questions if q.expected]
    ranks = [first_hit_rank(result.ranked[q.id], q.expected) for q in answerable]
    hit_rate = sum(r is not None for r in ranks) / len(answerable)
    mrr = sum(1 / r for r in ranks if r) / len(answerable)
    return hit_rate, mrr


async def ranked_labels(setup: str, q: str, store, settings) -> list[str]:
    """The citation labels one setup returns for question ``q``, best first."""
    if setup == "hybrid+prefix":
        config = hybrid_search_config(settings, fts_query=keyword_query(q))
        results = await store.asimilarity_search_with_score(
            BGE_PREFIX + q, k=TOP_N, hybrid_search_config=config
        )
        return unique([citation_label(doc.metadata) for doc, _ in results])
    options = {
        "vector": {"mode": "vector", "use_refs": False},
        "keyword": {"mode": "keyword", "use_refs": False},
        "hybrid-raw": {"use_refs": False, "filter_keywords": False},
        "hybrid": {"use_refs": False},
        "full": {},
    }[setup]
    chunks = await retrieve(store, settings, q, k=TOP_N, **options)
    return unique([c.citation for c in chunks])


async def run_retrieval(questions, setups, store, settings) -> dict[str, SetupResult]:
    results = {s: SetupResult() for s in setups}
    gate = asyncio.Semaphore(CONCURRENCY)

    async def one(setup: str, q: Question) -> None:
        async with gate:
            started = time.perf_counter()
            labels = await ranked_labels(setup, q.question, store, settings)
            results[setup].millis.append((time.perf_counter() - started) * 1000)
            results[setup].ranked[q.id] = labels

    for setup in setups:  # one setup at a time, so the timings are comparable
        await asyncio.gather(*(one(setup, q) for q in questions))
    return results


async def run_answers(questions, rag: RagChain, delay: float) -> list[dict]:
    rows = []
    for i, q in enumerate(questions):
        if i:
            await asyncio.sleep(delay)  # stay well under the free tier's rate limit
        started = time.perf_counter()
        result = await rag.answer(q.question)
        seconds = time.perf_counter() - started
        retrieved = {s["citation"] for s in result.sources}
        cited = unique(CITATION_RE.findall(result.answer))
        row = {
            "id": q.id,
            "cited": cited,
            "cites_expected": bool(set(cited) & set(q.expected)) if q.expected else None,
            "citations_valid": set(cited) <= retrieved,
            "disclaimer": "not legal advice" in result.answer.lower(),
            "refusal_ok": (not cited and bool(REFUSAL_RE.search(result.answer)))
            if not q.expected
            else None,
            "seconds": round(seconds, 1),
            "answer": result.answer,
        }
        rows.append(row)
        print(
            f"  #{q.id:>2} {seconds:4.1f}s cites={','.join(cited) or '-':28} "
            f"expected_ok={row['cites_expected']} valid={row['citations_valid']}"
        )
    return rows


def mark(value) -> str:
    return {True: "yes", False: "**no**", None: "n/a"}[value]


def write_report(path, questions, results, answers, settings) -> None:
    answerable = [q for q in questions if q.expected]
    model = (
        settings.LOCAL_EMBEDDING_MODEL
        if settings.EMBEDDINGS_PROVIDER == "local"
        else settings.EXPLABS_EMBEDDING_MODEL
    )
    out = [
        "# ConstiChat eval results",
        "",
        f"Run {datetime.now():%Y-%m-%d %H:%M}. {len(answerable)} answerable questions "
        f"(+{len(questions) - len(answerable)} unanswerable). Embeddings: "
        f"{settings.EMBEDDINGS_PROVIDER} `{model}` ({settings.EMBEDDING_DIM}-d), "
        f"table `{settings.vector_table}`.",
        "",
        f"## Retrieval (top {TOP_N}, no model calls)",
        "",
        "hit@5 = share of questions with an expected article in the top 5. "
        "MRR = mean of 1/rank of the first expected article.",
        "",
        "| Setup | hit@5 | MRR | avg ms |",
        "|---|---|---|---|",
    ]
    for setup, result in results.items():
        hit, mrr = scores(result, questions)
        avg = sum(result.millis) / len(result.millis)
        out.append(f"| {setup} | {hit:.2f} | {mrr:.2f} | {avg:.0f} |")

    final = "full" if "full" in results else next(iter(results))
    out += [
        "",
        f"### Per question (setup: {final})",
        "",
        "| # | Kind | Question | Expected | Top 5 | Rank |",
        "|---|---|---|---|---|---|",
    ]
    for q in questions:
        ranked = results[final].ranked[q.id][:TOP_N]
        rank = first_hit_rank(ranked, q.expected) if q.expected else None
        shown = ", ".join(f"**{x}**" if x in q.expected else x for x in ranked)
        out.append(
            f"| {q.id} | {q.kind} | {q.question} | {', '.join(q.expected) or '-'} | {shown} "
            f"| {rank or ('-' if not q.expected else '**miss**')} |"
        )

    if answers:
        valid = sum(a["citations_valid"] for a in answers)
        with_expected = [a for a in answers if a["cites_expected"] is not None]
        out += [
            "",
            "## Answers (`--answers`)",
            "",
            f"- Cites an expected article: {sum(a['cites_expected'] for a in with_expected)}"
            f"/{len(with_expected)}",
            f"- All citations among the retrieved sources: {valid}/{len(answers)}",
            f"- Has the 'not legal advice' line: {sum(a['disclaimer'] for a in answers)}"
            f"/{len(answers)}",
            "",
            "| # | Cited | Cites expected | Citations valid | Disclaimer | Refusal ok | s |",
            "|---|---|---|---|---|---|---|",
        ]
        for a in answers:
            out.append(
                f"| {a['id']} | {', '.join(a['cited']) or '-'} | {mark(a['cites_expected'])} "
                f"| {mark(a['citations_valid'])} | {mark(a['disclaimer'])} "
                f"| {mark(a['refusal_ok'])} | {a['seconds']} |"
            )
    path.write_text("\n".join(out) + "\n", encoding="utf-8")


async def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--answers", action="store_true", help="also evaluate model answers")
    parser.add_argument("--delay", type=float, default=5.0, help="seconds between model calls")
    parser.add_argument("--limit", type=int, help="only the first N questions")
    parser.add_argument("--setups", default=",".join(SETUPS), help="comma-separated setups")
    args = parser.parse_args()

    settings = get_settings()
    questions = load_questions(EVAL_DIR / "questions.jsonl")[: args.limit]
    setups = [s for s in args.setups.split(",") if s]
    if settings.EMBEDDINGS_PROVIDER != "local" and "hybrid+prefix" in setups:
        setups.remove("hybrid+prefix")  # the prefix is a bge thing

    engine = create_engine(settings)
    try:
        if not await table_exists(engine, settings.vector_table):
            sys.exit(f"Table {settings.vector_table} not found: run scripts/ingest.py first.")
        pg_engine = create_pg_engine(engine)
        store = await create_vector_store(pg_engine, settings, get_embeddings(settings))

        await ranked_labels("vector", "warm up", store, settings)  # load model, open pool
        print(f"Retrieval eval: {len(questions)} questions x {len(setups)} setups")
        results = await run_retrieval(questions, setups, store, settings)
        print(f"\n{'setup':14} hit@5   MRR   avg ms")
        for setup, result in results.items():
            hit, mrr = scores(result, questions)
            avg = sum(result.millis) / len(result.millis)
            print(f"{setup:14} {hit:5.2f}  {mrr:4.2f}   {avg:6.0f}")

        answers = []
        if args.answers:
            print(f"\nAnswer eval with {settings.CHAT_MODEL}, {args.delay}s between calls:")
            rag = RagChain(store=store, settings=settings, llm=get_chat_model(settings))
            answers = await run_answers(questions, rag, args.delay)
    finally:
        await engine.dispose()

    report = EVAL_DIR / "results.md"
    write_report(report, questions, results, answers, settings)
    print(f"\nWrote {report.relative_to(EVAL_DIR.parents[1])}")


if __name__ == "__main__":
    run_async(main())
