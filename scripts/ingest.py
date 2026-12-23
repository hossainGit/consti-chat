"""Ingest every supported file in data/raw (Constitution HTML, PDF, MD, TXT).

Safe to run again: unchanged chunks are skipped, so a second run adds 0.
Prints the parser's article count and samples first, so you can sanity-check.

Run from the repo root:
    uv run --project backend python scripts/ingest.py
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))  # find `app`

from app.config import get_settings  # noqa: E402
from app.db import (  # noqa: E402
    create_engine,
    create_pg_engine,
    create_vector_store,
    ensure_vector_table,
    run_async,
    run_migrations,
)
from app.embeddings import get_embeddings  # noqa: E402
from app.ingest.chunker import DocInfo, chunk_articles, count_tokens  # noqa: E402
from app.ingest.constitution_parser import parse_constitution  # noqa: E402
from app.ingest.pipeline import HTML_SUFFIXES, ingest_path, ingestible_files  # noqa: E402

sys.stdout.reconfigure(encoding="utf-8")
SAMPLE_ARTICLES = ("2A", "27", "33")


def show_constitution(path: Path, settings) -> None:
    """Print what the parser and chunker make of the Constitution."""
    articles = parse_constitution(path.read_text(encoding="utf-8"))
    numbered = [a for a in articles if a.article_no not in (None, "Preamble") and not a.omitted]
    omitted = [a.article_title for a in articles if a.omitted]
    inserted = [a.article_no for a in numbered if not a.article_no.isdigit()]
    print(f"Parsed {path.name}: {len(articles)} entries")
    print(f"  {len(numbered)} numbered articles, incl. {len(inserted)} inserted:")
    print(f"    {', '.join(inserted)}")
    print(f"  1 preamble, {len(omitted)} omitted provisions: {'; '.join(omitted)}")
    print(f"  {sum(len(a.amendment_notes) for a in articles)} amendment notes moved to metadata")

    by_no = {a.article_no: a for a in articles}
    for no in SAMPLE_ARTICLES:
        a = by_no[no]
        body = a.body if len(a.body) < 400 else a.body[:400] + " ..."
        print(f"\n  --- Article {no}: {a.article_title}  ({a.part})")
        print("  " + body.replace("\n", "\n  "))
        print(f"  amendment_notes: {a.amendment_notes}")

    chunks = chunk_articles(articles, DocInfo("-", "-", "-"), settings)
    split = sorted(
        {c.metadata["article_no"] for c in chunks if "(part " in c.text.split("\n")[0]},
        key=lambda no: (len(no), no),  # "47" before "152"
    )
    tokens = [count_tokens(c.text) for c in chunks]
    print(
        f"\n  {len(chunks)} chunks; split articles: {', '.join(split)}; "
        f"tokens per chunk: max {max(tokens)}, median {sorted(tokens)[len(tokens) // 2]}"
    )


async def main() -> None:
    settings = get_settings()
    raw_dir = settings.DATA_DIR / "raw"
    files = ingestible_files(raw_dir)
    if not files:
        print(f"No files to ingest in {raw_dir}")
        return
    for path in files:
        if path.suffix.lower() in HTML_SUFFIXES:
            show_constitution(path, settings)

    engine = create_engine(settings)
    pg_engine = create_pg_engine(engine)
    await run_migrations(engine)
    await ensure_vector_table(engine, pg_engine, settings)
    embeddings = get_embeddings(settings)
    store = await create_vector_store(pg_engine, settings, embeddings)

    print(f"\nIngesting into {settings.vector_table} ...")
    try:
        for path in files:
            r = await ingest_path(
                path, engine=engine, store=store, embeddings=embeddings, settings=settings
            )
            print(
                f"  {r.source}: {r.total_chunks} chunks ({r.added} added, {r.removed} removed, "
                f"{r.total_chunks - r.added} unchanged), {r.articles} articles, {r.seconds}s"
            )
    finally:
        await engine.dispose()


if __name__ == "__main__":
    run_async(main())
