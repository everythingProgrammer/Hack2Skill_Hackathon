# Phase 6: apply approved updates, audit, MSPDI and XER export

**Done when:** the planner applies approved decisions to the schedule, each change is kept with its values before and
after, and the updated schedule downloads as MSPDI (.xml) and XER files that read back with the new values and
everything else unchanged.

**Result: passed.** Ran on Abhinav's MacBook Air (Python 3.12, Node 26, real Gemini `gemini-3.8-flash` via Vertex AI),
4 Dec 2026. The app ran the normal way (`uvicorn app.main:app --reload`, `npm run dev`), no setting overrides.

| Test | Result |
|---|---|
| Backend tests (`pytest -q`, [pytest.txt](pytest.txt)) | 35 passed |
| Phase 4 match eval (`python -m tests.eval.run_match_eval`, [match-eval.txt](match-eval.txt)) | No regression: 16/16 first, 4/4 vague in low, 22/22 cases |
| Frontend build (`npm run build`) | Built, no type errors |
| Apply as supervisor | **403** "Only the planner can approve, reject, send back or apply an update." |
| Apply as planner ([05-apply-as-planner.json](05-apply-as-planner.json)) | 200, 5 updates applied, 0 left waiting |
| Apply again ([06-apply-again.json](06-apply-again.json)) | 200, `{"applied":[],"pending":0}` |
| Exports: `GET /api/projects/1/export.xml` and `/export.xer` (the UI's download links; also fine through the Vite proxy on :5173) | 200, [sitesync-update.xml](sitesync-update.xml) (MSPDI, 431 KB), [sitesync-update.xer](sitesync-update.xer) (64 KB) |
| Re-import check ([reimport_check.py](reimport_check.py), output [reimport_check.txt](reimport_check.txt)) | **PASS** |
| Exported XER imported back through `POST /api/projects/import-xer` ([08-reimport-xer.json](08-reimport-xer.json)) | New project 2, 26 WBS / 66 activities / 84 relationships; updated activities show the new values |
| `data/uploads/` git-ignored | Yes (`git check-ignore -v data/uploads/` → `.gitignore:25`) |

## The real report

Ravi Kumar (supervisor, headers `X-SiteSync-Role: supervisor`, `X-SiteSync-User: Ravi Kumar`) sent to project 1
"Terminal Building 2" (from TERMINAL BUILDING-AIRPORT.xer) — report 17, [01-report.json](01-report.json):

> Part 3 first floor slab ka kaam 60 percent ho gaya, 20 December tak khatam. Part 1 piling poora khatam.

Gemini read it as Hinglish with two items, both matched in the high band:

| Item | Gemini read | Top candidate | Planner (Anita Sharma) |
|---|---|---|---|
| 24 | slab work, Part 3, First Floor, 60%, finish 20 Dec 2026 | BA-P3-140 Slab Works (Building A › Part 3 › First Floor), 99.6 | Approved as proposed (decision 7) |
| 25 | piling, Part 1, 100% | BA-P1-30 Piles Work (Building A › Part 1 › Foundations (-1.4)), 94.0 | Approved as proposed (decision 8) |

Both top candidates were right, so nothing was edited.

## What was applied

Apply takes every approved decision not yet applied, oldest first. Besides the two above, three approvals left over
from Phase 5 testing were applied, as expected: decisions 1 (report 12), 2 (report 13) and 5 (report 15).

| Update | Decision | Report | Activity | Before | After |
|---|---|---|---|---|---|
| 1 | 1 | #12 (Phase 5) | BA-P3-140 Slab Works | 0%, Not started, no actuals, finish 26 Feb 2013 17:00 | 60%, In progress, actual start 4 Dec 2026 08:00, finish 26 Feb 2013 17:00 |
| 2 | 2 | #13 (Phase 5) | BA-P3-140 Slab Works | 60%, In progress, actual start 4 Dec 2026 08:00 | same (no-op: duplicate of decision 1) |
| 3 | 5 | #15 (Phase 5) | BA-P2-140 Columns | 0%, Not started, finish 7 Feb 2013 17:00 | 50%, In progress, actual start 4 Dec 2026 08:00, finish 7 Feb 2013 17:00 |
| 4 | 7 | #17 (this run) | BA-P3-140 Slab Works | 60%, In progress, actual start 4 Dec 2026 08:00, finish 26 Feb 2013 17:00 | 60%, In progress, finish **20 Dec 2026 17:00** |
| 5 | 8 | #17 (this run) | BA-P1-30 Piles Work | 0%, Not started, finish 12 Jun 2012 17:00 | 100%, Completed, actual start 4 Dec 2026 08:00, actual finish 4 Dec 2026 17:00, finish 4 Dec 2026 17:00 |

Rejected and sent-back decisions (3, 4, 6) were not applied; the audit trail shows them as "no change".
All applied updates: [07-updates.json](07-updates.json).

## Re-import check

[reimport_check.py](reimport_check.py) reads the exported XER with `mpxj_reader.read_xer`, the exported MSPDI with
`mpxj_writer.read_mspdi`, and the original `TERMINAL BUILDING-AIRPORT.xer` with `read_xer`, then checks:

- each applied activity (BA-P1-30, BA-P2-140, BA-P3-140) has its final 'after' percent, status (XER only: MSPDI has no
  P6 status), actual start, actual finish and finish in both exports: **all 15 values in each file match**;
- the other 63 activities have the same status, percent, actual start/finish and finish as the original: **63 of 63**;
- counts: activities 66 / 66 / 66, relationships 84 / 84 / 84 (original / XER / MSPDI).

Result: **PASS**. Rerun from `backend/`: `.venv/bin/python ../docs/test-evidence/phase-6/reimport_check.py`
(uses the running backend, or the saved 07-updates.json if it is down).

Importing the exported XER back through the app gave project 2. Its three updated activities
([08-reimport-activities.json](08-reimport-activities.json)): BA-P1-30 Completed 100%, finish 4 Dec 2026;
BA-P2-140 In progress 50%; BA-P3-140 In progress 60%, finish 20 Dec 2026 — the same as project 1.
Project 2 stays in the database as an extra project.

## Screenshots

Made with headless Google Chrome driven over the DevTools protocol by [screenshots.mjs](screenshots.mjs)
(`node docs/test-evidence/phase-6/screenshots.mjs docs/test-evidence/phase-6`). The plain `--screenshot` command line
was not enough: the project picker lists the newest project first, which after the re-import is project 2 (nothing
applied there), so the script selects project 1 first.

- [phase6-planner.png](phase6-planner.png): `http://localhost:5173/?as=planner`, project 1. Shows the queue (12 older
  items still waiting), **Schedule updates** with "0 approved updates waiting to be applied" and the 5 applied rows
  (before / after / report), the **MSPDI (.xml) for MS Project or P6** and **Primavera XER (.xer)** download links, and
  the **Decisions (audit trail)** with its Schedule column: "Applied, now 100%/60%/50%, 4 Dec, 20:36" on the five
  approvals, "no change" on the rejected and sent-back ones.
- [phase6-schedule-in-progress.png](phase6-schedule-in-progress.png): schedule viewer filtered to In progress:
  BA-P2-140 Columns 50% and BA-P3-140 Slab Works 60%, finish 20 Dec 2026.
- [phase6-schedule-completed.png](phase6-schedule-completed.png): filtered to Completed: BA-P1-30 Piles Work 100%,
  finish 4 Dec 2026.

## Things to know from this run

- **Dates.** The sample schedule is from 2012–13 (data date 1 May 2012) and the reports are from Dec 2026, so actual
  starts land years after the planned dates. BA-P2-140 now has actual start 4 Dec 2026 but finish 7 Feb 2013, because
  its report gave no finish date and apply keeps the planned finish. A real project would not see this, but P6 would
  reschedule it on import.
- **Start in the app.** Apply sets `actual_start` but leaves the activity's `start` column, so the schedule viewer for
  project 1 still shows the planned start (e.g. 28 Jan 2013 for BA-P3-140). After re-import (project 2), Start shows the
  actual start, 4 Dec 2026, as the XER reader uses the actual start once work has begun.
- **Duplicate approval.** Decisions 1 and 2 are the same slab item from two runs of the Phase 5 report (reports 12 and
  13). The second applied as a recorded no-op (update 2).
- **Source file for project 1.** Project 1 was imported before Phase 6 kept upload files, so export uses the fallback:
  `TERMINAL BUILDING-AIRPORT.xer` in the repo root. The re-import created one file in `data/uploads/` (git-ignored).
- **Report dates.** Phase 5 reports were created 3 Dec 20:56 UTC, which is 4 Dec in India, so their report date (and so
  the actual start) is 4 Dec 2026.
- Running the match eval writes `docs/test-evidence/phase-4/match-eval.txt`; the copy from this run is kept here and the
  Phase 4 file was left as committed.
