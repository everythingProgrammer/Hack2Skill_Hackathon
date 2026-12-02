import os
import tempfile
from pathlib import Path

# Use a throwaway database for tests, never the real data/sitesync.db.
_tmp = tempfile.mkdtemp(prefix="sitesync-test-")
os.environ["DATABASE_URL"] = f"sqlite:///{Path(_tmp) / 'test.db'}"
