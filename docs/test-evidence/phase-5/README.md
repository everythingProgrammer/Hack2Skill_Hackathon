# Phase 5: roles and planner review

**Done when:** a supervisor's report appears in the planner's queue; approving changes nothing yet, rejecting leaves the schedule as it was.

**Result: passed.** Ran on Abhinav's MacBook Air (Python 3.12, real Gemini `gemini-3.8-flash` via Vertex AI), 4 Dec 2026.

| Test | Result |
|---|---|
| Backend tests (`pytest`) | 33 passed |
| Frontend build (`npm run build`) | Built, no errors |
| Real app run with curl ([app-run.txt](app-run.txt), raw JSON in [app-run.json](app-run.json)) | All checks below passed |
| Browser click-through in the cloud ([browser-flow-cloud.txt](browser-flow-cloud.txt)) | Passed. A fixed stand-in reader replaced Gemini there; matching and review were the real code |

Real app run (project "Terminal Building 2"). Ravi Kumar (supervisor) sent:
"Part 3 ke first floor pe slab ka kaam 60 percent ho gaya, Part 1 mein piles ka kaam 60 percent, aur columns ka kaam 40 percent ho gaya" (report 13).

| Item | In the planner's queue as | Planner (Anita Sharma) | HTTP |
|---|---|---|---|
| slab, Part 3 First Floor, 60% | high, BA-P3-140 Slab Works | Approved BA-P3-140 at 60% | 200 |
| piles, Part 1, 60% | high, BA-P1-30 Piles Work | Rejected ("Demo: rejected") | 200 |
| columns, 40% | high, BA-P1-110 Columns (Gemini placed it in Part 1) | Sent back: "Which part and floor are the columns on?" | 200 |

- Deciding without the planner role: **403**. Approving the slab item a second time: **409** (decisions are final).
- Schedule before and after the decisions: **identical** (`cmp` on all 66 activities). The approved activity is still 0%, Not started.
- The question showed up for Ravi Kumar. He answered "Part 4 first floor" (report 14, linked to 13). The question then
  disappeared, and the columns item came back **high, BA-P4-160 Columns (Part 4 › First Floor)**.
- Audit trail: 3 rows for report 13 (approve, reject, sent back), each with the original report, what was proposed,
  the planner's name and time. The approve row also has what was approved (BA-P3-140, 60%) and the activity's values
  before (0%, Not started, 28 Jan 2013 to 26 Feb 2013).

Things to know from this run:

- The task expected columns to land in the low band. Gemini carried "Part 1" over from the piles phrase, so it came back high.
  The planner can still send it back, as done here.
- An answer is read together with the earlier report, so Gemini read all three items again. Slab and piles, which were
  already decided on report 13, are back in the queue as new items on report 14. Fixed, see the last section.
- Report 12 is an earlier try of this same run. My script stopped after approving its slab item (it searched for "pile",
  and Gemini wrote "piling work"). Its other two items are still in the queue.

Screenshots:

- [phase5-planner.png](phase5-planner.png): the planner's view. The queue (11 waiting, clear ones first, each with candidates, % and finish,
  Approve / Reject / Ask supervisor), then the audit trail, then the schedule, where every activity is still 0% and Not started.
- [phase5-supervisor.png](phase5-supervisor.png): the supervisor's view. Report 14 marked "answer to #13" with columns at BA-P4-160;
  report 13 shows Approved, Rejected and Sent back with the planner's name and question.

## How it works

- Two demo users: Ravi Kumar (supervisor) and Anita Sharma (planner), picked at the top of the page. No password yet.
  Add `?as=planner` to the address to open as planner.
- Every matched item waits in the planner's queue, whatever its band.
- The planner can approve (pick a candidate or any activity, edit % and finish), reject, or ask the supervisor a question.
- The supervisor's answer is a new report linked to the old one, and it is read and matched again.
- Every decision is saved once and can never be edited. The audit keeps the original report, what was proposed,
  what was approved, the activity's values before, the planner and the time.
- Approving changes nothing in the schedule yet. Applying approved updates comes in the next phase.

## Files

- `backend-pytest.txt`: backend test output
- `app-run.txt`, `app-run.json`: the real app run, every request and response
- `phase5-planner.png`, `phase5-supervisor.png`: screenshots from Chrome headless
- `browser-flow.js`, `browser-flow-cloud.txt`: the cloud browser click-through and its result

## Fix: answers no longer repeat decided items

When the supervisor answers a planner's question, Gemini now reads only the item that was sent back
(its phrase, how it was read, the question and the answer), not the whole earlier report.
So items the planner already approved or rejected don't come back.

Checked again on the Mac with real Gemini, 4 Dec 2026 (details at the end of [app-run.txt](app-run.txt)).
Backend tests: 33 passed.

1. Ravi Kumar sent "Part 2 ground floor pe columns ka kaam 50 percent, aur slab bhi 30 percent ho gaya" (report 15).
   The queue showed columns at high, BA-P2-140 Columns (Part 2, Ground Floor), and slab at low, BA-P2-150 Hollow Core Slab.
2. Anita Sharma approved columns (BA-P2-140) and sent slab back: "Which part and floor is the slab on?"
3. Ravi Kumar answered "Part 3 first floor" (report 16, linked to 15).
4. Gemini read **only one item** from the answer: slab, Part 3 First Floor, 30%, high, **BA-P3-140 Slab Works**.
   No new columns item. Nothing from report 15 is left in the queue, and no question is left open.
