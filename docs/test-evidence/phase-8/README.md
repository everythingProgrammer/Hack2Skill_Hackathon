# Phase 8: demo polish

**Done when:** the full demo runs twice in a row from a clean reset without touching code.
**Result: Passed** on Abhinav's MacBook Air with real Gemini (Vertex AI, `gemini-3.8-flash`), 5 Dec 2026.

## Before the rounds

- `pytest -q`: 39 passed. `npm run build`: OK.

## Each round

1. Backend stopped, then `python -m scripts.demo_reset` (old database moved to `data/backups/`,
   Terminal Building schedule imported as project 1, 66 activities, 84 relationships).
2. Backend started the usual way (`uvicorn app.main:app --reload`), frontend `npm run dev` on :5173.
3. `python -m scripts.demo_rehearsal --out ...` plays the story from [demo-script.md](../../demo-script.md)
   through the API: typed Hinglish report with a self-correction, voice clip with site noise
   (`phase-7/clips/case4-site-noise.m4a`), vague report sent back with a question and answered,
   planner approves / edits one value / rejects one, apply, export both formats and read them back.
4. Screenshots with headless Chrome at 1280x2600 (`?as=planner`, `?as=supervisor`).

| Round | FLOW checks | AI warnings | Rehearsal time | Log |
|---|---|---|---|---|
| 1 | all passed (0 failures) | 0 | 49 s | [rehearsal-1.txt](rehearsal-1.txt) |
| 2 | all passed (0 failures) | 0 | 65 s | [rehearsal-2.txt](rehearsal-2.txt) |

Reset plus backend start took about 2 s each round. No code was changed between or during the rounds.

Both rounds applied the same four updates: BA-P1-30 60%, BA-P3-140 25% (planner edit from 20%),
BA-P2-140 70%, BA-P4-160 40% (after the clarification). BA-P2-150 was rejected on purpose. The other
62 activities stayed unchanged, in the app and in both exported files. The only difference between
rounds was Gemini writing "70%" vs "70 percent" in the voice transcript; the result was the same.

## Screenshots

- [round1-planner.png](round1-planner.png), [round2-planner.png](round2-planner.png): empty queue, four applied
  updates with before/after, audit trail with approved, edited, rejected and sent-back decisions.
- [round1-supervisor.png](round1-supervisor.png), [round2-supervisor.png](round2-supervisor.png): the four reports
  with bands, the voice report tagged "noisy audio" with its player, the 50 -> 60 correction.

Noticed: report cards show the date as 4 Dec 2026 while the applied updates show 5 Dec, 00:30. The rounds
ran just after midnight IST, so the report date looks like it's shown in UTC. Cosmetic; not changed.

## Exports (round 2)

[export-round2.xml](export-round2.xml) (MSPDI, 431 KB) and [export-round2.xer](export-round2.xer) (64 KB),
downloaded from `/api/projects/1/export.xml` and `.xer`.

## Final reset

After round 2, the backend was stopped and `demo_reset` was run once more, so the database is clean for the
demo (project 1 = Terminal Building, nothing reported). The three databases from this run are in
`data/backups/` (git-ignored). The backend is left stopped; start it the usual way before the demo.

## Architecture image

[docs/architecture.png](../../architecture.png): `docs/architecture.svg` rendered with headless Chrome at 1200x640.
