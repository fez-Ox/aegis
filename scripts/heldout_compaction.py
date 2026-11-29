"""E5: does compacting old days into summaries lose the answers? (SC3, AC-07/08/23)

For each wearer's final replay store, ask "where is my X?" for every object
the bank places, with the object's most recent caption placement as ground
truth. Then compact a copy of the store with every day eligible
(hot_days = important_hot_days = 1, the minimum, with "now" two days after the
last window) and ask again. Reports memory accuracy
(the store's own best state) and answer accuracy (the real ask route) before
and after, the point drop, bytes before and after, and the compaction report.
The original store is never modified.

    uv run python scripts/heldout_compaction.py --arm yoloe
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from datetime import timedelta
from pathlib import Path

from fastapi.testclient import TestClient

from aegis.core.config import RetentionConfig, load_config
from aegis.core.timeutil import parse_iso
from aegis.evaluation import heldout as h
from aegis.evaluation.egolife import find_state
from aegis.memory.compaction import compact
from aegis.memory.homes import get_store
from aegis.remote.api import app

ROOT = Path("outputs/_homes")
ARMS = {"yoloe": ("config/egolife.yaml", ""), "sam3": ("config/heldout_sam3.yaml", "_sam3")}


def latest_placements(bank: dict) -> dict[str, dict]:
    """Per item, the most recent placement question across all windows."""

    latest: dict[str, dict] = {}
    for q in bank["queries"]:
        if q.get("kind") != "where":
            continue
        if q["item"] not in latest or q["observed_at"] > latest[q["item"]]["observed_at"]:
            latest[q["item"]] = q
    return latest


def size(path: Path) -> int:
    return sum(p.stat().st_size for p in path.rglob("*") if p.is_file())


def score(client: TestClient, home: str, questions: dict[str, dict], asked_at: str, vocab) -> list[dict]:
    store = get_store(home)
    states = store.latest_states()
    rows = []
    for item, q in questions.items():
        entry = vocab.resolve_query(item)
        state = find_state(states, item, entry.id if entry else None)
        answer = client.get(
            "/api/v1/ask", params={"text": f"where is my {item}?", "home_id": home, "as_of": asked_at}
        ).json()
        rows.append({
            "item": item,
            "memory_correct": bool(state) and h.place_hit(
                state.get("anchor_label"), state.get("room_label"), q.get("expect_place"), q.get("expect_room")),
            "answer_correct": (not answer["abstained"]) and h.place_hit(
                answer.get("anchor_label"), answer.get("room_label"), q.get("expect_place"), q.get("expect_room")),
        })
    return rows


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--arm", choices=sorted(ARMS), default="yoloe")
    parser.add_argument("--banks", type=Path, default=Path("evaluation/annotations/heldout_v2"))
    parser.add_argument("--home-prefix", default="heldout_v2")
    parser.add_argument("--out", type=Path, default=Path("outputs/evaluation/heldout_v2"))
    args = parser.parse_args(argv)
    vocab = load_config(ARMS[args.arm][0]).vocab()
    client = TestClient(app)

    before_rows, after_rows, report = [], [], {}
    bytes_before = bytes_after = 0
    for bank_path in sorted(args.banks.glob("A*.json")):
        bank = json.loads(bank_path.read_text(encoding="utf-8"))
        wearer = bank["wearer"]
        for q in bank["queries"]:
            q.setdefault("kind", "where" if q["expect_present"] else "abstain")
        questions = latest_placements(bank)
        home = f"{args.home_prefix}_{wearer.lower()}{ARMS[args.arm][1]}_replay"
        asked_at = max(q["asked_at"] for q in bank["queries"])
        copy = f"{home}_compacted"
        shutil.rmtree(ROOT / copy, ignore_errors=True)
        shutil.copytree(ROOT / home, ROOT / copy)
        before_rows += score(client, copy, questions, asked_at, vocab)
        bytes_before += size(ROOT / copy)
        result = compact(
            get_store(copy),
            now=parse_iso(asked_at) + timedelta(days=2),
            config=RetentionConfig(hot_days=1, important_hot_days=1, timezone="UTC"),
        )
        report[wearer] = {
            "days_compacted": result.days_compacted, "days_failed": result.days_failed,
            "runs_deleted": result.runs_deleted, "summaries_written": result.summaries_written,
        }
        after_rows += score(client, copy, questions, asked_at, vocab)
        bytes_after += size(ROOT / copy)

    def kn(rows: list[dict], key: str) -> tuple[int, int]:
        return sum(r[key] for r in rows), len(rows)

    summary = {
        "arm": args.arm,
        "memory_before": kn(before_rows, "memory_correct"),
        "memory_after": kn(after_rows, "memory_correct"),
        "answer_before": kn(before_rows, "answer_correct"),
        "answer_after": kn(after_rows, "answer_correct"),
        "bytes_before": bytes_before,
        "bytes_after": bytes_after,
        "per_wearer": report,
    }
    for key in ("memory", "answer"):
        b, n = summary[f"{key}_before"]
        a, _ = summary[f"{key}_after"]
        summary[f"{key}_drop_points"] = round(100 * (b - a) / n, 1) if n else None
    out = args.out / args.arm
    out.mkdir(parents=True, exist_ok=True)
    (out / "compaction.json").write_text(json.dumps(summary, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in summary.items() if k != "per_wearer"}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
