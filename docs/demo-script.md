# SiteSync AI demo script (about 6 minutes)

Team GroundTruth, Track 2: Voice-Driven Agentic Workflow Automation.

## Before the demo (5 minutes)

1. Keep the Mac plugged in and awake (`caffeinate -dims` in a spare Terminal window).
2. Reset to a clean demo, with the backend stopped:
   ```bash
   cd backend
   .venv/bin/python -m scripts.demo_reset
   ```
3. Start the app as usual: `.venv/bin/uvicorn app.main:app --reload` in `backend/`, `npm run dev` in `frontend/`.
4. Open http://localhost:5173 in Chrome and allow the microphone once (press Hold to talk, then Allow).
5. Optional dry run: `.venv/bin/python -m scripts.demo_rehearsal` runs the whole story below through
   the API with real Gemini. Run `demo_reset` again afterwards so the demo starts clean.

## The story

**Problem (20 s).** Site supervisors report progress by phone calls and WhatsApp. Planners re-type
it into Primavera P6 days later, if at all. SiteSync lets the supervisor just say it, in Hinglish,
and the planner approves each update before anything changes in the schedule.

### 1. The schedule (30 s), as Anita Sharma (Planner)
- The Terminal Building schedule, imported from a real P6 `.xer` export: 66 activities, WBS, dates.
- Say plainly: *this is file-based today (XER in, XER/MSPDI out). Everything goes through one
  adapter, so a live P6 REST connection replaces the file adapter later.*

### 2. A typed Hinglish report with a correction (60 s), as Ravi Kumar (Site supervisor)
Type (or press Example 2 and edit):
> Part 1 mein piles ka kaam 50 percent... nahi nahi, 60 percent ho gaya hai. Part 3 first floor slab bhi start ho gaya, 20 percent.

Show: Gemini splits it into two items, uses **60** (not 50) and records the correction, and finds
*BA-P1-30 Piles Work* and *BA-P3-140 Slab Works* with **High** confidence.
Say: *the original text is stored exactly as said; corrections never overwrite it.*

### 3. Voice with site noise (60 s), as Ravi
Hold **🎤 Hold to talk** and say:
> Part 2 ground floor columns are 70 percent done. And Part 2 ground floor hollow core slab has started, about 10 percent.

Show: the transcript appears in the box for Ravi to check and fix, and a warning shows if the
background was noisy. Submit. The report carries a **🎤 Voice** tag and the original recording.
If the room is too quiet for a "site" feel, play a clip from `docs/test-evidence/phase-7/clips/`
on a phone next to the laptop.

### 4. A vague report goes back (60 s)
As Ravi, type: `Columns ka kaam 40 percent ho gaya hai.`
Switch to **Anita**: it's **Low** (no part or floor said, too many column activities). She writes
*"Which part and floor are these columns on?"* and presses **Ask supervisor**.
Switch to **Ravi**: the question is waiting. Answer `Part 4 first floor.` It comes back **High**:
*BA-P4-160 Columns*.

### 5. The planner decides (60 s), as Anita
- Approve piles 60%.
- Approve the slab but **change 20 to 25** with a note ("checked with site engineer"):
  the audit keeps both the reported 20 and the approved 25.
- **Reject** the hollow core slab ("site log says it hasn't started").
- Approve columns 70% and Part 4 columns 40%.
Say: *every update needs a planner decision, whatever the confidence. Scores rank candidates;
they are not probabilities.*

### 6. Apply and export (60 s)
- Press **Apply to schedule**. The table shows each activity before and after (percent, status,
  actual start, finish), who applied it and when.
- The audit trail shows every decision with the original report text, proposed values, approved
  values and the time.
- Download **MSPDI (.xml)** and **XER**. Open the XML in MS Project (or re-import the XER into P6):
  only the approved activities changed. Our tests re-import both files to prove this.

### Close (20 s)
Voice or text in Hinglish → AI extraction with corrections → ranked matches with confidence bands
→ mandatory planner approval → schedule update with full audit → P6 / MS Project files.

## If something goes wrong
- **Gemini is slow or down:** each call gives up after 90 s and retries; a failed report is still
  saved and has a **Try again** button. Fall back to the typed examples.
- **The microphone doesn't work:** type the same sentence; voice is the same pipeline after transcription.
- **Gemini mis-hears a number** (it once heard 30 for 60 in loud noise): that's the point of the
  supervisor's check and the planner's review. Show the edit and the audit trail.
- **Start over:** stop the backend, run `scripts.demo_reset`, start it again.

## Honest limits (say them if asked)
- No live P6 connection yet: XER/MSPDI files in and out, through a swappable adapter.
- Voice is record-then-transcribe (Gemini), not live streaming with Gemini Live.
- Demo users instead of real logins.
- Voice tests used a synthetic Indian English voice and synthetic site noise, not real site recordings.
