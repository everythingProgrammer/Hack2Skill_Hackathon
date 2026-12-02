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

You need Python 3.10+, Node 20+, and (from Phase 1) Java 11+ for MPXJ.

1. Settings: copy `.env.example` to `.env`. The Gemini key can stay empty until Phase 3.

2. Backend, in one terminal:

   ```bash
   cd backend
   python3 -m venv .venv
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

4. Open http://localhost:5173. It should say **Backend OK (database: ok)**.

## Tests

```bash
cd backend && source .venv/bin/activate && pytest
```
