"""Read generic documents (PDF, Markdown, plain text) as a list of pages.

The Constitution's HTML has its own parser (``constitution_parser.py``);
every other file goes through here.
"""

from pathlib import Path

SUPPORTED_SUFFIXES = {".pdf", ".md", ".txt"}


def load_pages(path: Path) -> list[tuple[str, int | None]]:
    """Return ``[(text, page_number)]``. Page numbers are 1-based; None for text files."""
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        from langchain_community.document_loaders import PyPDFLoader

        docs = PyPDFLoader(str(path)).load()
        # PyPDFLoader counts pages from 0; people count from 1.
        return [(d.page_content, int(d.metadata.get("page", 0)) + 1) for d in docs]
    if suffix in (".md", ".txt"):
        # utf-8-sig drops the invisible "byte order mark" some Windows editors
        # put at the start; errors="replace" keeps a stray bad byte from
        # failing the whole file.
        return [(path.read_text(encoding="utf-8-sig", errors="replace"), None)]
    raise ValueError(f"Unsupported file type {suffix!r}; use one of {sorted(SUPPORTED_SUFFIXES)}")
