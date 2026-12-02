# Test evidence

Proof that each phase passed its "done when" test from the [build plan](../plan.html).
Newest run first within each phase. Logs are plain text so they can be diffed between runs.

## Where the tests ran

| Run | Where | What |
|---|---|---|
| 2026-12-02, 20:24 to 21:21 UTC | Cloud workspace (Linux, Python 3.13, Java 21, Chromium) | Backend tests, browser checks, screenshots |
| 2026-12-02, about 20:45 UTC | Abhinav's MacBook Air (Python 3.12, Java 25, Node 26) | Phase 1 backend tests, sample import, frontend build |

## Phase 0: project setup

**Done when:** the React page shows "backend OK" from the health check.
**Result: passed.** See [phase0-browser.txt](phase0-browser.txt) and the screenshot [phase0-health.png](phase0-health.png).

## Phase 1: XER upload and parsing

**Done when:** parsed data for a sample XER matches an expected-results file: activity IDs, names, WBS, dates, relationships and progress fields.
**Result: passed.**

- [backend-pytest.txt](backend-pytest.txt): `test_import_matches_expected_results` passes for
  TERMINAL BUILDING-AIRPORT.xer (66 activities, 26 WBS, 84 relationships) and Detailed Program.xer
  (621 activities, 217 WBS, 838 relationships, Arabic names, real progress), with every field of every
  activity matching. Expressway Project.xer is checked on counts (823 activities).
  Expected results are in `backend/tests/fixtures/`, built from the raw XER tables without MPXJ.
- [phase1-browser.txt](phase1-browser.txt) and [phase1-import.png](phase1-import.png): all three files imported through the page.
- On the Mac: `8 passed`; `/api/health` returned `{"status":"ok","app":"SiteSync AI","database":"ok","java":"ok"}`;
  importing TERMINAL BUILDING-AIRPORT.xer gave 66 activities, 26 WBS, 84 relationships; `npm run build` succeeded
  and `/api/health` through the frontend dev server (port 5173) returned java ok.

## Phase 2: schedule viewer

**Done when:** we can find any activity from the sample files by name or location in under five seconds.
**Result: passed.** 30 random lookups (by activity ID and by name) across all three files, slowest 831 ms.

- [phase2-browser.txt](phase2-browser.txt): every lookup with its time, plus one location filter per file.
- [backend-pytest.txt](backend-pytest.txt): `test_schedule_viewer.py`, 6 tests for search, location filter and WBS counts.
- Screenshots: [phase2-search.png](phase2-search.png) ("concrete" in the Expressway file),
  [phase2-arabic-in-progress.png](phase2-arabic-in-progress.png) (Detailed Program, in-progress activities).

## Re-running

```bash
cd backend && source .venv/bin/activate && pytest -v
```
