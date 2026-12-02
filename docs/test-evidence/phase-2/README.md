# Phase 2: schedule viewer

**Done when:** we can find any activity from the sample files by name or location in under five seconds.
**Result: passed** (cloud workspace, 2026-12-02 21:21 UTC). 30 random lookups by activity ID and by name
across all three files, all found, slowest 831 ms.

- [phase2-browser.txt](phase2-browser.txt): every lookup with its time, plus one location filter per file.
- [backend-pytest.txt](backend-pytest.txt): `test_schedule_viewer.py`, 6 tests for search, location filter and WBS counts (14 of 14 pass in total).
- [phase2-search.png](phase2-search.png): "concrete" in the Expressway file.
- [phase2-arabic-in-progress.png](phase2-arabic-in-progress.png): Detailed Program, in-progress activities.
