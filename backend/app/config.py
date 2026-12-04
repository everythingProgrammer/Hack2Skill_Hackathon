"""Settings read from the .env file in the project root.

Copy .env.example to .env and fill in your own values. The .env file is
git-ignored, so keys never end up in the repository.
"""

import os
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(PROJECT_ROOT / ".env")

# SQLite file lives in data/ at the project root unless .env says otherwise.
DATABASE_URL = os.getenv(
    "DATABASE_URL", f"sqlite:///{PROJECT_ROOT / 'data' / 'sitesync.db'}"
)

# Needed from Phase 3 for report extraction.
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.8-flash")

# Alternative to an API key: Gemini through Vertex AI on a Google Cloud project
# (billed to that project's billing account, so Cloud credits apply).
# Sign in once with:  gcloud auth application-default login
USE_VERTEX_AI = os.getenv("GOOGLE_GENAI_USE_VERTEXAI", "").lower() in ("1", "true", "yes")
GOOGLE_CLOUD_PROJECT = os.getenv("GOOGLE_CLOUD_PROJECT", "")
GOOGLE_CLOUD_LOCATION = os.getenv("GOOGLE_CLOUD_LOCATION", "global")


def gemini_status() -> str:
    if USE_VERTEX_AI:
        return f"Vertex AI ({GOOGLE_CLOUD_PROJECT or 'no project set'})"
    return "key set" if GEMINI_API_KEY else "no key (add GEMINI_API_KEY to .env)"

# Phase 4: matching. Embeddings add a "meaning" score; set MATCH_USE_EMBEDDINGS=false to turn off.
EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "text-embedding-005")
MATCH_USE_EMBEDDINGS = os.getenv("MATCH_USE_EMBEDDINGS", "true").lower() in ("1", "true", "yes")

# Phase 6: original schedule files are kept here so exports start from them.
# Defaults to an "uploads" folder next to the SQLite file (data/uploads).
UPLOADS_DIR = Path(
    os.getenv("UPLOADS_DIR")
    or (Path(DATABASE_URL.removeprefix("sqlite:///")).parent / "uploads"
        if DATABASE_URL.startswith("sqlite:///") else PROJECT_ROOT / "data" / "uploads")
)


def gemini_http_options():
    """Every Gemini call gets a time limit, and timeouts or dropped connections are
    retried. Without this a stalled connection waits forever (seen in the Phase 7 eval)."""
    from google.genai import types

    return types.HttpOptions(timeout=90_000, retry_options=types.HttpRetryOptions(attempts=3))
