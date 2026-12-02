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

# Not used until Phase 3. Empty is fine for now.
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
