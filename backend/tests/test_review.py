"""Phase 5: roles and planner review.

Done when: a supervisor's report appears in the planner's queue; approving changes
nothing yet, rejecting leaves the schedule as it was.
"""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.db import SessionLocal
from app.main import app
from app.matching.embeddings import get_embedder
from app.models import PlannerDecision
from app.reports.extractor import get_extractor
from app.reports.schema import ExtractedItem, ExtractionResult

ROOT = Path(__file__).resolve().parents[2]
PLANNER = {"X-SiteSync-Role": "planner", "X-SiteSync-User": "Anita Sharma"}
SUPERVISOR = {"X-SiteSync-Role": "supervisor", "X-SiteSync-User": "Ravi Kumar"}


class FakeExtractor:
    model_name = "fake"

    def __init__(self, result):
        self.result = result
        self.seen = []

    def extract(self, text, report_date):
        self.seen.append(text)
        return self.result


@pytest.fixture(scope="module")
def ctx():
    with TestClient(app) as client:
        with open(ROOT / "TERMINAL BUILDING-AIRPORT.xer", "rb") as fh:
            project_id = client.post("/api/projects/import-xer", files={"file": ("t.xer", fh)}).json()[0]["id"]
        yield client, project_id
    app.dependency_overrides.clear()


def report(client, project_id, text, items, parent=None):
    fake = FakeExtractor(ExtractionResult(language="hinglish", items=items))
    app.dependency_overrides[get_extractor] = lambda: fake
    app.dependency_overrides[get_embedder] = lambda: None
    body = {"text": text, "project_id": project_id, "reporter_name": "Ravi Kumar"}
    if parent:
        body["parent_report_id"] = parent
    res = client.post("/api/reports", json=body, headers=SUPERVISOR)
    assert res.status_code == 200, res.text
    return res.json(), fake


def schedule(client, project_id):
    rows = client.get(f"/api/projects/{project_id}/activities").json()["activities"]
    return {r["activity_id"]: (r["percent_complete"], r["status"], r["start"], r["finish"]) for r in rows}


def queue(client, project_id):
    return client.get(f"/api/review/queue?project_id={project_id}").json()


def item(location, activity, pct, finish=None):
    return ExtractedItem(
        location=location, activity=activity, percent_complete=pct, expected_completion=finish, source_phrase="..."
    )


def test_demo_users(ctx):
    client, _ = ctx
    roles = [u["role"] for u in client.get("/api/users").json()]
    assert roles == ["supervisor", "planner"]


def test_report_reaches_queue_and_approving_changes_nothing_yet(ctx):
    client, project_id = ctx
    before = schedule(client, project_id)
    body, _ = report(
        client,
        project_id,
        "Part 3 first floor slab 60 percent, kal tak khatam",
        [item("Part 3, First Floor", "slab casting", 60, "2026-12-05")],
    )
    entry = next(q for q in queue(client, project_id) if q["report"]["id"] == body["id"])
    assert entry["report"]["text"] == "Part 3 first floor slab 60 percent, kal tak khatam"
    assert entry["match"]["band"] == "high"
    top = entry["match"]["candidates"][0]["activity"]
    assert top["activity_id"] == "BA-P3-140"

    # A supervisor can't decide.
    url = f"/api/review/items/{entry['item_id']}/decision"
    assert client.post(url, json={"decision": "approve", "activity_id": top["id"]}, headers=SUPERVISOR).status_code == 403

    res = client.post(url, json={"decision": "approve", "activity_id": top["id"]}, headers=PLANNER)
    assert res.status_code == 200, res.text
    d = res.json()
    assert d["planner_name"] == "Anita Sharma"
    assert d["proposed"] == {
        "band": "high",
        "activity": {"id": top["id"], "activity_id": "BA-P3-140", "name": "Slab Works", "location": top["location"]},
        "percent_complete": 60.0,
        "expected_finish": "2026-12-05",
    }
    assert d["approved"]["percent_complete"] == 60.0 and d["approved"]["expected_finish"] == "2026-12-05"
    assert d["original"]["percent_complete"] == 0.0 and d["original"]["status"] == "NOT_STARTED"
    assert d["report"]["text"] == "Part 3 first floor slab 60 percent, kal tak khatam"

    assert schedule(client, project_id) == before  # approving changes nothing yet (Phase 6 applies it)
    assert all(q["item_id"] != entry["item_id"] for q in queue(client, project_id))
    # Decisions are final.
    assert client.post(url, json={"decision": "reject"}, headers=PLANNER).status_code == 409


def test_planner_can_edit_values_and_pick_another_activity(ctx):
    client, project_id = ctx
    body, _ = report(client, project_id, "Building A first floor slab 50", [item("Building A, First Floor", "slab", 50)])
    entry = next(q for q in queue(client, project_id) if q["report"]["id"] == body["id"])
    assert entry["match"]["band"] == "medium"
    other = client.get(f"/api/projects/{project_id}/activities?q=BA-P4-170").json()["activities"][0]
    res = client.post(
        f"/api/review/items/{entry['item_id']}/decision",
        json={"decision": "approve", "activity_id": other["id"], "percent_complete": 55, "expected_finish": "2026-12-20",
              "note": "Checked with site: it's Part 4"},
        headers=PLANNER,
    )
    d = res.json()
    assert d["approved"]["activity"]["activity_id"] == "BA-P4-170"
    assert d["approved"]["percent_complete"] == 55
    assert d["proposed"]["percent_complete"] == 50  # what was reported is kept next to what was approved


def test_rejecting_leaves_the_schedule_as_it_was(ctx):
    client, project_id = ctx
    before = schedule(client, project_id)
    body, _ = report(client, project_id, "Part 1 piling 60 percent", [item("Part 1", "piling", 60)])
    entry = next(q for q in queue(client, project_id) if q["report"]["id"] == body["id"])
    res = client.post(
        f"/api/review/items/{entry['item_id']}/decision",
        json={"decision": "reject", "note": "Duplicate of yesterday's report"},
        headers=PLANNER,
    )
    assert res.json()["decision"] == "reject" and res.json()["approved"] is None
    assert schedule(client, project_id) == before


def test_approve_needs_an_activity_and_a_percent(ctx):
    client, project_id = ctx
    body, _ = report(client, project_id, "Part 2 excavation started", [item("Part 2", "excavation", None)])
    entry = next(q for q in queue(client, project_id) if q["report"]["id"] == body["id"])
    url = f"/api/review/items/{entry['item_id']}/decision"
    assert client.post(url, json={"decision": "approve"}, headers=PLANNER).status_code == 400
    top = entry["match"]["candidates"][0]["activity"]["id"]
    assert client.post(url, json={"decision": "approve", "activity_id": top}, headers=PLANNER).status_code == 400
    assert client.post(url, json={"decision": "approve", "activity_id": top, "percent_complete": 10}, headers=PLANNER).status_code == 200


def test_low_band_goes_back_to_supervisor_and_the_answer_is_matched_again(ctx):
    client, project_id = ctx
    columns = ExtractedItem(location=None, activity="columns", percent_complete=40, source_phrase="columns ka kaam 40 percent")
    slab = ExtractedItem(location="Part 3, First Floor", activity="slab", percent_complete=60, source_phrase="Part 3 slab 60 percent")
    first, _ = report(client, project_id, "Part 3 slab 60 percent, columns ka kaam 40 percent", [slab, columns])
    entry = next(
        q for q in queue(client, project_id) if q["report"]["id"] == first["id"] and q["item"]["activity"] == "columns"
    )
    assert entry["match"]["band"] == "low"
    url = f"/api/review/items/{entry['item_id']}/decision"
    assert client.post(url, json={"decision": "clarify"}, headers=PLANNER).status_code == 400  # needs a question
    question = "Which part and floor are these columns on?"
    assert client.post(url, json={"decision": "clarify", "note": question}, headers=PLANNER).status_code == 200

    asked = client.get(f"/api/review/questions?project_id={project_id}&reporter_name=Ravi Kumar").json()
    assert [q["question"] for q in asked] == [question]
    assert asked[0]["report"]["text"] == "Part 3 slab 60 percent, columns ka kaam 40 percent"

    answer, fake = report(
        client, project_id, "Part 4 first floor", [item("Part 4, First Floor", "columns", 40)], parent=first["id"]
    )
    assert question in fake.seen[0]  # the AI reads the planner's question with the answer
    assert "columns ka kaam 40 percent" in fake.seen[0]
    assert "Part 3 slab 60 percent" not in fake.seen[0]  # only the unclear item goes back to the AI
    assert client.get(f"/api/review/questions?project_id={project_id}").json() == []
    q = queue(client, project_id)
    assert all(x["report"]["id"] != first["id"] for x in q)
    new = next(x for x in q if x["report"]["id"] == answer["id"])
    assert new["match"]["band"] == "high"
    assert new["match"]["candidates"][0]["activity"]["activity_id"] == "BA-P4-160"
    # The original report is untouched.
    texts = {r["id"]: r["text"] for r in client.get("/api/reports?limit=100").json()}
    assert texts[first["id"]] == "Part 3 slab 60 percent, columns ka kaam 40 percent"


def test_audit_trail_lists_every_decision_and_cannot_be_edited(ctx):
    client, project_id = ctx
    trail = client.get(f"/api/review/decisions?project_id={project_id}").json()
    assert {d["decision"] for d in trail} == {"approve", "reject", "clarify"}
    assert all(d["decided_at"] and d["planner_name"] == "Anita Sharma" for d in trail)
    with SessionLocal() as db:
        d = db.get(PlannerDecision, trail[0]["id"])
        d.approved_percent = 99
        with pytest.raises(ValueError, match="never changed"):
            db.commit()
        db.rollback()
