"""Turn parsed articles or plain pages into chunks ready for embedding.

Rules:
* One chunk per article. An article longer than ``CHUNK_MAX_TOKENS`` is split
  with ``RecursiveCharacterTextSplitter`` into ``CHUNK_SIZE_TOKENS`` pieces
  with ``CHUNK_OVERLAP_TOKENS`` overlap. Every piece keeps the article's metadata.
* Each chunk's text starts with a short heading ("Article 27: Equality before
  law" + Part/Chapter). Vector search and keyword search then also match
  on article titles, and the LLM always sees which article a piece is from.
* ``content_hash`` (SHA-256 of the chunk text) makes ingestion idempotent:
  a chunk whose hash is already stored is skipped.

Tokens are counted with tiktoken's ``cl100k_base``, a good approximation of
the embedding model's own tokenizer.
"""

import hashlib
from dataclasses import dataclass
from functools import lru_cache

import tiktoken
from langchain_text_splitters import RecursiveCharacterTextSplitter

from app.config import Settings
from app.ingest.constitution_parser import Article

ENCODING = "cl100k_base"
# Try to split between clauses first, then sentences, then words.
SEPARATORS = ["\n\n", "\n", "; ", ". ", " ", ""]


@dataclass
class DocInfo:
    """The document a chunk belongs to (a row of the ``documents`` table)."""

    document_id: str
    source: str
    title: str


@dataclass
class Chunk:
    text: str  # what gets embedded and searched
    metadata: dict  # columns of the vector table + extras stored as JSON


@lru_cache
def _encoding() -> tiktoken.Encoding:
    return tiktoken.get_encoding(ENCODING)


def count_tokens(text: str) -> int:
    return len(_encoding().encode(text))


def content_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def make_splitter(settings: Settings) -> RecursiveCharacterTextSplitter:
    return RecursiveCharacterTextSplitter.from_tiktoken_encoder(
        encoding_name=ENCODING,
        chunk_size=settings.CHUNK_SIZE_TOKENS,
        chunk_overlap=settings.CHUNK_OVERLAP_TOKENS,
        separators=SEPARATORS,
    )


def article_heading(article: Article) -> str:
    """E.g. 'Article 48: The President' + newline + 'Part IV - ... / Chapter I - ...'."""
    if article.article_no == "Preamble":
        first = "Preamble"
    elif article.article_no and not article.omitted:
        first = f"Article {article.article_no}: {article.article_title}"
    else:
        first = article.article_title  # already says "(omitted)"
    location = " / ".join(x for x in (article.part, article.chapter) if x)
    return f"{first}\n{location}" if location else first


def chunk_articles(articles: list[Article], doc: DocInfo, settings: Settings) -> list[Chunk]:
    splitter = make_splitter(settings)
    chunks: list[Chunk] = []
    for article in articles:
        if count_tokens(article.body) <= settings.CHUNK_MAX_TOKENS:
            pieces = [article.body]
        else:
            pieces = splitter.split_text(article.body)

        heading = article_heading(article)
        for i, piece in enumerate(pieces):
            if len(pieces) > 1:  # "Article 152: Interpretation (part 2 of 3)"
                first_line, _, rest = heading.partition("\n")
                label = f"{first_line} (part {i + 1} of {len(pieces)})\n{rest}".rstrip()
            else:
                label = heading
            text = f"{label}\n\n{piece}"
            chunks.append(
                Chunk(
                    text=text,
                    metadata={
                        # own columns in the vector table
                        "document_id": doc.document_id,
                        "source": doc.source,
                        "doc_title": doc.title,
                        "part": article.part,
                        "article_no": article.article_no,
                        "article_title": article.article_title,
                        "page": None,
                        "chunk_index": len(chunks),
                        "content_hash": content_hash(text),
                        # extras, stored in the JSON column
                        "chapter": article.chapter,
                        "amendment_notes": article.amendment_notes,
                        "position": article.position,
                    },
                )
            )
    return chunks


def chunk_pages(
    pages: list[tuple[str, int | None]], doc: DocInfo, settings: Settings
) -> list[Chunk]:
    """Chunk a generic PDF/Markdown/text file. ``pages`` is [(text, page_no)]."""
    splitter = make_splitter(settings)
    chunks: list[Chunk] = []
    for page_text, page_no in pages:
        for piece in splitter.split_text(page_text):
            heading = doc.title if page_no is None else f"{doc.title} (page {page_no})"
            text = f"{heading}\n\n{piece}"
            chunks.append(
                Chunk(
                    text=text,
                    metadata={
                        "document_id": doc.document_id,
                        "source": doc.source,
                        "doc_title": doc.title,
                        "part": None,
                        "article_no": None,
                        "article_title": None,
                        "page": page_no,
                        "chunk_index": len(chunks),
                        "content_hash": content_hash(text),
                    },
                )
            )
    return chunks
