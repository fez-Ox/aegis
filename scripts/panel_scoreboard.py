"""One scoreboard for the panel: every headline metric, its k/n, a 95 % Wilson
interval, the target and pass/fail.

Section A is computed here from the held-out A2-A6 run
(``outputs/evaluation/heldout/<wearer>_d<day>/report.json``).
Section B lists the development-set benchmarks. A row is "reproduced" only when
its bench JSON exists in ``outputs/evaluation``; otherwise the value is quoted
from its report and marked as not reproduced on this machine.

    uv run python scripts/panel_scoreboard.py --out outputs/evaluation/scoreboard.json
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import sys
from pathlib import Path
from typing import Any

HELDOUT = Path("outputs/evaluation/heldout")
BANKS = Path("evaluation/annotations/heldout")


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float] | None:
    if n == 0:
        return None
    p = k / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return round(max(0.0, centre - half), 3), round(min(1.0, centre + half), 3)


def verdict(k: int, n: int, target: float | None) -> str:
    if n == 0:
        return "NOT RUN"
    if target is None:
        return "reported"
    low, high = wilson(k, n)
    if low >= target:
        return "PASS"
    if high < target:
        return "FAIL"
    return "PASS (point)" if k / n >= target else "FAIL (point)"


def where_correct(row: dict[str, Any]) -> bool:
    checks = [row.get("present_ok")]
    checks += [row[key] for key in ("place_ok", "room_ok") if row.get(key) is not None]
    return all(bool(value) for value in checks)


def heldout_rows() -> tuple[list[dict[str, Any]], dict[str, Any]]:
    expected = {}
    for bank in sorted(BANKS.glob("*.json")):
        payload = json.loads(bank.read_text(encoding="utf-8"))
        for query in payload["queries"]:
            expected[(payload["wearer"], query["id"])] = query
    scored: list[dict[str, Any]] = []
    missing_windows = []
    for report in sorted(HELDOUT.glob("*_d*/report.json")):
        wearer = report.parent.name.rsplit("_d", 1)[0]
        payload = json.loads(report.read_text(encoding="utf-8"))
        for day in payload.get("days", []):
            for row in (day.get("scores") or {}).get("detail", []):
                query = expected.get((wearer, row["id"]))
                if query is None:
                    continue
                scored.append({**row, "wearer": wearer, "query": query})
    seen = {(row["wearer"], row["id"]) for row in scored}
    unscored = [f"{w}:{q}" for (w, q) in expected if (w, q) not in seen]
    if unscored:
        missing_windows = unscored
    return scored, {"expected": len(expected), "unscored": missing_windows}


def metric(name, k, n, target, source, reproduced=True, note=""):
    return {
        "metric": name,
        "k": k,
        "n": n,
        "value": round(k / n, 3) if n else None,
        "ci95": wilson(k, n),
        "target": target,
        "verdict": verdict(k, n, target),
        "source": source,
        "reproduced": reproduced,
        "note": note,
    }


def section_a() -> tuple[list[dict[str, Any]], dict[str, Any]]:
    rows, coverage = heldout_rows()
    where = [r for r in rows if r["query"]["expect_present"]]
    absent = [r for r in rows if not r["query"]["expect_present"]]
    src = "scripts/run_heldout.py -> outputs/evaluation/heldout"
    out = [
        metric(
            "Held-out 'where' accuracy (present + right place/room)",
            sum(where_correct(r) for r in where),
            len(where),
            0.70,
            src,
            note="SC1 target 70 %; ground truth from EgoLife captions",
        ),
        metric(
            "Held-out object remembered at all (presence recall)",
            sum(bool(r.get("present_ok")) for r in where),
            len(where),
            None,
            src,
        ),
        metric(
            "Held-out honest 'not seen' on never-mentioned objects",
            sum(bool(r.get("present_ok")) for r in absent),
            len(absent),
            None,
            src,
            note="caption absence is not proof of visual absence",
        ),
    ]
    per_wearer = {}
    for wearer in sorted({r["wearer"] for r in where}):
        mine = [r for r in where if r["wearer"] == wearer]
        per_wearer[wearer] = f"{sum(where_correct(r) for r in mine)}/{len(mine)}"
    coverage["where_by_wearer"] = per_wearer
    return out, coverage


# Development-set numbers as reported by their committed benches. They become
# "reproduced" only when the bench JSON is present on this machine.
DEV = [
    (
        "Detection F1 (SAM3, 10 hand-labelled frames, 5 videos)",
        None,
        None,
        0.80,
        "docs/detection_benchmark.md",
        "detection_bench.json",
        "0.721 reported; n is frames/boxes, see report",
    ),
    (
        "Room segmentation accuracy (7 datasets)",
        None,
        None,
        0.90,
        "docs/backbone_decision_matrix.md",
        "room_bench.json",
        "0.920 reported",
    ),
    (
        "Room-change F1 (7 datasets)",
        None,
        None,
        0.70,
        "docs/backbone_decision_matrix.md",
        "room_bench.json",
        "0.714 reported",
    ),
    (
        "Room typing accuracy (7 datasets)",
        4,
        7,
        0.90,
        "docs/backbone_decision_matrix.md",
        "room_bench.json",
        "0.571 reported; tuned and measured on the same datasets",
    ),
    (
        "Withhold F1, confidence calibration (EgoLife JAKE)",
        None,
        None,
        None,
        "docs/confidence_calibration_report.md",
        "confidence_bench.json",
        "0.938 reported",
    ),
    (
        "Temporal: time correct, T4 oracle",
        6,
        6,
        0.60,
        "docs/temporal_report.md",
        "temporal_bench.json",
        "n=6 is too small to clear the bar with confidence",
    ),
    (
        "Evidence coverage on non-abstaining answers",
        None,
        None,
        1.0,
        "docs/evidence_coverage_report.md",
        "evidence_bench.json",
        "100 % reported across six datasets",
    ),
]


def section_b() -> list[dict[str, Any]]:
    rows = []
    for name, k, n, target, doc, bench, note in DEV:
        present = (Path("outputs/evaluation") / bench).exists()
        row = metric(name, k or 0, n or 0, target, doc, reproduced=present, note=note)
        if n is None:
            row["verdict"] = "see report"
        rows.append(row)
    return rows


def to_markdown(board: dict[str, Any]) -> str:
    lines = ["# Aegis panel scoreboard", ""]
    for title, key in (
        ("A. Held-out set (A2-A6, reproduced here)", "heldout"),
        ("B. Development benchmarks", "development"),
    ):
        lines += [
            f"## {title}",
            "",
            "| Metric | k/n | Value | 95% CI | Target | Verdict | Reproduced |",
            "|---|---|---|---|---|---|---|",
        ]
        for row in board[key]:
            ci = f"{row['ci95'][0]:.2f}–{row['ci95'][1]:.2f}" if row["ci95"] else "—"
            value = "—" if row["value"] is None else f"{row['value']:.3f}"
            kn = f"{row['k']}/{row['n']}" if row["n"] else "—"
            target = "—" if row["target"] is None else f"{row['target']:.2f}"
            rep = "yes" if row["reproduced"] else "no"
            lines.append(
                f"| {row['metric']} | {kn} | {value} | {ci} | {target} | "
                f"{row['verdict']} | {rep} |"
            )
        lines.append("")
    lines += ["## Coverage", "", "```", json.dumps(board["coverage"], indent=2), "```"]
    return "\n".join(lines) + "\n"


def write_csvs(board: dict[str, Any], folder: Path) -> None:
    """Flat files for the panel page: one row per metric, one per query."""

    with (folder / "scoreboard_metrics.csv").open("w", newline="", encoding="utf-8") as fh:
        out = csv.writer(fh)
        out.writerow(
            ["section", "metric", "k", "n", "value", "ci_low", "ci_high", "target",
             "verdict", "reproduced", "source", "note"]
        )
        for section, key in (("Held-out", "heldout"), ("Development", "development")):
            for row in board[key]:
                ci = row["ci95"] or (None, None)
                out.writerow(
                    [section, row["metric"], row["k"] if row["n"] else "",
                     row["n"] or "", row["value"] if row["value"] is not None else "",
                     ci[0] if ci[0] is not None else "", ci[1] if ci[1] is not None else "",
                     row["target"] if row["target"] is not None else "", row["verdict"],
                     "yes" if row["reproduced"] else "no", row["source"], row["note"]]
                )
    rows, _ = heldout_rows()
    with (folder / "heldout_queries.csv").open("w", newline="", encoding="utf-8") as fh:
        out = csv.writer(fh)
        out.writerow(
            ["wearer", "day", "id", "item", "kind", "expected", "found", "answer_anchor",
             "answer_room", "correct", "caption"]
        )
        for r in sorted(rows, key=lambda r: (r["wearer"], r["asked_day"], r["id"])):
            q = r["query"]
            present = q["expect_present"]
            expected = (
                " / ".join(q.get("expect_place") or []) or q.get("expect_room") or ""
                if present
                else "not seen"
            )
            correct = where_correct(r) if present else bool(r.get("present_ok"))
            out.writerow(
                [r["wearer"], r["asked_day"], r["id"], r["item"],
                 "where" if present else "abstain", expected,
                 "yes" if r.get("found") else "no", r.get("anchor") or "",
                 r.get("room") or "", "yes" if correct else "no",
                 (q.get("note") or "").split(" (DAY")[0]]
            )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--out", type=Path, default=Path("outputs/evaluation/scoreboard.json")
    )
    args = parser.parse_args(argv)
    heldout, coverage = section_a()
    board = {"heldout": heldout, "development": section_b(), "coverage": coverage}
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(board, indent=2) + "\n", encoding="utf-8")
    args.out.with_suffix(".md").write_text(to_markdown(board), encoding="utf-8")
    write_csvs(board, args.out.parent)
    print(to_markdown(board))
    return 0


if __name__ == "__main__":
    sys.exit(main())
