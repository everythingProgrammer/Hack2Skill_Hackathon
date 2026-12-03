"""Phase 4 "done when" test: does the right activity come first, and do vague reports land in low?

Runs every case in match_cases.json against the real sample schedules.
    python -m tests.eval.run_match_eval                 RapidFuzz only (no Gemini needed)
    python -m tests.eval.run_match_eval --embeddings    also the Gemini "meaning" score (a few hundred
                                                        tiny embedding calls, cached for the run)
Writes the results to docs/test-evidence/phase-4/match-eval[-embeddings].txt
"""

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

from app.matching.scorer import HIGH, MEDIUM, ActivityDoc, MatchResult, match_item
from app.schedule.source import XerFileSource

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
CASES = json.loads((HERE / "match_cases.json").read_text(encoding="utf-8"))["cases"]
SEP = " › "

_docs: dict[str, list[ActivityDoc]] = {}


def docs_for(xer: str) -> list[ActivityDoc]:
    if xer not in _docs:
        project = XerFileSource(ROOT / xer).load()[0]
        wbs = {w.source_uid: w for w in project.wbs}

        def path(uid):
            names, node = [], wbs.get(uid)
            while node is not None and node.parent_source_uid is not None:
                names.append(node.name)
                node = wbs.get(node.parent_source_uid)
            return SEP.join(reversed(names))

        _docs[xer] = [
            ActivityDoc(n, a.activity_id, a.name, path(a.wbs_source_uid)) for n, a in enumerate(project.activities)
        ]
    return _docs[xer]


def check(case: dict, result: MatchResult) -> list[str]:
    problems = []
    top = [c.activity.activity_id for c in result.candidates]
    if "expect" in case:
        if not top or top[0] != case["expect"]:
            problems.append(f"expected {case['expect']} first, got {top[:1]}")
        if result.band == "low":
            problems.append("right activity but band is low")
    if "expect_band" in case and result.band != case["expect_band"]:
        problems.append(f"expected band {case['expect_band']}, got {result.band}")
    for wanted in case.get("expect_among", []):
        if wanted not in top:
            problems.append(f"{wanted} missing from the top 3")
    return problems


def run(meaning_for=None) -> list[tuple[dict, MatchResult, list[str]]]:
    out = []
    for case in CASES:
        docs = docs_for(case["xer"])
        meaning = meaning_for(case["xer"]) if meaning_for else None
        result = match_item(case["location"], case["activity"], docs, meaning)
        out.append((case, result, check(case, result)))
    return out


def gemini_meaning():
    from app.matching.embeddings import GeminiEmbedder, cosine, to_score

    embedder = GeminiEmbedder()
    cache: dict[str, list[float]] = {}

    def vec(texts: list[str]) -> None:
        todo = [t for t in dict.fromkeys(texts) if t not in cache]
        for i in range(0, len(todo), 50):
            for t, v in zip(todo[i : i + 50], embedder.embed(todo[i : i + 50])):
                cache[t] = v

    def factory(xer: str):
        def meaning(query, docs):
            vec([query] + [d.text for d in docs])
            return [to_score(cosine(cache[query], cache[d.text])) for d in docs]

        return meaning

    return factory, embedder.model


def report(results, label: str) -> tuple[str, int, int, int, int]:
    lines = []
    named = [r for r in results if "expect" in r[0]]
    vague = [r for r in results if r[0].get("expect_band") == "low"]
    first_ok = sum(1 for c, res, p in named if res.candidates and res.candidates[0].activity.activity_id == c["expect"])
    vague_ok = sum(1 for c, res, p in vague if res.band == "low")
    passed = sum(1 for _, _, p in results if not p)
    lines.append(f"SiteSync AI, Phase 4 match eval ({label})")
    lines.append(f"Run at {datetime.now(timezone.utc).isoformat(timespec='seconds')}")
    lines.append(f"Bands: high >= {HIGH}, medium {MEDIUM}-{HIGH - 1}, low < {MEDIUM}. Scores rank; they are not probabilities.")
    lines.append("")
    for case, res, problems in results:
        verdict = "PASS" if not problems else "FAIL"
        want = case.get("expect") or f"band {case.get('expect_band')}"
        lines.append(f"[{verdict}] case {case['id']} ({case['xer'].split('.')[0]}): \"{case['said']}\"")
        lines.append(f"    extracted: location={case['location']!r}, activity={case['activity']!r}   expected: {want}")
        lines.append(f"    band: {res.band.upper()} ({res.method}) - {res.reason}")
        for n, c in enumerate(res.candidates, 1):
            parts = [f"name {c.name_score}", f"location {c.location_score}"]
            if c.meaning_score is not None:
                parts.append(f"meaning {c.meaning_score}")
            lines.append(
                f"    {n}. {c.activity.activity_id:<18} {c.score:5.1f}  {c.activity.name} @ {c.activity.location}"
                f"   ({', '.join(parts)})"
            )
        for p in problems:
            lines.append(f"    problem: {p}")
        lines.append("")
    lines.append(
        f"Correct activity ranked first: {first_ok}/{len(named)}. "
        f"Vague reports in the low band: {vague_ok}/{len(vague)}. Cases passed: {passed}/{len(results)}."
    )
    return "\n".join(lines) + "\n", first_ok, len(named), vague_ok, len(vague)


def main() -> int:
    use_embeddings = "--embeddings" in sys.argv
    if use_embeddings:
        factory, model = gemini_meaning()
        results, label, name = run(factory), f"RapidFuzz + Gemini embeddings, {model}", "match-eval-embeddings.txt"
    else:
        results, label, name = run(), "RapidFuzz only", "match-eval.txt"
    text, first_ok, named, vague_ok, vague = report(results, label)
    out = ROOT / "docs" / "test-evidence" / "phase-4" / name
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text, encoding="utf-8")
    print(text)
    print(f"Saved to {out}")
    # "Done when": the right activity is first for most reports, and every vague one is low.
    return 0 if first_ok >= 0.8 * named and vague_ok == vague else 1


if __name__ == "__main__":
    sys.exit(main())
