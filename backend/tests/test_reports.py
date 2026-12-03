"""Phase 3: saving reports and storing what the extractor found.

These tests use a fake extractor, so they need no Gemini key. The real
Gemini check is tests/eval/run_extraction_eval.py.
"""

from datetime import date

import pytest
from fastapi.testclient import TestClient

from app.db import SessionLocal
from app.main import app
from app.models import Report
from app.reports.extractor import ExtractionError, get_extractor
from app.reports.schema import ExtractedItem, ExtractionResult


class FakeExtractor:
    model_name = "fake"

    def __init__(self, result=None, fail=False):
        self.result = result
        self.fail = fail
        self.calls = []

    def extract(self, text, report_date):
        self.calls.append((text, report_date))
        if self.fail:
            raise ExtractionError("Gemini is down")
        return self.result


HINGLISH = "Building A ke first floor pe slab ka kaam 50 percent... nahi nahi, 60 percent ho gaya, kal tak khatam"
RESULT = ExtractionResult(
    language="hinglish",
    items=[
        ExtractedItem(
            location="Building A, First Floor",
            activity="slab casting",
            percent_complete=60,
            expected_completion="2026-12-04",
            source_phrase=HINGLISH,
        )
    ],
    corrections=["50% corrected to 60%"],
)


@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


def use(extractor):
    app.dependency_overrides[get_extractor] = lambda: extractor
    return extractor


def test_report_is_saved_and_extraction_stored(client):
    fake = use(FakeExtractor(RESULT))
    res = client.post(
        "/api/reports", json={"text": HINGLISH, "reporter_name": "Ravi", "report_date": "2026-12-03"}
    )
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["text"] == HINGLISH
    assert body["reporter_name"] == "Ravi"
    assert fake.calls == [(HINGLISH, date(2026, 12, 3))]
    ex = body["extraction"]
    assert ex["status"] == "ok"
    assert ex["language"] == "hinglish"
    assert ex["corrections"] == ["50% corrected to 60%"]
    assert ex["items"][0]["percent_complete"] == 60
    assert ex["items"][0]["expected_completion"] == "2026-12-04"


def test_report_is_kept_when_extraction_fails_and_can_be_retried(client):
    use(FakeExtractor(fail=True))
    body = client.post("/api/reports", json={"text": "Piles work 40% done"}).json()
    assert body["extraction"]["status"] == "failed"
    assert "Gemini is down" in body["extraction"]["error"]

    use(FakeExtractor(RESULT))
    retried = client.post(f"/api/reports/{body['id']}/extract").json()
    assert retried["extraction"]["status"] == "ok"
    assert retried["text"] == "Piles work 40% done"  # original untouched


def test_follow_up_answer_is_a_new_report_linked_to_the_first(client):
    question = ExtractionResult(
        language="hinglish",
        items=[ExtractedItem(activity="excavation", source_phrase="excavation chal raha hai")],
        missing=["location", "percent_complete"],
        follow_up_question="Kaunse part mein, aur kitna percent hua?",
    )
    use(FakeExtractor(question))
    first = client.post("/api/reports", json={"text": "excavation chal raha hai"}).json()
    assert first["extraction"]["follow_up_question"] == "Kaunse part mein, aur kitna percent hua?"

    fake = use(FakeExtractor(RESULT))
    answer = client.post(
        "/api/reports", json={"text": "Part 2 mein, 30 percent", "parent_report_id": first["id"]}
    ).json()
    assert answer["parent_report_id"] == first["id"]
    assert answer["id"] != first["id"]
    assert answer["text"] == "Part 2 mein, 30 percent"  # saved exactly as typed
    # The AI reads the answer together with the earlier report and the question.
    seen = fake.calls[0][0]
    assert "excavation chal raha hai" in seen
    assert "Kaunse part mein" in seen
    assert "Part 2 mein, 30 percent" in seen


def test_original_report_text_can_never_be_changed(client):
    use(FakeExtractor(RESULT))
    report_id = client.post("/api/reports", json={"text": "Blockwork 30%"}).json()["id"]
    with SessionLocal() as db:
        report = db.get(Report, report_id)
        report.text = "Blockwork 90%"
        with pytest.raises(ValueError, match="never changed"):
            db.commit()
        db.rollback()
        assert db.get(Report, report_id).text == "Blockwork 30%"


def test_rejects_empty_report(client):
    use(FakeExtractor(RESULT))
    assert client.post("/api/reports", json={"text": ""}).status_code == 422
