"""Application settings.

Every setting comes from environment variables. They are loaded, lowest
priority first, from:

1. ``~/.explabs.env``  - where the Experiential Labs key already lives on
   this machine, so the key never has to be copied into the project;
2. ``backend/.env``    - project settings (DATABASE_URL, ADMIN_TOKEN, ...);
3. real environment variables (they win over both files).

Secrets are stored as ``SecretStr`` so they never show up in reprs or logs.
Use :func:`mask` when you need to show which key is in use.
"""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent
REPO_DIR = BACKEND_DIR.parent


def mask(secret: str | SecretStr | None) -> str:
    """Return at most the first 8 characters of a secret, for logs."""
    if isinstance(secret, SecretStr):
        secret = secret.get_secret_value()
    if not secret:
        return "<missing>"
    return secret[:8] + "..."


def to_sqlalchemy_url(url: str) -> str:
    """Turn Neon's ``postgresql://...`` URL into SQLAlchemy's psycopg3 form.

    Only the scheme changes. Query parameters such as ``sslmode=require``
    are kept exactly as Neon wrote them.
    """
    for prefix in ("postgresql+psycopg://", "postgresql://", "postgres://"):
        if url.startswith(prefix):
            return "postgresql+psycopg://" + url[len(prefix) :]
    raise ValueError(
        "DATABASE_URL is missing or invalid. Paste the connection string from "
        "the Neon console (it starts with postgresql://) into backend/.env"
    )


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(Path.home() / ".explabs.env", BACKEND_DIR / ".env"),
        env_file_encoding="utf-8-sig",  # also accepts files PowerShell wrote with a BOM
        extra="ignore",
    )

    # --- Database (Neon Postgres + pgvector) ---
    DATABASE_URL: SecretStr = SecretStr("")

    # --- LLM gateway (OpenAI-compatible) ---
    EXPLABS_API_KEY: SecretStr = SecretStr("")
    EXPLABS_BASE_URL: str = "https://api.experientiallabs.ai/v1"
    CHAT_MODEL: str = "gpt-6-luna"
    LLM_MAX_TOKENS: int = 1500
    LLM_TEMPERATURE: float = 0.1

    # --- Embeddings ---
    EMBEDDINGS_PROVIDER: Literal["local", "explabs"] = "local"
    LOCAL_EMBEDDING_MODEL: str = "BAAI/bge-small-en-v1.5"
    EXPLABS_EMBEDDING_MODEL: str = "text-embedding-3-small"
    EMBEDDING_DIM: int = 384
    # Where FastEmbed keeps the downloaded ONNX model (git-ignored).
    FASTEMBED_CACHE_DIR: Path = BACKEND_DIR / ".cache" / "fastembed"

    # --- Chunking, in tokens. bge-small reads at most 512 tokens, so the
    # defaults keep every chunk under that. Raise them for the explabs provider.
    CHUNK_MAX_TOKENS: int = 450  # an article longer than this gets split
    CHUNK_SIZE_TOKENS: int = 400  # size of each piece after splitting
    CHUNK_OVERLAP_TOKENS: int = 60

    # --- API behaviour ---
    # True on Vercel (set by vercel_app.py). The site is then public and has no
    # disk of its own, so uploads and deletes are off and /health says less.
    SERVERLESS: bool = False
    ADMIN_TOKEN: SecretStr = SecretStr("")
    CORS_ORIGINS: list[str] = ["http://localhost:3000"]
    CHAT_RATE_LIMIT_PER_MINUTE: int = 5
    ANSWER_CACHE_TTL_SECONDS: int = 3600
    MAX_UPLOAD_MB: int = 10
    DATA_DIR: Path = REPO_DIR / "data"

    @property
    def raw_dir(self) -> Path:
        """Files that `make ingest` and POST /ingest load (the Constitution lives here)."""
        return self.DATA_DIR / "raw"

    @property
    def uploads_dir(self) -> Path:
        """Files uploaded through the documents page."""
        return self.DATA_DIR / "uploads"

    @property
    def sqlalchemy_url(self) -> str:
        return to_sqlalchemy_url(self.DATABASE_URL.get_secret_value())

    @property
    def vector_table(self) -> str:
        """One table per provider and dimension, e.g. ``chunks_local_384``.

        Switching providers therefore means re-ingesting into a new table,
        never mixing vectors from two different models.
        """
        return f"chunks_{self.EMBEDDINGS_PROVIDER}_{self.EMBEDDING_DIM}"


@lru_cache
def get_settings() -> Settings:
    """Settings are read once and shared (FastAPI routes call this too)."""
    return Settings()
