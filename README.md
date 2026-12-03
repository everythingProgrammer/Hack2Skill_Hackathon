# SiteSync AI

Voice-first progress reporting for construction sites (team GroundTruth, Hackathon Track 2).
The build plan is in [docs/plan.html](docs/plan.html).

## Folders

- `backend/`: Python FastAPI app (SQLite through SQLAlchemy)
- `frontend/`: React + TypeScript app (Vite)
- `data/`: the SQLite database file is created here (git-ignored)
- `docs/`: plan and notes
- `*.xer`: sample Primavera P6 schedules used as test data

## Run it locally

You need Python 3.12 (newer FastAPI doesn't install on the macOS system Python 3.9), Node 20+, and Java 11 or newer.

Java is needed because we read Primavera `.xer` files with the MPXJ Python
package, which runs the MPXJ Java library inside Python (no separate service).
Check with `java -version`. On a Mac without Java: `brew install openjdk@21`,
then follow brew's note to link it, or set `JAVA_HOME` to its path.

1. Settings: copy `.env.example` to `.env` and put your Gemini API key after `GEMINI_API_KEY=`.
   Without a key the app still runs and saves reports, but can't read them.

2. Backend, in one terminal:

   ```bash
   cd backend
   python3.12 -m venv .venv
   source .venv/bin/activate
   pip install -r requirements.txt
   uvicorn app.main:app --reload
   ```

3. Frontend, in a second terminal:

   ```bash
   cd frontend
   npm install
   npm run dev
   ```

4. Open http://localhost:5173. It should say **Backend OK (database: ok, Java for MPXJ: ok)**.
   Choose one of the sample `.xer` files and press Import.

Roles: pick Ravi Kumar (supervisor) or Anita Sharma (planner) at the top of the page; add ?as=planner to the address to open as planner.

## Schedules: file-based today

We don't have a live Primavera P6 connection. Schedules come from `.xer` files
exported from P6 and are read with MPXJ. All reading goes through the
`ScheduleSource` adapter in `backend/app/schedule/source.py`, so a live P6 API
source can be added later without touching the rest of the app.

## Tests

```bash
cd backend && source .venv/bin/activate && pytest
```

The import test checks what MPXJ reads against expected results in
`backend/tests/fixtures/`. Those were built from the raw XER tables by a small
reader that doesn't use MPXJ (`backend/tests/tools/`), since there's no P6 to
compare against. Rebuild them with `python -m tests.tools.make_expected`.

### Report extraction check (real Gemini, Phase 3)

Runs 10 test reports (English, Hindi, Hinglish, self-corrections, missing details)
through Gemini and scores them against expected answers in `backend/tests/eval/report_cases.json`.
Needs the key in `.env`; uses about 10 small Gemini calls.

```bash
cd backend && source .venv/bin/activate && python -m tests.eval.run_extraction_eval
```

Results are written to `docs/test-evidence/phase-3/extraction-eval.txt`.

Phase 4 match test: from backend/, `python -m tests.eval.run_match_eval` (add `--embeddings` to include Gemini embeddings)

Vertex AI can be used instead of a key: set `GOOGLE_GENAI_USE_VERTEXAI`, `GOOGLE_CLOUD_PROJECT` and
`GOOGLE_CLOUD_LOCATION` (see `.env.example`) and run `gcloud auth application-default login` once.
The default model is `gemini-3.8-flash` (`gemini-2.5-flash` is no longer served on new projects); change it with `GEMINI_MODEL`.
