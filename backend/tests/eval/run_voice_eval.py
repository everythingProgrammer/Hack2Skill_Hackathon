"""Phase 7 "done when" test: a Hinglish clip with site noise gives the same result as typing it.

Needs a Mac (the clips are spoken by macOS text-to-speech with `say`, then mixed
with synthetic site noise) and Gemini access in .env. About 3 Gemini calls per clip.

    python -m tests.eval.run_voice_eval            make clips, run the eval
    python -m tests.eval.run_voice_eval --reuse    reuse clips made earlier

For every case it runs the typed text through extraction + matching, then does the
same for the clip at three noise levels (transcribe -> extract -> match), and
compares: same number of items, same activity ranked first, same band, same
percent and same expected date.

Pass mark: at least 7 of 8 cases the same as typed at the "site noise" level.
The "very loud" level is reported, not scored; there, what matters is that a
clip that isn't the same is flagged (noisy/unusable or [unclear]) so the
supervisor checks it before sending.
Writes docs/test-evidence/phase-7/voice-eval.txt and keeps the clips (.m4a) there.
"""

import array
import json
import math
import random
import shutil
import subprocess
import sys
import tempfile
import wave
from datetime import date, datetime, timezone
from pathlib import Path

from app.matching.scorer import match_item
from app.reports.extractor import GeminiExtractor
from app.voice.transcriber import GeminiTranscriber

from .run_match_eval import docs_for

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
OUT_DIR = ROOT / "docs" / "test-evidence" / "phase-7"
CLIPS = OUT_DIR / "clips"
XER = "TERMINAL BUILDING-AIRPORT.xer"
RATE = 16000
LEVELS = [("clean", None), ("site noise", 5.0), ("very loud", 0.0)]  # speech-to-noise ratio in dB
PASS_MARK = 7


# ------------------------------------------------------------------ making the clips


def pick_voice() -> str:
    """An Indian English voice if the Mac has one, else the default voice."""
    listing = subprocess.run(["say", "-v", "?"], capture_output=True, text=True).stdout
    for wanted in ("en_IN", "en-IN"):
        for line in listing.splitlines():
            if wanted in line:
                return line.split(wanted)[0].strip().rsplit("  ", 1)[0].strip()
    return ""


def speak(text: str, voice: str, path: Path) -> None:
    cmd = ["say", "-o", str(path), f"--data-format=LEI16@{RATE}"]
    if voice:
        cmd += ["-v", voice]
    subprocess.run(cmd + [text], check=True)


def read_wav(path: Path) -> array.array:
    with wave.open(str(path)) as w:
        assert w.getnchannels() == 1 and w.getsampwidth() == 2
        return array.array("h", w.readframes(w.getnframes()))


def write_wav(path: Path, samples: list[float]) -> None:
    peak = max(1.0, max(abs(s) for s in samples))
    scale = min(1.0, 32000 / peak)
    data = array.array("h", (int(s * scale) for s in samples))
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(data.tobytes())


def site_noise(n: int, seed: int) -> list[float]:
    """Generator hum + low rumble + hammer blows + grinder whine. Deterministic per seed."""
    rnd = random.Random(seed)
    out = [0.0] * n
    brown = 0.0
    for i in range(n):
        t = i / RATE
        brown = 0.98 * brown + rnd.uniform(-1, 1)
        hum = sum(math.sin(2 * math.pi * f * t) / k for k, f in enumerate((100, 200, 300), 1))
        out[i] = 0.6 * brown + 0.5 * hum
    # Hammer blows: short bursts of noise, 1-2 per second, decaying fast.
    t = rnd.uniform(0.1, 0.5)
    while t < n / RATE:
        start = int(t * RATE)
        strength = rnd.uniform(2.0, 5.0)
        for j in range(min(int(0.08 * RATE), n - start)):
            out[start + j] += strength * rnd.uniform(-1, 1) * math.exp(-j / (0.012 * RATE))
        t += rnd.uniform(0.5, 1.0)
    # Grinder: a whine that comes and goes.
    for i in range(n):
        t = i / RATE
        if int(t / 1.5) % 2:
            out[i] += 0.4 * math.sin(2 * math.pi * (2800 + 200 * math.sin(t)) * t)
    return out


def rms(xs) -> float:
    return math.sqrt(sum(x * x for x in xs) / max(1, len(xs)))


def mix(speech: array.array, snr_db: float, seed: int) -> list[float]:
    pad = int(0.6 * RATE)  # noise before and after the speech, like a real recording
    s = [0.0] * pad + [float(x) for x in speech] + [0.0] * pad
    noise = site_noise(len(s), seed)
    gain = rms(speech) / (rms(noise) * 10 ** (snr_db / 20))
    return [a + gain * b for a, b in zip(s, noise)]


def make_clips(cases: list[dict]) -> str:
    if not shutil.which("say") or not shutil.which("afconvert"):
        sys.exit("This needs macOS (the `say` and `afconvert` commands).")
    voice = pick_voice()
    CLIPS.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        for case in cases:
            raw = Path(tmp) / f"{case['id']}.wav"
            speak(case["text"], voice, raw)
            speech = read_wav(raw)
            for level, snr in LEVELS:
                wav = Path(tmp) / f"{case['id']}-{level}.wav"
                if snr is None:
                    pad = [0.0] * int(0.6 * RATE)
                    write_wav(wav, pad + [float(x) for x in speech] + pad)
                else:
                    write_wav(wav, mix(speech, snr, seed=case["id"]))
                # AAC in .m4a, like a phone or Safari recording, and small enough to keep.
                subprocess.run(
                    ["afconvert", "-f", "m4af", "-d", "aac", str(wav), str(clip_path(case, level))], check=True
                )
    return voice or "(default voice)"


def clip_path(case: dict, level: str) -> Path:
    return CLIPS / f"case{case['id']}-{level.replace(' ', '-')}.m4a"


# ------------------------------------------------------------------ the comparison


def outcome(extraction) -> list[tuple]:
    """What would reach the planner: per item, top activity, band, percent, date. Sorted."""
    docs = docs_for(XER)
    rows = []
    for item in extraction.items:
        m = match_item(item.location, item.activity, docs)
        top = m.candidates[0].activity.activity_id if m.candidates else None
        rows.append((top, m.band, item.percent_complete, item.expected_completion))
    return sorted(rows, key=lambda r: (r[0] or "", r[2] or 0))


def show(rows: list[tuple]) -> str:
    return "; ".join(f"{top} ({band}) {pct}%{' by ' + d if d else ''}" for top, band, pct, d in rows) or "(nothing)"


def main() -> int:
    data = json.loads((HERE / "voice_cases.json").read_text(encoding="utf-8"))
    cases = data["cases"]
    report_date = date.fromisoformat(data["report_date"])
    voice = "(reused clips)" if "--reuse" in sys.argv else make_clips(cases)

    # Read the schedule (this starts Java for MPXJ) before any Gemini client exists, the
    # way the app does at startup.
    docs_for(XER)
    transcriber = GeminiTranscriber()
    extractor = GeminiExtractor()
    lines = [
        "Phase 7 voice eval: spoken + site noise vs typed",
        f"Run at {datetime.now(timezone.utc).isoformat(timespec='seconds')} with model {extractor.model_name}",
        f"Speech: macOS `say`, voice {voice}. Noise: generator hum, rumble, hammer blows, grinder.",
        f"Levels: " + ", ".join(f"{name} ({'no noise' if snr is None else f'{snr:g} dB speech-to-noise'})" for name, snr in LEVELS),
        f"Report date: {report_date}",
        "",
    ]
    same = {name: 0 for name, _ in LEVELS}
    unsafe = 0
    for case in cases:
        typed = outcome(extractor.extract(case["text"], report_date))
        right = [r[0] for r in typed] == sorted(case["expect"])
        lines += [f"--- Case {case['id']}: {case['kind']}", f"typed:  {case['text']}",
                  f"        -> {show(typed)}{'' if right else '   (note: not the expected ' + ', '.join(case['expect']) + ')'}"]
        print("\n".join(lines[-3:]), flush=True)  # progress as it goes; the full file is written at the end
        for level, _ in LEVELS:
            path = clip_path(case, level)
            try:
                heard = transcriber.transcribe(path.read_bytes(), "audio/mp4")
                got = outcome(extractor.extract(heard.transcript, report_date)) if heard.transcript.strip() else []
                ok = got == typed
                flagged = heard.audio_quality != "clear" or "[unclear]" in heard.transcript
                text = f"[{heard.audio_quality}{': ' + heard.issue if heard.issue else ''}] {heard.transcript}"
            except Exception as exc:
                ok, flagged, got, text = False, True, [], f"error: {exc}"
            same[level] += ok
            if level == "very loud" and not ok and not flagged:
                unsafe += 1
            verdict = "SAME" if ok else ("DIFFERENT, flagged for checking" if flagged else "DIFFERENT, not flagged")
            lines += [f"{level:>10}: {text}", f"            -> {show(got)}   {verdict}"]
            print("\n".join(lines[-2:]), flush=True)
        lines.append("")

    n = len(cases)
    passed = same["site noise"] >= PASS_MARK
    lines += [
        "Summary (same result as typing):",
        *[f"  {level}: {same[level]}/{n}" for level, _ in LEVELS],
        f"  very loud clips that came out different without a warning: {unsafe}",
        f"Pass mark: {PASS_MARK}/{n} at site noise -> {'PASS' if passed else 'FAIL'}",
    ]
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    (OUT_DIR / "voice-eval.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
