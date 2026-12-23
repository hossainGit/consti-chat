"""Embedding models, chosen by ``EMBEDDINGS_PROVIDER``.

* ``local`` (default): FastEmbed runs ``BAAI/bge-small-en-v1.5`` on your CPU.
  Free, no API calls. The ~70 MB model downloads once into
  ``backend/.cache/fastembed``. It reads at most 512 tokens per text, which
  is why the default chunk sizes stay below that.
* ``explabs``: ``text-embedding-3-small`` through the gateway, shortened to
  384 dimensions. Paid (about $0.02 per million tokens).

Both return 384-number vectors by default, but they are *different* vector
spaces. That is why each provider gets its own table (``chunks_<provider>_<dim>``).
"""

from langchain_core.embeddings import Embeddings

from app.config import Settings


def get_embeddings(settings: Settings) -> Embeddings:
    if settings.EMBEDDINGS_PROVIDER == "local":
        from langchain_community.embeddings import FastEmbedEmbeddings

        return FastEmbedEmbeddings(
            model_name=settings.LOCAL_EMBEDDING_MODEL,
            cache_dir=str(settings.FASTEMBED_CACHE_DIR),
        )

    from langchain_openai import OpenAIEmbeddings

    return OpenAIEmbeddings(
        model=settings.EXPLABS_EMBEDDING_MODEL,
        dimensions=settings.EMBEDDING_DIM,
        base_url=settings.EXPLABS_BASE_URL,
        api_key=settings.EXPLABS_API_KEY,
        # Send plain strings. By default the client sends token IDs, which
        # OpenAI accepts but other OpenAI-compatible gateways may not.
        check_embedding_ctx_length=False,
    )
