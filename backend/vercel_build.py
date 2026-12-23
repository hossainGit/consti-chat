"""Build step on Vercel: put the embedding model next to the code.

A Vercel function has no disk of its own to keep a download on, so the model
(~70 MB) is downloaded once per build and shipped with the function.
"""

import shutil
from pathlib import Path

from fastembed import TextEmbedding

from app.config import get_settings

MODEL_CACHE = Path(__file__).parent / "model_cache"


def replace_links_with_files(cache: Path) -> None:
    """The download is a folder of links into ``blobs`` folders. Keep plain files only."""
    for link in [p for p in cache.rglob("*") if p.is_symlink()]:
        target = link.resolve(strict=True)
        link.unlink()
        shutil.copyfile(target, link)
    for blobs in [p for p in cache.rglob("blobs") if p.is_dir()]:
        shutil.rmtree(blobs)


if __name__ == "__main__":
    settings = get_settings()
    if settings.EMBEDDINGS_PROVIDER == "local":
        TextEmbedding(model_name=settings.LOCAL_EMBEDDING_MODEL, cache_dir=str(MODEL_CACHE))
        replace_links_with_files(MODEL_CACHE)
        print(f"Embedding model {settings.LOCAL_EMBEDDING_MODEL} is ready in {MODEL_CACHE.name}/")
