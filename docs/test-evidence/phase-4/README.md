# Phase 4: match reports to schedule activities

**Done when:** the correct activity is ranked first for most test reports, and vague reports land in the low band.

**Result: passed.** Ran on Abhinav's MacBook Air (Python 3.12, Vertex AI), 3 Dec 2026.

| Test | Result |
|---|---|
| Backend tests (`pytest`) | 26 passed |
| Match eval, RapidFuzz only | Correct activity first 16/16, vague reports low 4/4, 22/22 cases passed |
| Match eval, RapidFuzz + Gemini embeddings (`text-embedding-005`) | Correct activity first 16/16, vague reports low 4/4, 22/22 cases passed |
| Real app, 4 typed reports | All 4 landed in the expected band (below) |

Real app run (project "Terminal Building 2", method `fuzzy+meaning`):

| Report | Read as | Band | Top candidate |
|---|---|---|---|
| "Part 3 ke first floor pe slab ka kaam 60 percent ho gaya, kal tak khatam ho jayega" | Part 3, First Floor / slab / 60% | high | BA-P3-140, 99.6 |
| "Building A first floor slab 50 percent" | Building A, First Floor / slab / 50% | medium (BA-P3-140 99.0 vs BA-P4-170 98.8: tie) | BA-P3-140, 99.0 |
| "columns ka kaam 40 percent ho gaya" | no location / columns / 40% | low (no location, three-way tie) | BA-P3-130, 66.0 |
| "Part 1 mein piles ka kaam 50 percent... nahi nahi, 60 percent ho gaya hai" | Part 1 / piling / 60% (correction heard) | high | BA-P1-30, 96.9 |

Note: `gemini-embedding-001` returned 404 (not available to this Vertex project), so the default
embedding model is now `text-embedding-005`. If embeddings ever fail, matching carries on with RapidFuzz only.

## How it works

For each item Gemini read from a report, every activity in the project gets a score from 0 to 100.
The **name score** compares the activity words with the activity name using RapidFuzz (fuzzy text matching).
The **location score** compares the location the same way, and also checks key facts such as part, floor,
pier and chainage: if a report says "Part 3" and an activity is in Part 4, that clash costs a lot.
An optional **meaning score** comes from Gemini embeddings, so "piling" can match "Piles Work"; each
activity's embedding is worked out once and cached. The top 3 candidates are shown with a band:
**high** (75 or more), **medium** (50 to 74) and **low** (under 50). If the top two are tied the band drops
one step, and a three-way tie goes to low. Scores only rank candidates; they are not probabilities.
Every match still needs the planner's approval before the schedule changes (Phase 5).

## Files in this folder

- `backend-pytest.txt`: backend test output (26 passed)
- `match-eval.txt`: match eval, RapidFuzz only
- `match-eval-embeddings.txt`: match eval with Gemini embeddings
- `app-run.json`: the app's full answers for the 4 typed reports
- `phase4-matches.png`: screenshot of the app showing the matches

Rerun the match eval from `backend/`: `python -m tests.eval.run_match_eval` (add `--embeddings` to include Gemini embeddings).
