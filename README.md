# SiteSync AI

Voice-first progress reporting for construction sites. Team GroundTruth, Hackathon Track 2
(Voice-Driven Agentic Workflow Automation).

A site supervisor says or types what got done, in English, Hindi or Hinglish
("Part 1 mein piles ka kaam 50 percent... nahi nahi, 60 percent ho gaya"). SiteSync writes it
down, pulls out location, activity, percent and dates, finds the matching Primavera P6
activities with a confidence band, and puts every proposed update in front of the planner.
Only approved updates change the schedule, and the updated schedule goes back out as files
P6 and Microsoft Project can import. Everything is kept in an audit trail.

![Architecture](docs/architecture.svg)

- **Demo:** [docs/demo-script.md](docs/demo-script.md) (story, exact phrases, fallbacks)
- **Build plan:** [docs/plan.html](docs/plan.html)
- **Test evidence for every phase:** [docs/test-evidence/](docs/test-evidence/README.md)

## What it does

| Step | How |
|---|---|
| Schedule in | Primavera `.xer` export read with the MPXJ Python package (WBS, activities, relationships, progress). Charset is detected, so Arabic names in windows-1256 work too. |
| Report | Push-to-talk in the browser, or typing. Voice clips are transcribed by Gemini, which also judges whether the audio was clear; the supervisor checks and fixes the text before sending. The recording is kept. |
| Extract | Gemini with a fixed JSON schema: location, activity, percent, expected finish, language, self-corrections, and a follow-up question if something is missing. |
| Match | RapidFuzz on the activity name, location keys (part, floor, pier, chainage) and Gemini embeddings. Top 3 candidates in High (≥75), Medium (50–74) or Low (<50). Scores rank candidates; they are not probabilities. |
| Review | Every item goes to the planner, whatever its band: approve (and edit), reject, or ask the supervisor. Low-band items usually go back with a question; the answer is read and matched again. |
| Apply | The planner applies approved decisions: percent, status, actual start and finish, finish date. Each change keeps the values before and after, who applied it and when. |
| Export | MSPDI `.xml` (Microsoft Project, also imports into P6) and `.xer`, written by MPXJ starting from the original file, so only approved activities change. |

**Audit trail.** Reports are never edited (corrections and answers are new linked reports).
Each decision stores the original activity values, what was proposed, what was approved, the
planner and the time. Decisions and applied updates are append-only: the database refuses to
change them.

## Honest limits

- **No live P6 connection.** Schedules travel as XER/MSPDI files. All reading goes through the
  `ScheduleSource` adapter (`backend/app/schedule/source.py`) and writing through
  `backend/app/schedule/mpxj_writer.py`, so a P6 EPPM REST adapter can replace them without
  touching the rest of the app.
- **Voice is record-then-transcribe**, not live streaming with Gemini Live.
- **Demo users** (supervisor Ravi Kumar, planner Anita Sharma) instead of real logins.
- Voice tests use a synthetic Indian English voice and synthetic site noise.

## Run it

You need Python 3.12 (newer FastAPI doesn't install on the macOS system Python 3.9),
Node 20+, and Java 11 or newer (MPXJ runs its Java library inside Python; no separate service).
On a Mac without Java: `brew install openjdk@21`, then follow brew's note to link it or set `JAVA_HOME`.

1. **Gemini access.** Copy `.env.example` to `.env`. Either use Vertex AI on a Google Cloud
   project (billed to its billing account and credits):

   ```bash
   gcloud auth application-default login
   ```
   ```
   GOOGLE_GENAI_USE_VERTEXAI=true
   GOOGLE_CLOUD_PROJECT=your-project-id
   GOOGLE_CLOUD_LOCATION=global
   GEMINI_MODEL=gemini-3.8-flash
   ```
   or put an AI Studio key in `GEMINI_API_KEY`. Never commit `.env`. Change the model with
   `GEMINI_MODEL` (`gemini-2.5-flash` is no longer served on new projects). Without Gemini
   access the app still runs and saves reports, but can't read them.

2. **Backend**, in one terminal:

   ```bash
   cd backend
   python3.12 -m venv .venv
   .venv/bin/pip install -r requirements.txt
   .venv/bin/uvicorn app.main:app --reload
   ```

3. **Frontend**, in a second terminal:

   ```bash
   cd frontend
   npm install
   npm run dev
   ```

4. Open http://localhost:5173. The top line should say **Backend OK** with Java and Gemini.
   Import one of the sample `.xer` files (or run the demo reset below).
   Roles: pick Ravi Kumar (supervisor) or Anita Sharma (planner) at the top of the page;
   add `?as=planner` or `?as=supervisor` to the address to open in that role.

### Demo reset and rehearsal

```bash
cd backend
.venv/bin/python -m scripts.demo_reset       # backend stopped: backs up the database, loads the Terminal Building schedule
.venv/bin/python -m scripts.demo_rehearsal   # backend running: plays the whole demo story through the API with real Gemini
```

## Tests

```bash
cd backend && .venv/bin/python -m pytest
```

Unit and API tests use fake AI, so they need no Gemini access. They cover XER parsing
against expected results built without MPXJ (`tests/fixtures/`, rebuilt with
`python -m tests.tools.make_expected`), the
schedule viewer, report extraction flow, matching, planner review and roles, apply, export
and re-import of both MSPDI and XER, and the voice flow.

Evaluations with real Gemini (from `backend/`):

| Command | Checks | Result |
|---|---|---|
| `python -m tests.eval.run_extraction_eval` | 10 English/Hindi/Hinglish reports, corrections, missing details | 8/10 correct (pass mark 8) |
| `python -m tests.eval.run_match_eval [--embeddings]` | 22 reports: right activity first, vague ones Low | 22/22 |
| `python -m tests.eval.run_voice_eval` (macOS) | 8 spoken reports with site noise vs typed | 8/8 clean, 7/8 at site noise |

Results and screenshots for every phase are in [docs/test-evidence/](docs/test-evidence/README.md).

## Folders

- `backend/app/`: FastAPI app. `schedule/` (XER read, apply, export), `reports/` (extraction),
  `matching/`, `voice/`, `api_*.py` (endpoints), `models.py` (tables)
- `backend/tests/`: tests, fixtures and real-Gemini evals; `backend/scripts/`: demo reset and rehearsal
- `frontend/src/`: React app (`components/ReportPanel`, `ReviewQueue`, `VoiceRecorder`, schedule viewer)
- `data/`: SQLite database, kept original XER files and voice recordings (git-ignored)
- `docs/`: plan, demo script, architecture diagram, test evidence
- `*.xer`: sample Primavera P6 schedules used as test data
