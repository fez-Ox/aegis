"""Score a replayed held-out v2 arm against its frozen banks (E1-E4, E6, E11, E13).

Every question goes through the real ``/api/v1/ask`` route with ``as_of`` set
to the moment it is asked, so "answer accuracy" is what the app would say,
abstentions included. Alongside it, "memory accuracy" scores the store itself
the way v1 did (``egolife.find_state`` + ``score_query``), and the production
ranker gives Recall@3 and MRR. Writes per-question rows and a summary:

    uv run python scripts/heldout_score.py --arm yoloe
    -> outputs/evaluation/heldout_v2/yoloe/{rows.csv,rows.json,summary.json}
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
import time
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

from aegis.core.config import load_config
from aegis.evaluation import heldout as h
from aegis.evaluation.egolife import Query, find_state, score_query
from aegis.memory.homes import get_store
from aegis.memory.reasoning import rank_candidates
from aegis.memory.store import resolve_store_root
from aegis.remote.api import app

BANKS = Path("evaluation/annotations/heldout_v2")
WINDOWS = Path("evaluation/annotations/heldout_windows_v2.json")
OUT = Path("outputs/evaluation/heldout_v2")
ARMS = {"yoloe": ("config/egolife.yaml", ""), "sam3": ("config/heldout_sam3.yaml", "_sam3")}
V1_DAYS = {3, 6}


V1 = {"flag": False}


def home(wearer: str, arm: str, day: int | None = None) -> str:
    """The replay store, or its snapshot right after ``day``'s window.

    Questions are scored against the snapshot of their own day, never a store
    holding later days (see run_heldout.snapshot).
    """

    base = f"heldout_{wearer.lower()}" if V1["flag"] else f"heldout_v2_{wearer.lower()}{ARMS[arm][1]}"
    return f"{base}_replay" + (f"_d{day}" if day is not None else "")


def ask(client: TestClient, text: str, home_id: str, as_of: str) -> tuple[dict[str, Any], float]:
    t0 = time.perf_counter()
    response = client.get("/api/v1/ask", params={"text": text, "home_id": home_id, "as_of": as_of})
    ms = (time.perf_counter() - t0) * 1000
    response.raise_for_status()
    return response.json(), ms


def where_text(item: str) -> str:
    plural = item.endswith("s") and item not in {"glasses"}
    return f"where {'are' if plural or item == 'glasses' else 'is'} my {item}?"


def score_wearer(client: TestClient, wearer: str, arm: str, vocab: Any) -> tuple[list[dict], list[float]]:
    if V1["flag"]:
        bank = json.loads((Path("evaluation/annotations/heldout") / f"{wearer}.json").read_text(encoding="utf-8"))
        for q in bank["queries"]:
            q["kind"] = "where" if q["expect_present"] else "abstain"
        bank["extra"] = []
    else:
        bank = json.loads((BANKS / f"{wearer}.json").read_text(encoding="utf-8"))
    rows, timings = [], []
    for q in bank["queries"]:
        home_id = home(wearer, arm, q["asked_day"])
        store = get_store(home_id)
        answer, ms = ask(client, where_text(q["item"]), home_id, q["asked_at"])
        timings.append(ms)
        states = store.states_as_of(q["asked_at"])
        query = Query(**{k: v for k, v in q.items() if k in Query.__dataclass_fields__})
        entry = vocab.resolve_query(q["item"])
        memory = score_query(query, find_state(states, q["item"], entry.id if entry else None))
        ranking = rank_candidates(states, entry.id if entry else q["item"], mode="full")
        hits = h.ranked_hits(ranking["candidates"], q.get("expect_place"), q.get("expect_room"))
        present = q["expect_present"]
        memory_hit = bool(memory["present_ok"]) and all(
            memory.get(k) is not False for k in ("place_ok", "room_ok")
        ) if present else False
        answer_hit = (not answer["abstained"]) and h.place_hit(
            answer.get("anchor_label"), answer.get("room_label"), q.get("expect_place"), q.get("expect_room")
        )
        row = {
            "wearer": wearer, "day": q["asked_day"], "id": q["id"], "kind": q["kind"],
            "item": q["item"], "v1": q["asked_day"] in V1_DAYS,
            "expected": " / ".join(q.get("expect_place") or []) or q.get("expect_room") or "not seen",
            "memory_found": bool(memory["found"]), "memory_correct": memory_hit if present else bool(memory["present_ok"]),
            "abstained": bool(answer["abstained"]), "abstain_reason": answer.get("abstain_reason"),
            "answer": answer["answer"], "anchor_label": answer.get("anchor_label"),
            "room_label": answer.get("room_label"), "confidence": answer.get("confidence"),
            "answer_correct": answer_hit if present else bool(answer["abstained"]),
            "recall_at_3": h.recall_at(hits, 3) if present else None,
            "rr": h.reciprocal_rank(hits) if present else None,
            "evidence": len(answer.get("evidence") or []),
            "evidence_near_caption": (
                any(h.within(e.get("observed_at"), q["observed_at"], 60) for e in answer.get("evidence") or [])
                if present and not answer["abstained"] and q.get("observed_at") else None
            ),
            "latency_ms": round(ms, 1),
        }
        row["code"] = (
            h.where_code(memory_hit, row["memory_found"], {**answer, "correct": answer_hit}, q.get("expect_room"))
            if present else (None if answer["abstained"] else h.FALSE_FOUND)
        )
        rows.append(row)
    for q in bank["extra"]:
        home_id = home(wearer, arm, q["asked_day"])
        store = get_store(home_id)
        if q["kind"] == "when":
            answer, ms = ask(client, f"when did I last see my {q['item']}?", home_id, q["asked_at"])
            rows.append({
                "wearer": wearer, "day": q["asked_day"], "id": q["id"], "kind": "when", "item": q["item"],
                "v1": q["asked_day"] in V1_DAYS, "expected": q["expect_time"],
                "abstained": bool(answer["abstained"]), "answer": answer["answer"],
                "answer_time": answer.get("last_seen_wallclock"),
                "answer_correct": h.within(answer.get("last_seen_wallclock"), q["expect_time"], q["tolerance_s"]),
                "between_placement_and_question": h.between(
                    answer.get("last_seen_wallclock"), q["expect_time"], q["asked_at"]
                ),
                "latency_ms": round(ms, 1),
            })
        else:
            answer, ms = ask(client, where_text(q["item"]), home_id, q["asked_at"])
            rows.append({
                "wearer": wearer, "day": q["asked_day"], "id": q["id"], "kind": "stale", "item": q["item"],
                "v1": False, "expected": " / ".join(q.get("expect_place") or []) or q.get("expect_room"),
                "remembered": find_state(store.states_as_of(q["asked_at"]), q["item"]) is not None,
                "abstained": bool(answer["abstained"]), "answer": answer["answer"],
                "answer_time": answer.get("last_seen_wallclock"),
                "stale_confident": h.stale_confident(answer, q["asked_at"]),
                "answer_correct": (not answer["abstained"]) and h.place_hit(
                    answer.get("anchor_label"), answer.get("room_label"), q.get("expect_place"), q.get("expect_room")),
                "latency_ms": round(ms, 1),
            })
        timings.append(ms)
    return rows, timings


def store_bytes(home_id: str) -> int:
    root = Path(resolve_store_root(None)) / home_id
    return sum(p.stat().st_size for p in root.rglob("*") if p.is_file())


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--arm", choices=sorted(ARMS), default="yoloe")
    parser.add_argument("--v1", action="store_true", help="regression: v1 banks on v1 stores")
    args = parser.parse_args(argv)
    V1["flag"] = args.v1
    vocab = load_config(ARMS[args.arm][0]).vocab()
    client = TestClient(app)
    windows = json.loads(WINDOWS.read_text(encoding="utf-8"))["windows"]
    wearers = sorted({w["wearer"] for w in windows})

    client.get("/api/v1/ask", params={"text": "where is my mug?", "home_id": home(wearers[0], args.arm)})
    rows: list[dict] = []
    timings: list[float] = []
    leaks, sessions, nbytes = 0, 0, 0
    for wearer in wearers:
        r, t = score_wearer(client, wearer, args.arm, vocab)
        rows += r
        timings += t
        store = get_store(home(wearer, args.arm))
        prefix = f"egolife_{wearer.lower()}_"
        for s in store.sessions():
            sessions += 1
            leaks += not str(s["session_id"]).startswith(prefix)
        nbytes += store_bytes(home(wearer, args.arm))

    def kn(pred: Any, subset: list[dict]) -> tuple[int, int]:
        return sum(1 for r in subset if pred(r)), len(subset)

    def block(subset: list[dict]) -> dict[str, Any]:
        where = [r for r in subset if r["kind"] == "where"]
        absent = [r for r in subset if r["kind"] == "abstain"]
        when = [r for r in subset if r["kind"] == "when"]
        stale = [r for r in subset if r["kind"] == "stale"]
        direct = [r for r in where if not r["abstained"]]
        answered = [r for r in where + absent if not r["abstained"]]
        out = {
            "E1_answer_accuracy": kn(lambda r: r["answer_correct"], where),
            "E1_memory_accuracy": kn(lambda r: r["memory_correct"], where),
            "E1_recall_at_3": kn(lambda r: r["recall_at_3"], where),
            "E1_mrr": round(sum(r["rr"] for r in where) / len(where), 4) if where else None,
            "E1_memory_found": kn(lambda r: r["memory_found"], where),
            "E2_when_within_2min": kn(lambda r: r["answer_correct"], when),
            "E2_when_between_posthoc": kn(lambda r: r["between_placement_and_question"], when),
            "E3_evidence_coverage": kn(lambda r: r.get("evidence", 0) > 0, answered),
            "E3_evidence_near_caption": kn(lambda r: r["evidence_near_caption"], [r for r in direct if r.get("evidence_near_caption") is not None]),
            "E4_not_seen_correct": kn(lambda r: r["answer_correct"], absent),
            "E4_stale_confident": kn(lambda r: r["stale_confident"], stale),
            "E10_persistence_1day": kn(lambda r: r["remembered"], stale),
            "E10_stale_place_correct": kn(lambda r: r["answer_correct"], stale),
            "taxonomy": {},
            **h.abstention(where + absent),
            "E4_ece": h.ece([r["confidence"] for r in direct], [r["answer_correct"] for r in direct]),
        }
        for r in where + absent:
            if r.get("code"):
                out["taxonomy"][r["code"]] = out["taxonomy"].get(r["code"], 0) + 1
        return out

    capture_hours = sessions * 5 / 60
    summary = {
        "arm": args.arm,
        "all": block(rows),
        "v1_days": block([r for r in rows if r["v1"]]),
        "new_days": block([r for r in rows if not r["v1"]]),
        "E6_server_latency_ms": h.latency(timings),
        "E11_leakage": (leaks, sessions),
        "E13_store_bytes_per_capture_hour": round(nbytes / capture_hours) if capture_hours else None,
        "sessions": sessions,
    }
    out = Path("outputs/evaluation/heldout_v1_rescore") if args.v1 else OUT / args.arm
    out.mkdir(parents=True, exist_ok=True)
    (out / "rows.json").write_text(json.dumps(rows, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    (out / "summary.json").write_text(json.dumps(summary, indent=1) + "\n", encoding="utf-8")
    keys = sorted({k for r in rows for k in r})
    with (out / "rows.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=keys)
        w.writeheader()
        w.writerows(rows)
    print(json.dumps({k: summary["all"][k] for k in ("E1_answer_accuracy", "E1_memory_accuracy", "E1_recall_at_3", "E4_not_seen_correct")}))
    print("latency", summary["E6_server_latency_ms"], "leakage", summary["E11_leakage"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
