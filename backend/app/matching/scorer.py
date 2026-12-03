"""Rank schedule activities for one extracted report item.

Scores are 0-100 ranking signals, not probabilities. Every match, whatever its
band, still goes to the planner for approval.

    name score      how close the reported activity is to the activity name (RapidFuzz)
    location score  fuzzy closeness of the location to the WBS path, plus whether key
                    facts agree (part, floor, pier, chainage, ...). A clash costs a lot.
    meaning score   optional: closeness of meaning from Gemini embeddings

Bands:  high >= 75  ->  suggested to the planner
        medium 50-74 ->  planner picks from the candidates
        low < 50     ->  ask the reporter to clarify, or the planner picks by hand
"""

from dataclasses import dataclass, field
from typing import Callable, Optional

from rapidfuzz import fuzz

from .text import Keys, clean, key_agreement, keys, words

HIGH = 75
MEDIUM = 50
TOP_N = 3
AMBIGUOUS_GAP = 5  # top two closer than this -> one band lower
SHORTLIST = 25  # how many activities get a meaning (embedding) score
UNKNOWN_LOCATION = 30  # location score used when the report gives no location


@dataclass
class ActivityDoc:
    """What the matcher needs to know about one schedule activity."""

    id: int
    activity_id: str
    name: str
    location: str  # WBS path, e.g. "Building A › Part 3 › First Floor"
    _name: list[str] = field(init=False, repr=False)
    _place: str = field(init=False, repr=False)
    _keys: Keys = field(init=False, repr=False)

    def __post_init__(self) -> None:
        self._name = words(self.name)
        self._place = clean(f"{self.location} {self.name}")
        self._keys = keys(f"{self.location} > {self.name}")

    @property
    def text(self) -> str:
        """Text used for the meaning (embedding) score."""
        return f"{self.name} at {self.location}"


@dataclass
class Candidate:
    activity: ActivityDoc
    score: float
    name_score: Optional[float]
    location_score: Optional[float]
    meaning_score: Optional[float] = None
    clashes: list[str] = field(default_factory=list)


@dataclass
class MatchResult:
    band: str  # high / medium / low
    reason: str
    method: str  # "fuzzy" or "fuzzy+meaning"
    candidates: list[Candidate]


def name_score(reported: str, activity: ActivityDoc, location_words: set[str] = frozenset()) -> float:
    a = clean(reported)
    # Place words inside an activity name ("Piling at Overpass 14") were already
    # compared as location, so leave them out here.
    b = " ".join(w for w in activity._name if w not in location_words) or " ".join(activity._name)
    if not a or not b:
        return 0.0
    # token_set rewards "slab" inside "Slab Works"; token_sort prefers the closer full name
    # ("Columns" over "Columns And Retaining Wall").
    return 0.7 * fuzz.token_set_ratio(a, b) + 0.3 * fuzz.token_sort_ratio(a, b)


def location_score(reported: str, activity: ActivityDoc) -> tuple[float, list[str]]:
    fuzzy = fuzz.token_set_ratio(clean(reported), activity._place)
    agreement, clashes = key_agreement(keys(reported), activity._keys)
    if agreement is None:
        return float(fuzzy), clashes
    return 0.4 * fuzzy + 0.6 * 100 * agreement, clashes


def _combine(n: Optional[float], loc: Optional[float], meaning: Optional[float]) -> float:
    loc_value = UNKNOWN_LOCATION if loc is None else loc
    if n is None:  # no activity named: rank by location only, can never be high or medium
        return 0.45 * loc_value
    if meaning is None:
        return 0.55 * n + 0.45 * loc_value
    return 0.45 * n + 0.35 * loc_value + 0.20 * meaning


def band_for(score: float) -> str:
    return "high" if score >= HIGH else "medium" if score >= MEDIUM else "low"


MeaningFn = Callable[[str, list[ActivityDoc]], Optional[list[float]]]


def match_item(
    location: Optional[str],
    activity: Optional[str],
    docs: list[ActivityDoc],
    meaning: Optional[MeaningFn] = None,
) -> MatchResult:
    location = (location or "").strip() or None
    activity = (activity or "").strip() or None
    if activity and not clean(activity):
        activity = None  # only filler words, e.g. "work"

    if not docs:
        return MatchResult("low", "This project has no activities.", "fuzzy", [])

    location_words = set(words(location))
    scored: list[Candidate] = []
    for d in docs:
        n = name_score(activity, d, location_words) if activity else None
        loc, clashes = location_score(location, d) if location else (None, [])
        scored.append(Candidate(d, _combine(n, loc, None), n, loc, None, clashes))
    scored.sort(key=lambda c: (-c.score, c.activity.activity_id))

    method = "fuzzy"
    if meaning and activity:
        shortlist = scored[:SHORTLIST]
        query = f"{activity} at {location}" if location else activity
        sims = meaning(query, [c.activity for c in shortlist])
        if sims:
            method = "fuzzy+meaning"
            for c, s in zip(shortlist, sims):
                c.meaning_score = s
                c.score = _combine(c.name_score, c.location_score, s)
            shortlist.sort(key=lambda c: (-c.score, c.activity.activity_id))
            scored = shortlist

    top = scored[:TOP_N]
    for c in top:
        c.score = round(c.score, 1)
        c.name_score = None if c.name_score is None else round(c.name_score, 1)
        c.location_score = None if c.location_score is None else round(c.location_score, 1)
        c.meaning_score = None if c.meaning_score is None else round(c.meaning_score, 1)

    best = top[0]
    band = band_for(best.score)
    if activity is None:
        return MatchResult("low", "No activity was named. Ask the supervisor what work this was.", method, top)

    reasons = []
    if location is None:
        reasons.append("no location was given")
    close = [c for c in top[1:] if best.score - c.score < AMBIGUOUS_GAP]
    if len(close) >= 2:
        # Three or more fit equally: there may be more beyond the top 3, so the
        # planner can't safely pick from this list. Ask for the exact place.
        band = "low"
        reasons.append("three or more activities fit equally well")
    elif close and band != "low":
        band = "medium" if band == "high" else "low"
        reasons.append("two activities fit about equally well")
    if best.clashes:
        reasons.append("location doesn't fully agree (" + ", ".join(best.clashes) + ")")

    if band == "high":
        text = "Clear match. Suggested to the planner for approval."
    elif band == "medium":
        text = "Likely, but the planner should pick from the candidates."
    else:
        text = "Not sure. Ask the supervisor to clarify, or the planner picks by hand."
    if reasons:
        text += " Why: " + "; ".join(reasons) + "."
    return MatchResult(band, text, method, top)
