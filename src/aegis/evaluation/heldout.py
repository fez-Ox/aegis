"""Metrics for the held-out EgoLife evaluation (docs/evaluation_plan.md, E1-E13).

Pure functions over per-question rows, so every number on the scoreboard can be
re-derived from the rows file and unit-tested. Ground truth comes from the
frozen caption banks; the rows hold what the real ``/api/v1/ask`` route and the
memory store returned.
"""

from __future__ import annotations

import math
import re
from collections.abc import Iterable, Sequence
from datetime import datetime
from typing import Any

from aegis.core.timeutil import parse_iso

# Failure taxonomy codes, docs/evaluation_plan.md section 6.
MISS_DET = "MISS_DET"
WRONG_ANCHOR = "WRONG_ANCHOR"
WRONG_ROOM = "WRONG_ROOM"
FALSE_FOUND = "FALSE_FOUND"
FALSE_NOT_FOUND = "FALSE_NOT_FOUND"
STALE_CONFIDENT = "STALE_CONFIDENT"
WITHHELD = "WITHHELD"  # memory had the right place but the answer abstained

STALE_AFTER_HOURS = 6.0  # AC-28: older sightings must be reported with their time
_TIME_WORDS = re.compile(
    r"(\d{1,2}:\d{2}|\bago\b|yesterday|\bday\b|\bdays\b|\bhours?\b|\bminutes?\b|"
    r"monday|tuesday|wednesday|thursday|friday|saturday|sunday)",
    re.IGNORECASE,
)


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float] | None:
    """95 % Wilson score interval for k successes out of n."""

    if n == 0:
        return None
    p = k / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return round(max(0.0, centre - half), 3), round(min(1.0, centre + half), 3)


def place_of(anchor_label: str | None) -> str:
    return (anchor_label or "").split("#")[0].strip().lower()


def place_hit(
    anchor_label: str | None,
    room_label: str | None,
    expect_place: Sequence[str] | None,
    expect_room: str | None,
) -> bool:
    """Same rule as egolife.score_query: an accepted noun inside the anchor's
    class name, and the exact room name when the bank expects a room."""

    if expect_place:
        place = place_of(anchor_label)
        if not place or not any(noun in place for noun in expect_place):
            return False
    if expect_room:
        return (room_label or "") == expect_room
    return bool(expect_place or expect_room)


def ranked_hits(
    candidates: Sequence[dict[str, Any]],
    expect_place: Sequence[str] | None,
    expect_room: str | None,
) -> list[bool]:
    return [
        place_hit(c.get("anchor_label"), c.get("room_label"), expect_place, expect_room)
        for c in candidates
    ]


def recall_at(hits: Sequence[bool], k: int) -> bool:
    return any(hits[:k])


def reciprocal_rank(hits: Sequence[bool]) -> float:
    for position, hit in enumerate(hits, start=1):
        if hit:
            return 1.0 / position
    return 0.0


def where_code(memory_hit: bool, memory_found: bool, answer: dict[str, Any], expect_room: str | None) -> str | None:
    """Failure code for a present object, None when the answer is right."""

    if answer.get("abstained"):
        if memory_hit:
            return WITHHELD
        return MISS_DET if not memory_found else FALSE_NOT_FOUND
    if answer.get("correct"):
        return None
    if expect_room and answer.get("room_label") != expect_room:
        return WRONG_ROOM
    return WRONG_ANCHOR


def within(answer_time: str | None, expect_time: str, tolerance_s: float) -> bool:
    if not answer_time:
        return False
    return abs((parse_iso(answer_time) - parse_iso(expect_time)).total_seconds()) <= tolerance_s


def between(answer_time: str | None, start: str, end: str) -> bool:
    """Post-hoc check: the answered time lies between placement and question."""

    if not answer_time:
        return False
    t = parse_iso(answer_time)
    return parse_iso(start) <= t <= parse_iso(end)


def reports_time(answer_text: str) -> bool:
    return bool(_TIME_WORDS.search(answer_text or ""))


def stale_confident(answer: dict[str, Any], asked_at: str) -> bool:
    """A direct answer from a sighting older than STALE_AFTER_HOURS that does
    not say when it was seen (AC-28)."""

    if answer.get("abstained") or not answer.get("last_seen_wallclock"):
        return False
    age_h = (
        parse_iso(asked_at) - parse_iso(answer["last_seen_wallclock"])
    ).total_seconds() / 3600
    return age_h > STALE_AFTER_HOURS and not reports_time(answer.get("answer", ""))


def abstention(rows: Iterable[dict[str, Any]]) -> dict[str, Any]:
    """E4 rates over where (present) and abstain (absent) rows from the API."""

    rows = list(rows)
    present = [r for r in rows if r["kind"] == "where"]
    absent = [r for r in rows if r["kind"] == "abstain"]
    abstained = [r for r in rows if r["abstained"]]
    direct_present = [r for r in present if not r["abstained"]]
    return {
        "abstention_precision": (sum(r["kind"] == "abstain" for r in abstained), len(abstained)),
        "abstention_recall": (sum(r["abstained"] for r in absent), len(absent)),
        "false_found": (sum(not r["abstained"] for r in absent), len(absent)),
        "false_not_found": (sum(r["abstained"] for r in present), len(present)),
        "false_confidence": (
            sum(not r["answer_correct"] for r in direct_present),
            len(direct_present),
        ),
    }


def ece(confidences: Sequence[float], correct: Sequence[bool], bins: int = 5) -> dict[str, Any]:
    """Expected calibration error with equal-width bins over [0, 1]."""

    pairs = [(float(c), bool(k)) for c, k in zip(confidences, correct, strict=True) if c is not None]
    if not pairs:
        return {"ece": None, "n": 0, "bins": []}
    table = []
    total = 0.0
    for b in range(bins):
        lo, hi = b / bins, (b + 1) / bins
        inside = [(c, k) for c, k in pairs if lo <= c < hi or (b == bins - 1 and c == 1.0)]
        if not inside:
            table.append({"lo": lo, "hi": hi, "n": 0, "confidence": None, "accuracy": None})
            continue
        conf = sum(c for c, _ in inside) / len(inside)
        acc = sum(k for _, k in inside) / len(inside)
        total += len(inside) / len(pairs) * abs(conf - acc)
        table.append({"lo": lo, "hi": hi, "n": len(inside), "confidence": round(conf, 3), "accuracy": round(acc, 3)})
    return {"ece": round(total, 4), "n": len(pairs), "bins": table}


def mcnemar_exact(b: int, c: int) -> float:
    """Two-sided exact McNemar p-value from the discordant pair counts."""

    n = b + c
    if n == 0:
        return 1.0
    k = min(b, c)
    tail = sum(math.comb(n, i) for i in range(k + 1)) / 2**n
    return min(1.0, 2 * tail)


def latency(samples_ms: Sequence[float]) -> dict[str, Any]:
    if not samples_ms:
        return {"n": 0}
    xs = sorted(samples_ms)
    n = len(xs)

    def pct(p: float) -> float:
        return round(xs[min(n - 1, max(0, math.ceil(p * n) - 1))], 1)

    mean = sum(xs) / n
    sd = math.sqrt(sum((x - mean) ** 2 for x in xs) / (n - 1)) if n > 1 else 0.0
    return {"n": n, "p50": pct(0.5), "p95": pct(0.95), "max": round(xs[-1], 1),
            "mean": round(mean, 1), "sd": round(sd, 1)}


def hours_between(start: str, end: str) -> float:
    a: datetime = parse_iso(start)
    b: datetime = parse_iso(end)
    return (b - a).total_seconds() / 3600
