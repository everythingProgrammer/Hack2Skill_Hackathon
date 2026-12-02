"""Phase 2: searching and filtering the imported schedule."""

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import app

ROOT = Path(__file__).resolve().parents[2]
EXPECTED = json.loads(
    (Path(__file__).parent / "fixtures" / "terminal_building_expected.json").read_text(encoding="utf-8")
)


@pytest.fixture(scope="module")
def client_and_project():
    with TestClient(app) as client:
        with open(ROOT / "TERMINAL BUILDING-AIRPORT.xer", "rb") as fh:
            res = client.post("/api/projects/import-xer", files={"file": ("t.xer", fh)})
        yield client, res.json()[0]["id"]


def test_lists_every_activity_with_its_location(client_and_project):
    client, pid = client_and_project
    body = client.get(f"/api/projects/{pid}/activities").json()
    assert body["total"] == EXPECTED["counts"]["activities"]
    piles = next(a for a in body["activities"] if a["activity_id"] == "BA-P1-30")
    assert piles["name"] == "Piles Work"
    assert piles["location"].startswith("Building A › ")
    assert piles["start"].startswith("2012-05-24")


def test_search_by_name(client_and_project):
    client, pid = client_and_project
    body = client.get(f"/api/projects/{pid}/activities", params={"q": "piles"}).json()
    assert sorted(a["activity_id"] for a in body["activities"]) == ["BA-P1-30", "BA-P2-20"]


def test_search_by_activity_id(client_and_project):
    client, pid = client_and_project
    body = client.get(f"/api/projects/{pid}/activities", params={"q": "ba-p1-30"}).json()
    assert [a["activity_id"] for a in body["activities"]] == ["BA-P1-30"]


def test_search_combines_location_and_name(client_and_project):
    client, pid = client_and_project
    every = client.get(f"/api/projects/{pid}/activities", params={"q": "piles"}).json()["activities"]
    loc_word = every[0]["location"].split(" › ")[-1].split()[0].lower()  # a word from the first one's location
    body = client.get(f"/api/projects/{pid}/activities", params={"q": f"piles {loc_word}"}).json()
    assert body["total"] >= 1
    assert all("piles" in a["name"].lower() and loc_word in a["location"].lower() for a in body["activities"])


def test_filter_by_wbs_includes_everything_below_it(client_and_project):
    client, pid = client_and_project
    wbs = client.get(f"/api/projects/{pid}/wbs").json()
    assert len(wbs) == EXPECTED["counts"]["wbs"]
    building_a = next(w for w in wbs if w["name"] == "Building A")
    expected_ids = sorted(
        a["activity_id"] for a in EXPECTED["activities"] if a["wbs_code"].startswith("TERMINAL-2.2")
    )
    body = client.get(f"/api/projects/{pid}/activities", params={"wbs_id": building_a["id"]}).json()
    assert sorted(a["activity_id"] for a in body["activities"]) == expected_ids
    assert building_a["activity_count"] == len(expected_ids)


def test_unknown_project_is_404(client_and_project):
    client, _ = client_and_project
    assert client.get("/api/projects/99999/activities").status_code == 404
