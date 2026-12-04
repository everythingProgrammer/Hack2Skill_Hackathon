"""Rehearse the whole demo against the running app (real Gemini), the way docs/demo-script.md tells it.

Start from a fresh database (scripts.demo_reset), start the backend as usual, then from backend/:
    .venv/bin/python -m scripts.demo_rehearsal [--out FILE]

Two kinds of checks:
  FLOW  must pass (the app itself works: roles, queue, apply, export, re-import)
  AI    expected Gemini results; a miss is a WARN, because the planner review exists for
        exactly that. The demo still works, but rehearse that step by hand.
Exit code 0 when every FLOW check passed.
"""

import sys
import tempfile
import time
from pathlib import Path

import httpx

from app.config import PROJECT_ROOT

API = "http://127.0.0.1:8000"
SUPERVISOR = {"X-SiteSync-Role": "supervisor", "X-SiteSync-User": "Ravi Kumar"}
PLANNER = {"X-SiteSync-Role": "planner", "X-SiteSync-User": "Anita Sharma"}
CLIP = PROJECT_ROOT / "docs" / "test-evidence" / "phase-7" / "clips" / "case4-site-noise.m4a"

# The story (same words as docs/demo-script.md).
TYPED = "Part 1 mein piles ka kaam 50 percent... nahi nahi, 60 percent ho gaya hai. Part 3 first floor slab bhi start ho gaya, 20 percent."
VAGUE = "Columns ka kaam 40 percent ho gaya hai."
ANSWER = "Part 4 first floor."
QUESTION = "Which part and floor are these columns on?"

lines: list[str] = []
flow_failures = 0
ai_warnings = 0


def log(text: str = "") -> None:
    print(text, flush=True)
    lines.append(text)


def flow(ok: bool, what: str) -> bool:
    global flow_failures
    flow_failures += not ok
    log(f"  [{'PASS' if ok else 'FAIL'}] FLOW {what}")
    return ok


def ai(ok: bool, what: str) -> bool:
    global ai_warnings
    ai_warnings += not ok
    log(f"  [{'ok  ' if ok else 'WARN'}] AI   {what}")
    return ok


def items_of(report: dict) -> list[dict]:
    ex = report.get("extraction") or {}
    return ex.get("items") or []


def top(item: dict) -> tuple[str | None, str | None]:
    m = item.get("match") or {}
    cands = m.get("candidates") or []
    return (cands[0]["activity"]["activity_id"] if cands else None), m.get("band")


def queue(c: httpx.Client, pid: int) -> list[dict]:
    return c.get(f"/api/review/queue?project_id={pid}").json()


def decide(c: httpx.Client, entry: dict, body: dict) -> dict:
    r = c.post(f"/api/review/items/{entry['item_id']}/decision", json=body, headers=PLANNER)
    flow(r.status_code == 200, f"decision {body['decision']} on item {entry['item_id']} ({r.status_code})")
    return r.json()


def main() -> int:
    started = time.time()
    c = httpx.Client(base_url=API, timeout=200)
    try:
        health = c.get("/api/health").json()
    except httpx.HTTPError:
        sys.exit("Backend isn't running on http://127.0.0.1:8000. Start it first.")
    log(f"SiteSync demo rehearsal, {time.strftime('%Y-%m-%d %H:%M:%S')}")
    log(f"Health: {health}")

    log("\n1. Schedule imported from P6")
    projects = c.get("/api/projects").json()
    terminal = [p for p in projects if p["code"].startswith("TERMINAL")]
    if not flow(bool(terminal), "Terminal Building schedule is loaded"):
        return finish(started)
    pid = terminal[0]["id"]
    flow(projects[0]["id"] == pid, "it is the project the app opens on (newest)")
    flow(terminal[0]["counts"]["activities"] == 66, f"66 activities ({terminal[0]['counts']['activities']})")
    before = {a["activity_id"]: a for a in c.get(f"/api/projects/{pid}/activities").json()["activities"]}

    log("\n2. Supervisor types a Hinglish report with a self-correction")
    r = c.post("/api/reports", json={"text": TYPED, "project_id": pid, "reporter_name": "Ravi Kumar"}, headers=SUPERVISOR)
    flow(r.status_code == 200, f"report saved ({r.status_code})")
    typed = r.json()
    got = {top(i)[0]: (i, top(i)[1]) for i in items_of(typed)}
    log(f"  read as: {[(i['activity'], i['location'], i['percent_complete']) for i in items_of(typed)]}")
    ai("BA-P1-30" in got and got["BA-P1-30"][0]["percent_complete"] == 60, "piles -> BA-P1-30 at 60% (correction used)")
    ai("BA-P3-140" in got and got["BA-P3-140"][0]["percent_complete"] == 20, "slab -> BA-P3-140 at 20%")
    ai(bool((typed.get("extraction") or {}).get("corrections")), "the 50 -> 60 correction is recorded")

    log("\n3. Supervisor sends a voice report recorded with site noise")
    with open(CLIP, "rb") as fh:
        v = c.post("/api/voice/transcribe", files={"audio": (CLIP.name, fh, "audio/mp4")},
                   data={"reporter_name": "Ravi Kumar", "project_id": str(pid)})
    flow(v.status_code == 200, f"clip transcribed ({v.status_code})")
    clip = v.json()
    log(f"  heard [{clip.get('audio_quality')}]: {clip.get('transcript')}")
    voice = {}
    if flow(not clip.get("rerecord") and bool(clip.get("transcript")), "transcript usable (no re-record asked)"):
        r = c.post("/api/reports", headers=SUPERVISOR, json={
            "text": clip["transcript"], "project_id": pid, "reporter_name": "Ravi Kumar", "voice_clip_id": clip["clip_id"]})
        flow(r.status_code == 200 and r.json()["source"] == "voice", "sent as a voice report")
        voice = r.json()
        vt = {top(i)[0]: i for i in items_of(voice)}
        ai(vt.get("BA-P2-140", {}).get("percent_complete") == 70, "columns -> BA-P2-140 at 70%")
        ai(vt.get("BA-P2-150", {}).get("percent_complete") == 10, "hollow core slab -> BA-P2-150 at 10%")

    log("\n4. A vague report goes back to the supervisor")
    r = c.post("/api/reports", json={"text": VAGUE, "project_id": pid, "reporter_name": "Ravi Kumar"}, headers=SUPERVISOR)
    vague = r.json()
    q = [e for e in queue(c, pid) if e["report"]["id"] == vague["id"]]
    ai(bool(q) and q[0]["match"]["band"] == "low", f"lands in the low band ({q[0]['match']['band'] if q else 'not in queue'})")
    flow(c.post(f"/api/review/apply?project_id={pid}", headers=SUPERVISOR).status_code == 403, "a supervisor can't apply")
    if q:
        decide(c, q[0], {"decision": "clarify", "note": QUESTION})
        asked = c.get(f"/api/review/questions?project_id={pid}&reporter_name=Ravi Kumar").json()
        flow(any(x["question"] == QUESTION for x in asked), "the supervisor sees the planner's question")
        r = c.post("/api/reports", headers=SUPERVISOR, json={
            "text": ANSWER, "project_id": pid, "reporter_name": "Ravi Kumar", "parent_report_id": vague["id"]})
        answer = r.json()
        at = [top(i) for i in items_of(answer)]
        ai(("BA-P4-160", "high") in at, f"the answer matches BA-P4-160 high ({at})")

    log("\n5. Planner reviews everything")
    entries = queue(c, pid)
    log(f"  queue: {[(e['report']['id'], e['item']['activity'], e['match']['band']) for e in entries]}")
    approved = {}
    for e in entries:
        cands = e["match"]["candidates"]
        if not cands:
            decide(c, e, {"decision": "reject", "note": "No matching activity"})
            continue
        act = cands[0]["activity"]
        if act["activity_id"] == "BA-P2-150":  # demo: planner rejects one
            decide(c, e, {"decision": "reject", "note": "Site log says hollow core slab hasn't started"})
            continue
        pct = e["item"]["percent_complete"]
        body = {"decision": "approve", "activity_id": act["id"], "percent_complete": pct if pct is not None else 0}
        if act["activity_id"] == "BA-P3-140":  # demo: planner edits a value
            body.update(percent_complete=25, note="Checked with site engineer: 25%")
        decide(c, e, body)
        approved[act["activity_id"]] = body["percent_complete"]
    flow(queue(c, pid) == [], "queue is empty")

    log("\n6. Apply to the schedule, then export")
    res = c.post(f"/api/review/apply?project_id={pid}", headers=PLANNER)
    flow(res.status_code == 200, "applied")
    applied = res.json()["applied"]
    for u in applied:
        log(f"  {u['activity']['activity_id']}: {u['before']['percent_complete']}% {u['before']['status']} -> "
            f"{u['after']['percent_complete']}% {u['after']['status']}")
    now = {a["activity_id"]: a for a in c.get(f"/api/projects/{pid}/activities").json()["activities"]}
    for code, pct in approved.items():
        flow(now[code]["percent_complete"] == round(pct, 1), f"{code} shows {pct}% in the schedule")
    untouched = [k for k in before if k not in approved]
    flow(all(now[k]["percent_complete"] == before[k]["percent_complete"] for k in untouched),
         f"the other {len(untouched)} activities are unchanged")

    trail = c.get(f"/api/review/decisions?project_id={pid}").json()
    flow(all(d["report"]["text"] for d in trail) and all(d["applied"] for d in trail if d["decision"] == "approve"),
         f"audit trail: {len(trail)} decisions, every approval applied, original texts kept")

    from app.schedule.mpxj_reader import read_xer
    from app.schedule.mpxj_writer import read_mspdi

    with tempfile.TemporaryDirectory() as tmp:
        for fmt in ("xer", "xml"):
            r = c.get(f"/api/projects/{pid}/export.{fmt}")
            flow(r.status_code == 200, f"export .{fmt} downloads ({len(r.content)} bytes)")
            (Path(tmp) / f"e.{fmt}").write_bytes(r.content)
        xer = {a.activity_id: a for a in read_xer(Path(tmp) / "e.xer")[0].activities}
        xml = {v["activity_id"]: v for v in read_mspdi(Path(tmp) / "e.xml").values()}
        for code, pct in approved.items():
            flow(round(xer[code].percent_complete) == round(pct) and round(xml[code]["percent_complete"]) == round(pct),
                 f"{code} = {pct}% in both exported files")
    return finish(started)


def finish(started: float) -> int:
    log(f"\nDone in {time.time() - started:.0f}s. FLOW failures: {flow_failures}. AI warnings: {ai_warnings}.")
    log("RESULT: " + ("PASS" if flow_failures == 0 else "FAIL"))
    if "--out" in sys.argv:
        Path(sys.argv[sys.argv.index("--out") + 1]).write_text("\n".join(lines) + "\n", encoding="utf-8")
    return 0 if flow_failures == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
