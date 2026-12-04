# Phase 7: voice reports (record, Gemini transcription, supervisor checks the text, send)

**Done when:** a Hinglish voice report recorded with site noise gives the same result as typing it: same items,
same activity ranked first, same band, same percent and same expected date. Pass mark: at least 7 of 8 cases the
same at the "site noise" level.

**Result: passed, 7 of 8 at site noise.** The one case that came out different was flagged "noisy" for the
supervisor to check. Ran on Abhinav's MacBook Air (Python 3.12, Node 26, real Gemini `gemini-3.8-flash` via
Vertex AI) on 4–5 Dec 2026. The app ran the normal way (`uvicorn app.main:app --reload`, `npm run dev`), with no
setting overrides.

| Test | Result |
|---|---|
| Backend tests (`pytest -q`, [pytest.txt](pytest.txt)) | 39 passed |
| Frontend build (`npm run build`) | Built, no type errors |
| Voice eval (`python -m tests.eval.run_voice_eval`, [voice-eval.txt](voice-eval.txt)) | **PASS**: clean 8/8, site noise 7/8, very loud 7/8; 0 different-and-unflagged |
| End-to-end through the HTTP API with one real clip | Transcribe → report with `source: "voice"` → in the planner queue with `report.voice` → audio downloads byte-identical |
| Too-short upload (300 bytes) | **400** "Recording is too short. Hold the button while you speak." ([06-too-short.txt](06-too-short.txt)) |
| Wrong type (`text/plain`) | **415** "Unsupported audio type text/plain." |
| Corrupt audio (2,000 random bytes) | 200 with `status: "failed"`, `rerecord: true`. Gemini said "malformed or corrupted" ([05-corrupt-upload.json](05-corrupt-upload.json)) |
| `data/uploads/` (recordings land in `data/uploads/voice/`) git-ignored | Yes (`.gitignore:25`) |

## How the clips were made

The eval script makes them itself on a Mac:

- **Speech:** macOS text-to-speech, `say -v "Aman"`. Aman is an Indian English (`en_IN`) voice; the script picks the
  first `en_IN` voice installed. Installed Indian voices (`say -v '?' | grep -i -E 'en_IN|hi_IN'`): Aman, Rishi and
  Tara (en_IN), and Lekha (hi_IN, not used). Recorded as 16 kHz mono.
- **Noise:** synthetic site noise: brown-noise rumble, a 100/200/300 Hz generator hum, hammer blows (short decaying
  bursts, 1–2 per second) and a grinder whine that comes and goes. It plays for 0.6 s before and after the speech,
  as in a real recording.
- **Levels:** clean (no noise), **site noise** (5 dB speech-to-noise, the scored level) and very loud
  (0 dB, reported, not scored).
- **Format:** converted to AAC `.m4a` with `afconvert`, the same type a phone browser records. All 24 clips are
  in [clips/](clips/) (596 KB in total). For example, `afinfo clips/case1-site-noise.m4a` gives 1 ch, 16000 Hz, AAC,
  7.7 s, about 25 kbit/s, 28,499 bytes. The clips run 3.2 s (case 7) to 8.5 s (case 4).

I couldn't listen to the clips during this run. The transcripts below show what Gemini heard.

The final eval run used `--reuse` on clips that a full run made a few minutes earlier, with the same voice and the
same noise seeds. That's why the header of `voice-eval.txt` says "voice (reused clips)".

For each case, the eval sends the typed text through extraction and matching, then does the same for each clip
(Gemini transcription → extraction → matching) and compares the results.

## Results

| Case | Kind | Clean | Site noise | Very loud |
|---|---|---|---|---|
| 1 | Hinglish, date | SAME | **DIFFERENT, flagged** (heard 30% for 60%) | **DIFFERENT, flagged** (30%, "Part B", medium band) |
| 2 | Hinglish, "complete" = 100% | SAME | SAME | SAME |
| 3 | Hinglish, self-correction (40… no, 45) | SAME | SAME | SAME |
| 4 | English, two items | SAME | SAME | SAME |
| 5 | Hinglish, interruption ("ek minute…") | SAME | SAME | SAME |
| 6 | Hinglish, basement, "agle Monday" | SAME | SAME | SAME |
| 7 | English, backfill complete | SAME | SAME | SAME |
| 8 | Hinglish, R C footings | SAME | SAME | SAME |
| **Same as typed** | | **8/8** | **7/8** | **7/8** |

The case that differed:

> typed: Part 3 first floor pe slab ka kaam **60** percent ho gaya hai, 20 December tak khatam ho jayega.
> site noise `[noisy: background machine noise]`: Part 3 first floor pe slab ka kaam **30** percent ho gaya hai. The 20th of December tak khatam ho jayega.
> very loud `[noisy: background machine noise]`: Part **B** first floor pe slab ka kaam **30** percent ho gaya hai. 20th of December tak khatam ho jayega.

At both noise levels the activity (BA-P3-140) and the date were still right. Only the percent was wrong (and the
band dropped to medium at very loud). Gemini marked both clips "noisy", so the UI shows them as needing a check
before sending. Gemini also heard "20 December" as "the 20th of December" every time; it reads back as the same date.

## End-to-end run in the real app

Project 1, "Terminal Building 2" (from TERMINAL BUILDING-AIRPORT.xer), on the running app.

1. `curl -F "audio=@clips/case1-site-noise.m4a;type=audio/mp4" -F reporter_name="Ravi Kumar" -F project_id=1
   http://localhost:8000/api/voice/transcribe` → [01-transcribe.json](01-transcribe.json): clip 1, `status: ok`,
   `language: hinglish`, `audio_quality: clear`, `rerecord: false`, and the transcript
   "Part 3 first floor pe slab ka kaam 30 percent ho gaya hai, the 20th of December tak khatam ho jaayega."
2. `POST /api/reports` as supervisor (`X-SiteSync-Role: supervisor`, `X-SiteSync-User: Ravi Kumar`) with that text,
   `project_id: 1`, `voice_clip_id: 1` → [02-report.json](02-report.json): report 20, `source: "voice"`, voice block
   `{clip_id: 1, audio_quality: clear, edited: false}`; one item, slab work at Part 3 First Floor, 30%,
   20 Dec 2026, **high** band, top candidate BA-P3-140 Slab Works (99.6).
3. `GET /api/review/queue?project_id=1` → [03-queue.json](03-queue.json): 13 items waiting. Item 28 (report 20) is the
   only one with `source: "voice"`, and it carries `report.voice`.
4. `GET /api/voice/clips/1/audio` → 200 `audio/mp4`, 28,499 bytes, byte-identical to the uploaded clip.
   `GET /api/voice/clips/1` → [04-clip.json](04-clip.json), now linked to `report_id: 20`.

The report is left in the planner's queue; it was not approved.

**Note:** this is the same clip that came out wrong in the eval. Here too Gemini heard 30% for 60%, but this time it
said the audio was **clear**, so nothing warned that the text needed checking. The same clip got "noisy" in one call
and "clear" in another. The audio-quality flag helps, but it isn't a guarantee; the supervisor reading the text
before sending, and the planner's review, are what catch this.

## Screenshots

Headless Google Chrome (1280 px wide), driven by [screenshots.mjs](screenshots.mjs), which picks project 1 in the
project picker first (output: [screenshots.txt](screenshots.txt)):

- [phase7-supervisor.png](phase7-supervisor.png) (`?as=supervisor`): the **🎤 Hold to talk** button above the text
  box. Report 20 is at the top of "Recent reports" with its **🎤 Voice** tag and an audio player, then the
  extraction and the high-band match.
- [phase7-planner.png](phase7-planner.png) (`?as=planner`): report 20's card in "Waiting for you" shows the
  **🎤 Voice** tag and audio player above "AI read: slab work at Part 3, First Floor, 30%, finish by 20 Dec 2026".
  No Hold to talk button here, as expected for the planner.

## Change made during this phase

The voice eval twice stopped making progress, each time inside a Gemini network read that never returned: once for
about 35 minutes, once for about 40. No Gemini client in the app had a time limit. I added `gemini_http_options()` in
`backend/app/config.py` (90-second timeout, 3 attempts; timeouts and dropped connections are retried) and used it for
all three clients: transcriber, extractor and embeddings. The app gets the same protection.

The exact cause of the stalls wasn't pinned down. On their own, all 8 typed extractions took 2–7 s each, with and
without Java started first, and the final run went through without a stall. I also made two small changes to the eval
script: it reads the schedule (starting Java) before creating the Gemini clients, as the app does, and it prints each
result as it goes. The scoring is unchanged.

## Limitations

- **Record, then transcribe.** The supervisor holds the button, the recording uploads when it ends, and Gemini
  transcribes the whole clip. There is no live streaming (Gemini Live); a few seconds' wait after speaking is fine
  for reports this short.
- **Synthetic voice and noise.** The clips are macOS text-to-speech (one Indian English voice) plus generated noise,
  not a real supervisor on a real site. Real accents, real machinery and phone microphones will be harder, and case 1
  shows that numbers are the weak spot.
- **Microphone tested only with a fake device.** Headless Chrome can't use a real microphone. The hold-to-talk flow
  (MediaRecorder → upload → transcript in the text box → send) was checked in the cloud workspace with Chromium's
  fake microphone (`--use-fake-device-for-media-stream`) when the phase was built, not with a real mic on the Mac.
  That check isn't repeated in this evidence. On the Mac, only the HTTP side was tested, with a real clip (above).
