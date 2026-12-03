"""Phase 3 "done when" test: run 10 test reports through real Gemini and score them.

Needs GEMINI_API_KEY in the project's .env file. Uses about 10 small Gemini calls.
Run from backend/:  python -m tests.eval.run_extraction_eval
Writes the full results to docs/test-evidence/phase-3/extraction-eval.txt
"""

import json
import sys
from datetime import date, datetime, timezone
from pathlib import Path

from app.reports.extractor import GeminiExtractor
from app.reports.schema import ExtractionResult

HERE = Path(__file__).resolve().parent
OUT = HERE.parents[2] / "docs" / "test-evidence" / "phase-3" / "extraction-eval.txt"
PASS_MARK = 8


def _has_any(value, words) -> bool:
    return value is not None and any(w.lower() in value.lower() for w in words)


def check(case: dict, result: ExtractionResult) -> list[str]:
    """Return the problems found; an empty list means the case passed."""
    problems = []
    if result.language not in case["language"]:
        problems.append(f"language: expected {case['language']}, got {result.language!r}")

    unused = list(result.items)
    for n, want in enumerate(case["items"], 1):
        # Find the extracted item that best fits this expected item.
        def fits(item) -> bool:
            if "activity_any" in want and not _has_any(item.activity, want["activity_any"]):
                return False
            return "percent" not in want or item.percent_complete == want["percent"]

        match = next((i for i in unused if fits(i)), None)
        if match is None:
            problems.append(f"item {n}: nothing matches {want}")
            continue
        unused.remove(match)
        if "location_any" in want and not _has_any(match.location, want["location_any"]):
            problems.append(f"item {n}: location {match.location!r} should contain one of {want['location_any']}")
        if "date" in want and match.expected_completion != want["date"]:
            problems.append(f"item {n}: date expected {want['date']}, got {match.expected_completion!r}")

    if case.get("corrections") and not result.corrections:
        problems.append("a self-correction was made but none was recorded")
    if case["follow_up"] and not result.follow_up_question:
        problems.append("expected a follow-up question, got none")
    if not case["follow_up"] and result.follow_up_question:
        problems.append(f"did not expect a follow-up question, got {result.follow_up_question!r}")
    return problems


def main() -> int:
    data = json.loads((HERE / "report_cases.json").read_text(encoding="utf-8"))
    report_date = date.fromisoformat(data["report_date"])
    extractor = GeminiExtractor()

    lines = [
        "Phase 3 extraction eval",
        f"Run at {datetime.now(timezone.utc).isoformat(timespec='seconds')} with model {extractor.model_name}",
        f"Report date used: {report_date} ({report_date:%A})",
        "",
    ]
    passed = 0
    for case in data["cases"]:
        try:
            result = extractor.extract(case["text"], report_date)
            problems = check(case, result)
            got = result.model_dump_json(indent=1)
        except Exception as exc:  # count as a failure, keep going
            problems, got = [f"error: {exc}"], ""
        ok = not problems
        passed += ok
        lines += [
            f"--- Case {case['id']}: {case['kind']}  ->  {'PASS' if ok else 'FAIL'}",
            f"Report: {case['text']}",
            "Extracted:",
            got,
        ]
        lines += [f"Problem: {p}" for p in problems]
        lines.append("")
        print(f"case {case['id']:>2}: {'PASS' if ok else 'FAIL'}  {'; '.join(problems)}")

    verdict = "PASSED" if passed >= PASS_MARK else "FAILED"
    lines.append(f"RESULT: {passed} of {len(data['cases'])} correct (need {PASS_MARK}) -> {verdict}")
    print(lines[-1])
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Full results written to {OUT}")
    return 0 if passed >= PASS_MARK else 1


if __name__ == "__main__":
    sys.exit(main())
