# Test evidence

One folder per phase. Each holds that phase's "done when" test from the
[build plan](../plan.html), the result, and the logs and screenshots that prove it.

| Phase | Done when | Result |
|---|---|---|
| [Phase 0](phase-0/) | The page shows "backend OK" from the health check | Passed |
| [Phase 1](phase-1/) | Parsed XER data matches the expected-results file | Passed (cloud and Mac) |
| [Phase 2](phase-2/) | Any activity can be found by name or location in under 5 seconds | Passed, slowest 0.83 s |
| [Phase 3](phase-3/) | At least 8 of 10 test reports extract correctly with real Gemini | Passed, 8 of 10 (Mac, Vertex AI) |
| [Phase 4](phase-4/) | The correct activity is ranked first for most test reports, and vague reports land in the low band | Passed, 16 of 16 first, 4 of 4 vague in low (Mac, with and without embeddings) |
| [Phase 5](phase-5/) | A supervisor's report appears in the planner's queue; approving changes nothing yet, rejecting leaves the schedule as it was | Passed (Mac, real Gemini; cloud click-through) |
| [Phase 6](phase-6/) | Approved updates apply to the schedule with before/after kept; MSPDI and XER exports read back with the new values and everything else unchanged | Passed (Mac, real Gemini); re-import check 3 updated + 63 unchanged activities |
| [Phase 7](phase-7/) | A Hinglish voice report with site noise gives the same result as typing it, at least 7 of 8 cases | Passed (Mac, real Gemini, TTS voice + synthetic noise): 7/8 at site noise, 8/8 clean; the one miss was flagged noisy |
| [Phase 8](phase-8/) | The full demo runs twice in a row from a clean reset without touching code | Passed (Mac, real Gemini): 2 of 2 rehearsals, 0 FLOW failures, 0 AI warnings |

Where the tests ran:

- Cloud workspace: Linux, Python 3.13, Java 21, Chromium through Playwright.
- Abhinav's MacBook Air: Python 3.12, Java 25, Node 26.
