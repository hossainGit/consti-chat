"""The backend's entry point on Vercel (see vercel.json). Locally, use app.main.

The settings below must be in place before ``app.main`` is imported, because
importing it reads them.
"""

import os
from pathlib import Path

os.environ["SERVERLESS"] = "true"  # read-only site: see SERVERLESS in app/config.py
# vercel_build.py put the embedding model here. Never try to download it at run time.
os.environ["FASTEMBED_CACHE_DIR"] = str(Path(__file__).parent / "model_cache")
os.environ["HF_HUB_OFFLINE"] = "1"

from app.main import app  # noqa: E402
from app.prefix import PathPrefix  # noqa: E402

# Vercel passes on the full public path, e.g. /api/chat, but the route is /chat.
app.add_middleware(PathPrefix, prefix="/api")
