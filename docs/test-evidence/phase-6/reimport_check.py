"""Phase 6 re-import check.

Reads the two exported files back with MPXJ and compares them with the
original TERMINAL BUILDING-AIRPORT.xer and with what the app says it applied.

  - Every applied activity carries its final 'after' values (percent, status,
    actual start, actual finish, finish) in both exports. MSPDI has no P6
    status field, so status is checked in the XER only.
  - Every other activity is unchanged from the original file.
  - Activity and relationship counts are unchanged.

Run from backend/ with the backend running (it reads GET /api/review/updates):
    .venv/bin/python ../docs/test-evidence/phase-6/reimport_check.py
If the backend is not running it uses the saved 07-updates.json instead.
"""

import json
import sys
import urllib.request
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from app.schedule.mpxj_reader import _ensure_jvm, read_xer  # noqa: E402
from app.schedule.mpxj_writer import read_mspdi  # noqa: E402

PROJECT_ID = 1
ORIGINAL = ROOT / "TERMINAL BUILDING-AIRPORT.xer"
EXPORT_XER = HERE / "sitesync-update.xer"
EXPORT_XML = HERE / "sitesync-update.xml"

failures: list[str] = []


def check(ok: bool, what: str) -> None:
    if not ok:
        failures.append(what)


def minute(value) -> str | None:
    if value is None:
        return None
    if isinstance(value, str):
        value = datetime.fromisoformat(value)
    return value.strftime("%Y-%m-%d %H:%M")


def load_updates() -> list[dict]:
    try:
        url = f"http://localhost:8000/api/review/updates?project_id={PROJECT_ID}"
        with urllib.request.urlopen(url, timeout=10) as r:
            data = json.load(r)
        print(f"Applied updates read from {url}")
    except OSError:
        data = json.loads((HERE / "07-updates.json").read_text())
        print("Backend not running; applied updates read from 07-updates.json")
    return data["applied"]


def mspdi_relationship_count(path: Path) -> int:
    _ensure_jvm()
    from org.mpxj.mspdi import MSPDIReader

    return sum(len(list(t.getPredecessors())) for t in MSPDIReader().read(str(path)).getTasks())


def main() -> int:
    updates = load_updates()
    # Newest first: the first update seen for an activity holds its final values.
    final: dict[str, dict] = {}
    for u in updates:
        final.setdefault(u["activity"]["activity_id"], u["after"])
    print(f"{len(updates)} applied updates on {len(final)} activities: {', '.join(sorted(final))}\n")

    original = read_xer(ORIGINAL)[0]
    exported = read_xer(EXPORT_XER)[0]
    orig = {a.activity_id: a for a in original.activities}
    xer = {a.activity_id: a for a in exported.activities}
    xml = {v["activity_id"]: v for v in read_mspdi(EXPORT_XML).values()}

    # Counts
    xml_rels = mspdi_relationship_count(EXPORT_XML)
    print(f"Activities:    original {len(orig)}, XER {len(xer)}, MSPDI {len(xml)}")
    print(f"Relationships: original {len(original.relationships)}, XER {len(exported.relationships)}, MSPDI {xml_rels}")
    check(len(orig) == len(xer) == len(xml), "activity counts differ")
    check(set(orig) == set(xer) == set(xml), "activity ids differ")
    check(len(original.relationships) == len(exported.relationships) == xml_rels, "relationship counts differ")

    # Applied activities carry the 'after' values
    print("\nApplied activities (expected = app's final 'after' value):")
    for aid, after in sorted(final.items()):
        o, x, m = orig[aid], xer[aid], xml[aid]
        pct_xml = m["physical_percent_complete"] if o.percent_complete_type == "PHYSICAL" else m["percent_complete"]
        rows = [
            ("percent", after["percent_complete"], x.percent_complete, pct_xml),
            ("status", after["status"], x.status, "(n/a)"),
            ("actual start", minute(after["actual_start"]), minute(x.actual_start), minute(m["actual_start"])),
            ("actual finish", minute(after["actual_finish"]), minute(x.actual_finish), minute(m["actual_finish"])),
            ("finish", minute(after["finish"]), minute(x.finish), minute(m["finish"])),
        ]
        print(f"  {aid} {o.name} (% type {o.percent_complete_type})")
        for field, want, got_xer, got_xml in rows:
            ok_xer = got_xer == want
            ok_xml = got_xml == "(n/a)" or got_xml == want
            check(ok_xer, f"{aid} {field}: XER has {got_xer!r}, expected {want!r}")
            check(ok_xml, f"{aid} {field}: MSPDI has {got_xml!r}, expected {want!r}")
            mark = "ok" if ok_xer and ok_xml else "MISMATCH"
            print(f"    {field:<13} expected {want!s:<18} XER {got_xer!s:<18} MSPDI {got_xml!s:<18} {mark}")

    # Every other activity is unchanged
    unchanged = 0
    for aid, o in orig.items():
        if aid in final:
            continue
        x, m = xer[aid], xml[aid]
        pct_xml = m["physical_percent_complete"] if o.percent_complete_type == "PHYSICAL" else m["percent_complete"]
        same = True
        for field, want, got_xer, got_xml in [
            ("percent", o.percent_complete, x.percent_complete, pct_xml),
            ("status", o.status, x.status, None),
            ("actual start", minute(o.actual_start), minute(x.actual_start), minute(m["actual_start"])),
            ("actual finish", minute(o.actual_finish), minute(x.actual_finish), minute(m["actual_finish"])),
            ("finish", minute(o.finish), minute(x.finish), minute(m["finish"])),
        ]:
            if got_xer != want:
                same = False
                failures.append(f"{aid} {field} changed in XER: {want!r} -> {got_xer!r}")
            if field != "status" and got_xml != want:
                same = False
                failures.append(f"{aid} {field} changed in MSPDI: {want!r} -> {got_xml!r}")
        unchanged += same
    print(f"\nOther activities identical to the original in both exports: {unchanged} of {len(orig) - len(final)}")

    print()
    if failures:
        print(f"FAIL: {len(failures)} problem(s)")
        for f in failures:
            print("  -", f)
        return 1
    print("PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
