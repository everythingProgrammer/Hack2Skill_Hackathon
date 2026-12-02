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

1. Settings: copy `.env.example` to `.env`. The Gemini key can stay empty until Phase 3.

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
