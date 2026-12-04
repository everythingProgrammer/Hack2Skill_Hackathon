"""Phase 6: apply approved updates, keep an audit, export MSPDI and XER.

Done when: the exported files, read back in, contain exactly the approved
changes, and every other activity is unchanged.
"""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.db import SessionLocal
from app.main import app
from app.matching.embeddings import get_embedder
from app.models import ScheduleUpdate
from app.reports.extractor import get_extractor
from app.reports.schema import ExtractedItem, ExtractionResult
from app.schedule.mpxj_reader import read_xer
from app.schedule.mpxj_writer import read_mspdi

ROOT = Path(__file__).resolve().parents[2]
SAMPLE = ROOT / "TERMINAL BUILDING-AIRPORT.xer"
PLANNER = {"X-SiteSync-Role": "planner", "X-SiteSync-User": "Anita Sharma"}
SUPERVISOR = {"X-SiteSync-Role": "supervisor", "X-SiteSync-User": "Ravi Kumar"}


class FakeExtractor:
    model_name = "fake"

    def __init__(self, items):
        self.result = ExtractionResult(language="hinglish", items=items)

    def extract(self, text, report_date):
        return self.result


def item(location, activity, pct, finish=None):
    return ExtractedItem(location=location, activity=activity, percent_complete=pct, expected_completion=finish, source_phrase=activity)


def values(a):
    """The fields Phase 6 may change, from a parsed activity."""
    return (a.status, round(a.percent_complete, 3), a.actual_start, a.actual_finish, a.finish)


@pytest.fixture(scope="module")
def ctx(tmp_path_factory):
    with TestClient(app) as client:
        with open(SAMPLE, "rb") as fh:
            res = client.post("/api/projects/import-xer", files={"file": (SAMPLE.name, fh)})
        project_id = res.json()[0]["id"]
        yield client, project_id, tmp_path_factory.mktemp("exports")
    app.dependency_overrides.clear()


def report_and_decide(client, project_id, text, it, decision):
    app.dependency_overrides[get_extractor] = lambda: FakeExtractor([it])
    app.dependency_overrides[get_embedder] = lambda: None
    body = {"text": text, "project_id": project_id, "reporter_name": "Ravi Kumar", "report_date": "2026-12-03"}
    rep = client.post("/api/reports", json=body, headers=SUPERVISOR)
    assert rep.status_code == 200, rep.text
    entry = next(q for q in client.get(f"/api/review/queue?project_id={project_id}").json() if q["report"]["id"] == rep.json()["id"])
    res = client.post(f"/api/review/items/{entry['item_id']}/decision", json=decision(entry), headers=PLANNER)
    assert res.status_code == 200, res.text
    return res.json()


def activity(client, project_id, code):
    return client.get(f"/api/projects/{project_id}/activities?q={code}").json()["activities"][0]


def download(client, project_id, fmt, folder):
    res = client.get(f"/api/projects/{project_id}/export.{fmt}")
    assert res.status_code == 200, res.text
    assert f".{fmt}" in res.headers["content-disposition"]
    path = folder / f"export.{fmt}"
    path.write_bytes(res.content)
    return path


def test_apply_export_and_reimport(ctx):
    client, project_id, folder = ctx
    original = {a.activity_id: a for a in read_xer(SAMPLE)[0].activities}

    # Three reports: two approved (one with the planner's own edits), one rejected.
    slab = report_and_decide(
        client, project_id, "Part 3 first floor slab 60 percent, 20 tareekh tak khatam",
        item("Part 3, First Floor", "slab casting", 60, "2026-12-20"),
        lambda e: {"decision": "approve", "activity_id": e["match"]["candidates"][0]["activity"]["id"]},
    )
    assert slab["approved"]["activity"]["activity_id"] == "BA-P3-140"
    piles = activity(client, project_id, "BA-P1-30")
    done = report_and_decide(
        client, project_id, "Part 1 piling khatam ho gaya", item("Part 1", "piling", 100),
        lambda e: {"decision": "approve", "activity_id": piles["id"], "percent_complete": 100, "note": "site confirmed"},
    )
    report_and_decide(
        client, project_id, "Part 2 excavation 30", item("Part 2", "excavation", 30),
        lambda e: {"decision": "reject", "note": "already reported"},
    )

    # Approving alone changed nothing, and an export now matches the original file.
    assert activity(client, project_id, "BA-P3-140")["percent_complete"] == 0
    xer0 = read_xer(download(client, project_id, "xer", folder))[0]
    assert {a.activity_id: values(a) for a in xer0.activities} == {k: values(a) for k, a in original.items()}

    # Only the planner can apply.
    assert client.post(f"/api/review/apply?project_id={project_id}", headers=SUPERVISOR).status_code == 403
    assert client.get(f"/api/review/updates?project_id={project_id}").json()["pending"] == 2
    res = client.post(f"/api/review/apply?project_id={project_id}", headers=PLANNER)
    assert res.status_code == 200, res.text
    applied = res.json()["applied"]
    assert [u["activity"]["activity_id"] for u in applied] == ["BA-P3-140", "BA-P1-30"]
    assert res.json()["pending"] == 0

    s, p = applied
    assert s["before"]["percent_complete"] == 0 and s["before"]["status"] == "NOT_STARTED"
    assert s["after"]["percent_complete"] == 60 and s["after"]["status"] == "IN_PROGRESS"
    assert s["after"]["actual_start"].startswith("2026-12-03") and s["after"]["finish"].startswith("2026-12-20")
    assert p["after"]["status"] == "COMPLETED" and p["after"]["actual_finish"].startswith("2026-12-03")
    assert s["applied_by"] == "Anita Sharma"

    # Applying again does nothing (each decision is applied once).
    assert client.post(f"/api/review/apply?project_id={project_id}", headers=PLANNER).json()["applied"] == []

    # The audit trail shows the decision and what it changed; the report text is untouched.
    trail = {d["id"]: d for d in client.get(f"/api/review/decisions?project_id={project_id}").json()}
    assert trail[slab["id"]]["applied"]["after"]["percent_complete"] == 60
    assert trail[slab["id"]]["report"]["text"] == "Part 3 first floor slab 60 percent, 20 tareekh tak khatam"
    assert trail[done["id"]]["applied"]["before"]["status"] == "NOT_STARTED"
    assert all(d["applied"] is None for d in trail.values() if d["decision"] != "approve")
    with SessionLocal() as db:
        u = db.query(ScheduleUpdate).first()
        u.applied_by = "someone else"
        with pytest.raises(ValueError):
            db.commit()

    changed = {"BA-P3-140", "BA-P1-30"}

    # XER export, read back with the same reader the app imports with.
    xer = read_xer(download(client, project_id, "xer", folder))[0]
    back = {a.activity_id: a for a in xer.activities}
    assert len(back) == len(original) and len(xer.relationships) == len(read_xer(SAMPLE)[0].relationships)
    assert values(back["BA-P3-140"])[:2] == ("IN_PROGRESS", 60.0)
    assert back["BA-P3-140"].actual_start.isoformat() == s["after"]["actual_start"]
    assert back["BA-P3-140"].finish.date().isoformat() == "2026-12-20"
    assert values(back["BA-P1-30"])[:2] == ("COMPLETED", 100.0)
    assert back["BA-P1-30"].actual_finish.isoformat() == p["after"]["actual_finish"]
    for code, a in original.items():
        if code not in changed:
            assert values(back[code]) == values(a), code

    # MSPDI export (Microsoft Project XML), read back.
    xml = read_mspdi(download(client, project_id, "xml", folder))
    by_code = {v["activity_id"]: v for v in xml.values()}
    assert len(by_code) == len(original)
    assert by_code["BA-P3-140"]["percent_complete"] == 60
    assert by_code["BA-P3-140"]["actual_start"].isoformat() == s["after"]["actual_start"]
    assert by_code["BA-P3-140"]["finish"].date().isoformat() == "2026-12-20"
    assert by_code["BA-P1-30"]["percent_complete"] == 100
    assert by_code["BA-P1-30"]["actual_finish"].isoformat() == p["after"]["actual_finish"]
    for code, a in original.items():
        if code not in changed:
            assert by_code[code]["percent_complete"] == round(a.duration_percent_complete), code
            assert by_code[code]["actual_start"] == a.actual_start and by_code[code]["actual_finish"] == a.actual_finish, code

    # And the exported XER imports back into SiteSync with the changes in place.
    with open(folder / "export.xer", "rb") as fh:
        again = client.post("/api/projects/import-xer", files={"file": ("reimport.xer", fh)}).json()[0]["id"]
    assert activity(client, again, "BA-P3-140")["percent_complete"] == 60
    assert activity(client, again, "BA-P1-30")["status"] == "COMPLETED"


def test_export_rejects_unknown_format(ctx):
    client, project_id, _ = ctx
    assert client.get(f"/api/projects/{project_id}/export.pdf").status_code == 404
