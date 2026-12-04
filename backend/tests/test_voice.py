"""Phase 7: voice reports (record, transcribe, check, send).

The real "done when" test (spoken Hinglish with site noise gives the same result
as typing) needs real audio and Gemini: tests/eval/run_voice_eval.py.
These tests check the flow with a fake transcriber.
"""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.matching.embeddings import get_embedder
from app.reports.extractor import get_extractor
from app.reports.schema import ExtractedItem, ExtractionResult
from app.voice.transcriber import Transcription, TranscriptionError, get_transcriber

ROOT = Path(__file__).resolve().parents[2]
SUPERVISOR = {"X-SiteSync-Role": "supervisor", "X-SiteSync-User": "Ravi Kumar"}
AUDIO = b"RIFF" + b"\x00" * 4000  # content doesn't matter to the fake


class FakeTranscriber:
    model_name = "fake-audio"

    def __init__(self, result):
        self.result = result
        self.calls = []

    def transcribe(self, audio, mime_type):
        self.calls.append((len(audio), mime_type))
        if isinstance(self.result, Exception):
            raise self.result
        return self.result


class FakeExtractor:
    model_name = "fake"

    def extract(self, text, report_date):
        return ExtractionResult(
            language="hinglish",
            items=[ExtractedItem(location="Part 3, First Floor", activity="slab", percent_complete=60, source_phrase=text)],
        )


@pytest.fixture(scope="module")
def ctx():
    with TestClient(app) as client:
        with open(ROOT / "TERMINAL BUILDING-AIRPORT.xer", "rb") as fh:
            project_id = client.post("/api/projects/import-xer", files={"file": ("t.xer", fh)}).json()[0]["id"]
        app.dependency_overrides[get_extractor] = lambda: FakeExtractor()
        app.dependency_overrides[get_embedder] = lambda: None
        yield client, project_id
    app.dependency_overrides.clear()


def upload(client, project_id, result, data=AUDIO, mime="audio/webm"):
    fake = FakeTranscriber(result)
    app.dependency_overrides[get_transcriber] = lambda: fake
    res = client.post(
        "/api/voice/transcribe",
        files={"audio": ("clip", data, mime)},
        data={"reporter_name": "Ravi Kumar", "project_id": str(project_id)},
    )
    return res, fake


HEARD = "Part 3 first floor slab ka kaam 50 percent... nahi, 60 percent ho gaya"


def test_voice_report_flow(ctx):
    client, project_id = ctx
    res, fake = upload(client, project_id, Transcription(transcript=HEARD, language="hinglish", audio_quality="noisy",
                                                          issue="drilling in the background"))
    assert res.status_code == 200, res.text
    clip = res.json()
    assert fake.calls == [(len(AUDIO), "audio/webm")]
    assert clip["transcript"] == HEARD and clip["audio_quality"] == "noisy" and clip["rerecord"] is False

    # Nothing is reported until the supervisor sends the (checked) text.
    assert all(r["source"] != "voice" for r in client.get("/api/reports?limit=100").json())

    body = {"text": HEARD, "project_id": project_id, "reporter_name": "Ravi Kumar", "voice_clip_id": clip["clip_id"]}
    rep = client.post("/api/reports", json=body, headers=SUPERVISOR)
    assert rep.status_code == 200, rep.text
    r = rep.json()
    assert r["source"] == "voice"
    assert r["voice"] == {"clip_id": clip["clip_id"], "transcript": HEARD, "audio_quality": "noisy", "edited": False}
    assert r["extraction"]["items"][0]["match"]["band"] == "high"

    # The planner sees it is a voice report and can play the original recording.
    entry = next(q for q in client.get(f"/api/review/queue?project_id={project_id}").json() if q["report"]["id"] == r["id"])
    assert entry["report"]["source"] == "voice" and entry["report"]["voice"]["clip_id"] == clip["clip_id"]
    audio = client.get(f"/api/voice/clips/{clip['clip_id']}/audio")
    assert audio.status_code == 200 and audio.content == AUDIO

    # One recording, one report.
    assert client.post("/api/reports", json=body, headers=SUPERVISOR).status_code == 409


def test_supervisor_edit_is_kept_next_to_what_the_ai_heard(ctx):
    client, project_id = ctx
    heard = "Part 3 first floor slab 16 percent"
    clip = upload(client, project_id, Transcription(transcript=heard, language="hinglish", audio_quality="clear"))[0].json()
    fixed = "Part 3 first floor slab 60 percent"
    r = client.post(
        "/api/reports",
        json={"text": fixed, "project_id": project_id, "reporter_name": "Ravi Kumar", "voice_clip_id": clip["clip_id"]},
        headers=SUPERVISOR,
    ).json()
    assert r["text"] == fixed
    assert r["voice"]["transcript"] == heard and r["voice"]["edited"] is True
    assert client.get(f"/api/voice/clips/{clip['clip_id']}").json()["transcript"] == heard  # never changed


def test_unusable_audio_asks_for_a_new_recording(ctx):
    client, project_id = ctx
    clip = upload(client, project_id, Transcription(transcript="[unclear]", language="none", audio_quality="unusable",
                                                     issue="too much machine noise"))[0].json()
    assert clip["rerecord"] is True and clip["issue"] == "too much machine noise"

    failed = upload(client, project_id, TranscriptionError("Gemini call failed: timeout"))[0].json()
    assert failed["status"] == "failed" and failed["rerecord"] is True and "timeout" in failed["error"]


def test_bad_uploads_are_refused(ctx):
    client, project_id = ctx
    ok = Transcription(transcript="x", language="english", audio_quality="clear")
    assert upload(client, project_id, ok, mime="text/plain")[0].status_code == 415
    assert upload(client, project_id, ok, data=b"tiny")[0].status_code == 400
    res, fake = upload(client, project_id, ok, mime="audio/webm;codecs=opus")
    assert res.status_code == 200 and fake.calls[0][1] == "audio/webm"
    assert client.post("/api/reports", json={"text": "hello there", "voice_clip_id": 99999}).status_code == 404
