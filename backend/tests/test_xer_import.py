"""Phase 1 "done when" test.

Upload sample XER files through the API and check that what lands in the
database matches expected results built from the raw XER tables (without
MPXJ): activity IDs, names, WBS, dates, relationships and progress fields.
"""

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.db import SessionLocal
from app.main import app
from app.schedule.mpxj_reader import detect_xer_charset
from app.models import Activity, Relationship, WbsNode
from tests.tools.raw_xer import expected_results

ROOT = Path(__file__).resolve().parents[2]
FIXTURES = Path(__file__).parent / "fixtures"


def _iso(value):
    return value.isoformat(timespec="minutes") if value else None


def _upload(client: TestClient, file_name: str) -> dict:
    with open(ROOT / file_name, "rb") as fh:
        res = client.post("/api/projects/import-xer", files={"file": (file_name, fh)})
    assert res.status_code == 200, res.text
    projects = res.json()
    assert len(projects) == 1
    return projects[0]


def _actual(project_id: int) -> dict:
    with SessionLocal() as db:
        wbs = db.scalars(select(WbsNode).where(WbsNode.project_id == project_id)).all()
        acts = db.scalars(select(Activity).where(Activity.project_id == project_id)).all()
        rels = db.scalars(select(Relationship).where(Relationship.project_id == project_id)).all()
        wbs_code = {w.id: w.code for w in wbs}
        act_code = {a.id: a.activity_id for a in acts}
        return {
            "wbs": sorted([{"code": w.code, "name": w.name} for w in wbs], key=lambda w: w["code"]),
            "activities": {
                a.activity_id: {
                    "activity_id": a.activity_id,
                    "name": a.name,
                    "wbs_code": wbs_code.get(a.wbs_id),
                    "activity_type": a.activity_type,
                    "status": a.status,
                    "percent_complete_type": a.percent_complete_type,
                    "percent_complete": a.percent_complete,
                    "start": _iso(a.start),
                    "finish": _iso(a.finish),
                    "actual_start": _iso(a.actual_start),
                    "actual_finish": _iso(a.actual_finish),
                }
                for a in acts
            },
            "relationships": sorted(
                [
                    {
                        "predecessor": act_code[r.predecessor_id],
                        "successor": act_code[r.successor_id],
                        "type": r.type,
                        "lag_hours": r.lag_hours,
                    }
                    for r in rels
                ],
                key=lambda r: (r["predecessor"], r["successor"]),
            ),
        }


def _differences(expected: dict, actual: dict) -> list[str]:
    diffs = []
    for exp in expected["activities"]:
        got = actual["activities"].get(exp["activity_id"])
        if got is None:
            diffs.append(f"missing activity {exp['activity_id']}")
            continue
        for key, value in exp.items():
            if key == "percent_complete":
                if abs(got[key] - value) > 0.5:
                    diffs.append(f"{exp['activity_id']} {key}: expected {value}, got {got[key]}")
            elif got[key] != value:
                diffs.append(f"{exp['activity_id']} {key}: expected {value!r}, got {got[key]!r}")
    if actual["wbs"] != expected["wbs"]:
        diffs.append("WBS codes or names differ")
    if actual["relationships"] != expected["relationships"]:
        diffs.append("relationships differ")
    return diffs


@pytest.mark.parametrize(
    "file_name, fixture",
    [
        ("TERMINAL BUILDING-AIRPORT.xer", "terminal_building_expected.json"),
        ("Detailed Program.xer", "detailed_program_expected.json"),  # Arabic names, real progress
    ],
)
def test_import_matches_expected_results(file_name, fixture):
    expected = json.loads((FIXTURES / fixture).read_text(encoding="utf-8"))
    with TestClient(app) as client:
        summary = _upload(client, file_name)

    assert summary["code"] == expected["project"]["code"]
    assert summary["name"] == expected["project"]["name"]
    assert summary["data_date"][:16] == expected["project"]["data_date"]
    assert summary["counts"] == expected["counts"]

    diffs = _differences(expected, _actual(summary["id"]))
    assert not diffs, f"{len(diffs)} differences, first ones:\n" + "\n".join(diffs[:15])


def test_large_sample_counts_match_raw_tables():
    expected = expected_results(ROOT / "Expressway Project.xer", "latin-1")  # names are plain ASCII
    with TestClient(app) as client:
        summary = _upload(client, "Expressway Project.xer")
    assert summary["counts"] == expected["counts"]
    assert summary["code"] == expected["project"]["code"]


@pytest.mark.parametrize(
    "file_name, charset",
    [
        ("TERMINAL BUILDING-AIRPORT.xer", "windows-1252"),
        ("Detailed Program.xer", "windows-1256"),
        ("Expressway Project.xer", "windows-1252"),
    ],
)
def test_detects_name_encoding(file_name, charset):
    assert detect_xer_charset((ROOT / file_name).read_bytes()) == charset


def test_rejects_non_xer_upload():
    with TestClient(app) as client:
        res = client.post("/api/projects/import-xer", files={"file": ("notes.txt", b"hello")})
    assert res.status_code == 400
