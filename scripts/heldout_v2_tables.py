"""Turn a scored held-out v2 arm into the evaluation plan's metric table.

Reads ``outputs/evaluation/heldout_v2/<arm>/{summary,compaction}.json`` and
writes ``evaluation/reports/heldout_v2/<arm>/metrics.csv`` (one row per metric:
E-id, k/n, value, 95 % Wilson CI, target, PASS/FAIL/reported/NOT RUN) plus
copies of the per-question rows and the raw summaries, so every number is
reproducible from committed files.

    uv run python scripts/heldout_v2_tables.py --arm yoloe
"""

from __future__ import annotations

import argparse
import csv
import json
import shutil
import sys
from pathlib import Path

from aegis.evaluation.heldout import wilson

SRC = Path("outputs/evaluation/heldout_v2")
DST = Path("evaluation/reports/heldout_v2")

# (E-id, label, summary key, target, higher_is_better)
ROWS = [
    ("E1", "'Where' answer accuracy (what the app says)", "E1_answer_accuracy", 0.70, True),
    ("E1", "'Where' memory accuracy (store's best state, v1 metric)", "E1_memory_accuracy", 0.70, True),
    ("E1", "Recall@3 (production ranker)", "E1_recall_at_3", None, True),
    ("E1", "Object present in memory at all", "E1_memory_found", None, True),
    ("E2", "'When' within 2 min of the placement caption (pre-registered)", "E2_when_within_2min", 0.60, True),
    ("E2", "'When' between placement and question (post hoc)", "E2_when_between_posthoc", None, True),
    ("E3", "Evidence attached to every non-abstaining answer", "E3_evidence_coverage", 1.0, True),
    ("E3", "Cited evidence within 60 s of the placement caption", "E3_evidence_near_caption", None, True),
    ("E4", "Correct 'not seen' (abstention recall)", "abstention_recall", 0.80, True),
    ("E4", "Abstention precision", "abstention_precision", None, True),
    ("E4", "False-found rate", "false_found", 0.05, False),
    ("E4", "False-not-found rate", "false_not_found", None, False),
    ("E4", "False-confidence rate (wrong direct answers)", "false_confidence", None, False),
    ("E4", "Stale-confident answers (old sighting shown as current)", "E4_stale_confident", 0.0, False),
    ("E10", "Persistence: still remembered one day later", "E10_persistence_1day", None, True),
    ("E10", "Stale question: right place one day later", "E10_stale_place_correct", None, True),
]


def verdict(k: int, n: int, target: float | None, higher: bool) -> str:
    if n == 0:
        return "NOT RUN"
    if target is None:
        return "reported"
    rate = k / n
    if higher:
        return "PASS" if rate >= target else "FAIL"
    return "PASS" if rate <= target else "FAIL"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--arm", default="yoloe")
    args = parser.parse_args(argv)
    src, dst = SRC / args.arm, DST / args.arm
    dst.mkdir(parents=True, exist_ok=True)
    summary = json.loads((src / "summary.json").read_text(encoding="utf-8"))
    comp_path = src / "compaction.json"
    comp = json.loads(comp_path.read_text(encoding="utf-8")) if comp_path.exists() else None

    out = []
    for subset in ("all", "v1_days", "new_days"):
        block = summary[subset]
        for eid, label, key, target, higher in ROWS:
            k, n = block[key]
            ci = wilson(k, n)
            out.append({
                "subset": subset, "eval": eid, "metric": label, "k": k, "n": n,
                "value": round(k / n, 3) if n else "", "ci_low": ci[0] if ci else "",
                "ci_high": ci[1] if ci else "", "target": "" if target is None else target,
                "verdict": verdict(k, n, target, higher),
            })
        out.append({"subset": subset, "eval": "E1", "metric": "Mean reciprocal rank", "k": "", "n": block["E1_recall_at_3"][1],
                    "value": block["E1_mrr"], "ci_low": "", "ci_high": "", "target": "", "verdict": "reported"})
        e = block["E4_ece"]
        out.append({"subset": subset, "eval": "E4", "metric": "Expected calibration error (direct answers)", "k": "", "n": e["n"],
                    "value": e["ece"] if e["ece"] is not None else "", "ci_low": "", "ci_high": "", "target": "",
                    "verdict": "reported" if e["n"] else "NOT RUN"})
    lat = summary["E6_server_latency_ms"]
    out.append({"subset": "all", "eval": "E6", "metric": "Server latency p95, ms (ask route, in-process)", "k": "", "n": lat["n"],
                "value": lat["p95"], "ci_low": "", "ci_high": "", "target": 500,
                "verdict": "PASS" if lat["p95"] < 500 else "FAIL"})
    leaks, sessions = summary["E11_leakage"]
    out.append({"subset": "all", "eval": "E11", "metric": "Sessions leaked into another wearer's memory", "k": leaks, "n": sessions,
                "value": round(leaks / sessions, 3) if sessions else "", "ci_low": "", "ci_high": "", "target": 0.0,
                "verdict": "PASS" if leaks == 0 else "FAIL"})
    out.append({"subset": "all", "eval": "E13", "metric": "Store bytes per hour of capture", "k": "", "n": summary["sessions"],
                "value": summary["E13_store_bytes_per_capture_hour"], "ci_low": "", "ci_high": "", "target": "", "verdict": "reported"})
    if comp:
        for key, label in (("memory", "memory accuracy"), ("answer", "answer accuracy")):
            b, n = comp[f"{key}_before"]
            a, _ = comp[f"{key}_after"]
            out.append({"subset": "all", "eval": "E5", "metric": f"Compaction drop in {label} (points; {b}/{n} -> {a}/{n})",
                        "k": "", "n": n, "value": comp[f"{key}_drop_points"], "ci_low": "", "ci_high": "",
                        "target": 15, "verdict": "PASS" if comp[f"{key}_drop_points"] <= 15 else "FAIL"})
    for eid, label in (("E7", "Room segmentation / change F1 / correct room"), ("E8", "Detection P/R/F1 on boxes"),
                       ("E3", "Human review of cited evidence"), ("E6", "End-to-end latency on the phone"),
                       ("E9", "Controlled room geometry"), ("E12", "Live reliability and soak"),
                       ("E14", "Speech input"), ("E15", "Security and privacy"), ("E16", "Usability (SUS)"),
                       ("E19", "MemPal comparison")):
        out.append({"subset": "all", "eval": eid, "metric": label, "k": "", "n": "", "value": "", "ci_low": "",
                    "ci_high": "", "target": "", "verdict": "NOT RUN (needs a human or hardware)"})

    with (dst / "metrics.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(out[0]))
        w.writeheader()
        w.writerows(out)
    for name in ("summary.json", "rows.csv", "compaction.json"):
        if (src / name).exists():
            shutil.copy(src / name, dst / name)
    print(f"{len(out)} metric rows -> {dst / 'metrics.csv'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
