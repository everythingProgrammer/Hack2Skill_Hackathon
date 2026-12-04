"""Start the demo from a clean slate.

Stop the backend first (Ctrl+C in its terminal), then from backend/:
    .venv/bin/python -m scripts.demo_reset

What it does:
  1. Moves the current database to data/backups/ (nothing is deleted).
  2. Creates a fresh database.
  3. Imports TERMINAL BUILDING-AIRPORT.xer through the app's own import
     endpoint, so the original file is kept for exports.
Then start the backend again as usual.
"""

import shutil
import sys
from datetime import datetime
from pathlib import Path

from app.config import DATABASE_URL, PROJECT_ROOT

DEMO_XER = PROJECT_ROOT / "TERMINAL BUILDING-AIRPORT.xer"


def backend_running() -> bool:
    import socket

    with socket.socket() as s:
        s.settimeout(0.3)
        return s.connect_ex(("127.0.0.1", 8000)) == 0


def main() -> int:
    if not DATABASE_URL.startswith("sqlite:///"):
        sys.exit("demo_reset only works with the SQLite database.")
    if backend_running() and "--force" not in sys.argv:
        sys.exit("The backend is still running on port 8000. Stop it (Ctrl+C), then run this again.")

    db_file = Path(DATABASE_URL.removeprefix("sqlite:///"))
    if db_file.exists():
        backups = db_file.parent / "backups"
        backups.mkdir(parents=True, exist_ok=True)
        target = backups / f"{db_file.stem}-{datetime.now():%Y%m%d-%H%M%S}{db_file.suffix}"
        shutil.move(str(db_file), target)
        print(f"Old database moved to {target}")

    # Import through the app itself, so the reset uses exactly the code the demo uses.
    from fastapi.testclient import TestClient

    from app.main import app

    with TestClient(app) as client, open(DEMO_XER, "rb") as fh:
        res = client.post("/api/projects/import-xer", files={"file": (DEMO_XER.name, fh)})
        if res.status_code != 200:
            sys.exit(f"Import failed: {res.status_code} {res.text}")
        p = res.json()[0]
        print(f"Imported {p['name']} ({p['counts']['activities']} activities, "
              f"{p['counts']['relationships']} relationships) as project {p['id']}.")
    print("Fresh demo database ready. Start the backend again.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
