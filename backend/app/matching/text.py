"""Text clean-up for matching: same words for the same thing, and "key" location facts.

Site reports and P6 schedules name things differently ("piling" vs "Piles Work",
"1st floor" vs "First Floor"). We bring both sides to one vocabulary before comparing.
"""

import re
from dataclasses import dataclass

# Words that say nothing about which activity is meant.
STOPWORDS = {
    "a", "an", "the", "of", "for", "and", "at", "in", "on", "to", "till", "upto", "up",
    "work", "works", "working", "job", "including", "incl", "with", "is", "are", "ka", "ki",
    "ke", "ko", "me", "mein", "pe", "par", "wala", "wali", "activity", "activities", "area",
}

# Different words for the same thing -> one word. Keys are matched after lowercasing.
SYNONYMS = {
    "piles": "pile", "piling": "pile", "piled": "pile",
    "columns": "column", "coloumn": "column", "coloumns": "column",
    "beams": "beam", "footings": "footing", "foundations": "foundation",
    "slabs": "slab", "walls": "wall", "girders": "girder", "piers": "pier",
    "excavation": "excavate", "excavating": "excavate", "digging": "excavate", "khudai": "excavate",
    "backfilling": "backfill", "back-fill": "backfill",
    "casting": "concrete", "cast": "concrete", "concreting": "concrete", "conceting": "concrete",
    "pouring": "concrete", "pour": "concrete", "dhalai": "concrete",
    "shuttering": "formwork", "rebar": "reinforcement", "sariya": "reinforcement",
    "pcc": "pc", "rcc": "rc", "insulating": "insulation", "waterproofing": "insulation",
    "retaining": "retain", "plastering": "plaster", "painting": "paint",
}

PHRASES = [  # multi-word replacements, applied before splitting into words
    (r"\bp\.\s?c\.?\b", "pc"), (r"\br\.\s?c\.?\b", "rc"),
    (r"\bplain cement concrete\b", "pc"), (r"\breinforced cement concrete\b", "rc"),
    (r"\breinforced concrete\b", "rc"), (r"\bslab on grade\b", "sog"),
    (r"\bhollow[- ]core\b", "hollowcore"),
]


def words(text: str | None) -> list[str]:
    """Lowercase words, synonyms merged, filler words dropped."""
    if not text:
        return []
    t = text.lower()
    for pattern, repl in PHRASES:
        t = re.sub(pattern, repl, t)
    out = []
    for w in re.findall(r"[a-z0-9]+(?:\+[0-9]+)?", t):
        w = SYNONYMS.get(w, w)
        if w not in STOPWORDS:
            out.append(w)
    return out


def clean(text: str | None) -> str:
    return " ".join(words(text))


# ---------------------------------------------------------------- key location facts

ORDINALS = {"first": 1, "1st": 1, "second": 2, "2nd": 2, "third": 3, "3rd": 3, "fourth": 4, "4th": 4}
NUMBER_WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "ek": 1, "do": 2, "teen": 3, "char": 4}


def _num(s: str) -> int | None:
    s = s.lower()
    if s.isdigit():
        return int(s)
    return ORDINALS.get(s) or NUMBER_WORDS.get(s)


@dataclass
class Keys:
    """Facts that must agree for two locations to be the same place."""

    values: dict[str, str]
    chainage: tuple[int, int] | None = None  # metres; a point is (x, x)


def _chainage(text: str) -> tuple[int, int] | None:
    found = [int(a) * 1000 + int(b) for a, b in re.findall(r"(\d{1,3})\s*\+\s*(\d{3})\b", text)]
    if not found:
        return None
    return (min(found), max(found))


def keys(text: str | None) -> Keys:
    t = (text or "").lower().replace("@", " ")
    v: dict[str, str] = {}

    # Floors. Basements first, so "first basement floor" is not read as "first floor".
    m = re.search(r"\b(first|1st|second|2nd|third|3rd)\s+basement\b|\bbasement\s*(?:floor\s*)?(\d)\b|\bb([1-3])\b", t)
    if m:
        n = _num(m.group(1)) if m.group(1) else int(m.group(2) or m.group(3))
        v["floor"] = f"B{n}"
    elif re.search(r"\bground\s*floor\b|\bgf\b|\bground\b", t):
        v["floor"] = "GF"
    elif re.search(r"\broof\b|\bterrace\b|\bchhat\b", t):
        v["floor"] = "ROOF"
    else:
        m = re.search(r"\b(first|1st|second|2nd|third|3rd|fourth|4th)\s+floor\b|\bfloor\s*(\d)\b|\bf([1-9])\b", t)
        if m:
            n = _num(m.group(1)) if m.group(1) else int(m.group(2) or m.group(3))
            v["floor"] = f"F{n}"

    for kind in ("part", "zone", "block", "tower", "wing", "sector", "phase"):
        m = re.search(rf"\b{kind}\s*[-#]?\s*(\d+|[a-z]\b|one|two|three|four|five)", t)
        if m:
            val = m.group(1)
            v[kind] = str(_num(val) or val)
    m = re.search(r"\b(?:building|bldg)\s*[-#]?\s*([a-z0-9])\b", t)
    if m:
        v["building"] = m.group(1)

    # Structures on roads and bridges.
    for kind, pattern in (
        ("pier", r"\bpier\s*(?:no\.?\s*)?p?\s*0*(\d+)"),
        ("abutment", r"\babutment(?:\s+walls?)?\s*a?\s*0*(\d+)"),
        ("overpass", r"\boverpass\s*(?:no\.?\s*)?0*(\d+)"),
        ("interchange", r"\binterchange\s*(?:no\.?\s*)?0*(\d+)"),
        ("wadi", r"\bwadi\s*bridge\s*(?:no\.?\s*)?0*(\d+)"),
        ("span", r"\bspan\s*0*(\d+)"),
    ):
        m = re.search(pattern, t)
        if m:
            v[kind] = m.group(1)
    t2 = re.sub(r"\b(east|west|north|south)\s*-?\s*bound\b", lambda m: m.group(1)[0] + "b", t)
    m = re.search(r"\b(eb|wb|nb|sb)\b", t2)
    if m:
        v["direction"] = m.group(1)
    m = re.search(r"\b(lhs|rhs)\b|\b(left|right)\s+hand\s+side\b", t)
    if m:
        v["side"] = m.group(1) or ("lhs" if m.group(2) == "left" else "rhs")

    m = re.search(r"\blevel\s*\(?\s*([+-]?\d+(?:\.\d+)?)|\(\s*([+-]\d+(?:\.\d+)?)\s*\)", t)
    if m:
        v["level"] = str(float(m.group(1) or m.group(2)))

    return Keys(v, _chainage(t))


def key_agreement(report: Keys, activity: Keys) -> tuple[float | None, list[str]]:
    """How well the report's key facts agree with the activity's (0..1), and any clashes.

    Each fact the report gives counts once: same value = 1, different value = 0,
    activity silent about it = 0.5 (can't tell). None if the report gives no key facts.
    """
    scores: list[float] = []
    clashes: list[str] = []
    for kind, value in report.values.items():
        if kind not in activity.values:
            scores.append(0.5)
        elif activity.values[kind] == value:
            scores.append(1.0)
        else:
            scores.append(0.0)
            clashes.append(f"{kind} {value} vs {activity.values[kind]}")
    if report.chainage:
        if activity.chainage is None:
            scores.append(0.5)
        else:
            lo, hi = activity.chainage
            point = report.chainage[0]
            if lo - 100 <= point <= hi + 100:
                scores.append(1.0)
            else:
                scores.append(0.0)
                clashes.append("chainage")
    if not scores:
        return None, []
    return sum(scores) / len(scores), clashes
