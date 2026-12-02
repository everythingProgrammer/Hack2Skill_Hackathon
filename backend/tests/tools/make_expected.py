"""Rebuild the expected-results fixtures from the raw sample XER files.

Run from backend/:  python -m tests.tools.make_expected
"""

import json
from pathlib import Path

from .raw_xer import expected_results

ROOT = Path(__file__).resolve().parents[3]
FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"

SAMPLES = {
    # file name: (encoding of the names in that file, fixture name)
    "TERMINAL BUILDING-AIRPORT.xer": ("windows-1252", "terminal_building_expected.json"),
    "Detailed Program.xer": ("windows-1256", "detailed_program_expected.json"),
}

if __name__ == "__main__":
    FIXTURES.mkdir(exist_ok=True)
    for name, (encoding, fixture) in SAMPLES.items():
        data = expected_results(ROOT / name, encoding)
        (FIXTURES / fixture).write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"{fixture}: {data['counts']}")
