# Phase 3: text report and AI extraction

**Done when:** at least 8 of 10 test reports (English, Hindi, Hinglish, self-corrections, missing details) extract correctly with real Gemini.
**Result: passed, 8 of 10** (Abhinav's MacBook Air, 2026-12-03 20:01 UTC). Model `gemini-3.8-flash`,
via Vertex AI on the team's Google Cloud project.

The two misses were strict grading rather than wrong readings:

- Case 3 (Hinglish, "50 percent... nahi nahi, 60 percent"): the correction to 60% was applied, but the activity came
  back as "piling work", which the check (it looks for "pile") does not accept.
- Case 9 (Hinglish, "Friday tak... sorry, Saturday tak"): the date was corrected, but Gemini also asked where the work
  was, and the expected answer has no follow-up question for this case.

Files:

- [extraction-eval.txt](extraction-eval.txt): all 10 reports, what Gemini extracted, PASS/FAIL and why.
- [api-report-hinglish-correction.json](api-report-hinglish-correction.json): `POST /api/reports` with the Hinglish self-correction report against the imported TERMINAL BUILDING-AIRPORT schedule; the original text is saved as typed, the AI reading is stored separately.
- [health.json](health.json): `/api/health` from the same backend, showing Gemini through Vertex AI.
- [backend-pytest.txt](backend-pytest.txt): `pytest -v`, 19 of 19 pass (including `test_reports.py`, 5 tests with a fake extractor).

## Getting access

The AI Studio API key route failed three times before we switched to Vertex AI:

- `403 ACCESS_DENIED`
- `402 RESOURCE_EXHAUSTED`: prepayment credits depleted (AI Studio keys only use AI Studio prepaid balance, not Cloud credit)
- `403 API_KEY_SERVICE_BLOCKED`

Vertex AI bills the Google Cloud project's billing account, where the credit is. On Vertex, `gemini-2.5-flash`
returned 404 (not available to the new project), so the eval ran with `GEMINI_MODEL=gemini-3.8-flash`.
