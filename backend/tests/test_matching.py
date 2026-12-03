"""Phase 4: matching extracted items to schedule activities."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.matching.embeddings import get_embedder
from app.matching.scorer import ActivityDoc, match_item
from app.matching.text import keys
from app.reports.extractor import get_extractor
from app.reports.schema import ExtractedItem, ExtractionResult
from tests.eval.run_match_eval import run

ROOT = Path(__file__).resolve().parents[2]


def test_match_eval_done_when():
    """The right activity comes first for most reports; every vague report lands in low."""
    results = run()
    named = [(c, r) for c, r, _ in results if "expect" in c]
    first = [c["id"] for c, r in named if r.candidates[0].activity.activity_id == c["expect"]]
    assert len(first) >= 0.8 * len(named), [c["id"] for c, _ in named if c["id"] not in first]
    vague = [(c, r) for c, r, _ in results if c.get("expect_band") == "low"]
    assert all(r.band == "low" for _, r in vague), [(c["id"], r.band) for c, r in vague]
    failed = [(c["id"], p) for c, _, p in results if p]
    assert not failed


def test_key_facts_are_read_the_same_way_on_both_sides():
    assert keys("Building A › Part 1 › First Basement Floor").values == {"floor": "B1", "part": "1", "building": "a"}
    assert keys("Part 1, basement 1").values == {"floor": "B1", "part": "1"}
    assert keys("1st floor").values["floor"] == keys("First Floor").values["floor"] == "F1"
    assert keys("east bound pier 3").values == {"direction": "eb", "pier": "3"}
    assert keys("Ch 90 +300 to 92+000").chainage == (90300, 92000)


def test_wrong_floor_is_penalised():
    docs = [
        ActivityDoc(1, "A", "Columns", "Building A › Part 3 › Ground Floor"),
        ActivityDoc(2, "B", "Columns", "Building A › Part 3 › First Floor"),
    ]
    result = match_item("Part 3 first floor", "columns", docs)
    assert result.candidates[0].activity.activity_id == "B"
    assert result.band == "high"


def test_meaning_score_is_used_when_available_and_skipped_when_it_fails():
    docs = [ActivityDoc(1, "A", "Slab Works", "Part 3 › First Floor"), ActivityDoc(2, "B", "Columns", "Part 3")]
    used = match_item("Part 3 first floor", "slab casting", docs, lambda q, d: [90.0, 10.0])
    assert used.method == "fuzzy+meaning"
    assert used.candidates[0].meaning_score == 90.0
    skipped = match_item("Part 3 first floor", "slab casting", docs, lambda q, d: None)
    assert skipped.method == "fuzzy"


# ---------------------------------------------------------------- through the API


class FakeExtractor:
    model_name = "fake"

    def __init__(self, result):
        self.result = result

    def extract(self, text, report_date):
        return self.result


def item(location, activity, pct=50):
    return ExtractedItem(location=location, activity=activity, percent_complete=pct, source_phrase="...")


@pytest.fixture(scope="module")
def setup():
    with TestClient(app) as client:
        with open(ROOT / "TERMINAL BUILDING-AIRPORT.xer", "rb") as fh:
            project_id = client.post("/api/projects/import-xer", files={"file": ("t.xer", fh)}).json()[0]["id"]
        app.dependency_overrides[get_embedder] = lambda: None
        yield client, project_id
    app.dependency_overrides.clear()


def send(client, project_id, items):
    app.dependency_overrides[get_embedder] = lambda: None  # no Gemini calls in tests
    app.dependency_overrides[get_extractor] = lambda: FakeExtractor(ExtractionResult(language="hinglish", items=items))
    res = client.post("/api/reports", json={"text": "test report", "project_id": project_id})
    assert res.status_code == 200, res.text
    return res.json()


def test_report_items_get_top_3_candidates_with_a_band(setup):
    client, project_id = setup
    body = send(client, project_id, [item("Part 3, First Floor", "slab casting"), item(None, "columns")])
    clear, vague = [i["match"] for i in body["extraction"]["items"]]

    assert clear["band"] == "high"
    assert len(clear["candidates"]) == 3
    top = clear["candidates"][0]
    assert top["activity"]["activity_id"] == "BA-P3-140"
    assert top["activity"]["location"] == "Building A › Part 3 › First Floor"
    assert top["rank"] == 1 and 0 <= top["score"] <= 100
    assert vague["band"] == "low"


def test_rematch_keeps_earlier_results(setup):
    client, project_id = setup
    body = send(client, project_id, [item("Part 1", "piling")])
    first_id = body["extraction"]["items"][0]["match"]["id"]
    again = client.post(f"/api/reports/{body['id']}/match").json()
    second = again["extraction"]["items"][0]["match"]
    assert second["id"] != first_id
    assert second["candidates"][0]["activity"]["activity_id"] == "BA-P1-30"


def test_report_without_project_is_not_matched(setup):
    client, _ = setup
    app.dependency_overrides[get_embedder] = lambda: None
    app.dependency_overrides[get_extractor] = lambda: FakeExtractor(
        ExtractionResult(language="english", items=[item("Part 1", "piling")])
    )
    body = client.post("/api/reports", json={"text": "piling part 1"}).json()
    assert body["extraction"]["items"][0]["match"] is None
    assert client.post(f"/api/reports/{body['id']}/match").status_code == 400
