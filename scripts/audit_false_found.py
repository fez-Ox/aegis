"""Export every held-out v2 FALSE_FOUND answer for a blind human audit.

A "not seen" question is built from "the item is never mentioned in that
window's caption hour" (heldout_build_bank.py). Captions are not inventories,
so some "false found" answers may be right. This exports, for both arms, the
frame the answer's memory state came from, with the object's box drawn, and
shuffles the items with the arm hidden. A person labels each one; the labels
correct the ground truth for both arms equally (nothing is tuned).

    uv run python scripts/audit_false_found.py            # export
    -> evaluation/reports/heldout_v2/audit/{items.json,key.json,img/*.jpg}

The key (item id -> arm, wearer, question) is written separately and is not
shown on the labelling page.
"""

from __future__ import annotations

import argparse
import json
import os
import random
import subprocess
import sys
import tempfile
from pathlib import Path

from fastapi.testclient import TestClient
from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parent))
import heldout_score as hs  # noqa: E402  (reuses home(), ask(), where_text())

from aegis.memory.homes import get_store  # noqa: E402
from aegis.remote.api import app  # noqa: E402

ROWS = Path("outputs/evaluation/heldout_v2")
OUT = Path("evaluation/reports/heldout_v2/audit")
VOLUME = "aegis-poc-data"
V2_PROFILE = "shahmeeramir"


def cited_run(store, instance_id: int, asked_at: str) -> dict | None:
    row = store.one(
        "SELECT * FROM state_run WHERE instance_id = ? AND start_at <= ? ORDER BY end_at DESC LIMIT 1",
        (instance_id, asked_at),
    )
    return dict(row) if row is not None else None


def graph_run(session_id: str, run: dict, canonical: str) -> dict | None:
    """The scene-graph run behind a store run.

    The store extends a run when later graph runs of the same instance
    continue it, so end times can differ; several objects can also start a
    run on the same keyframe. Match on the object's category, the relation
    and the start time; break ties by end time, then fall back to the
    category's run with the nearest start inside the store run.
    """

    path = Path("outputs") / session_id / "objects" / "r4d_scene_graph.json"
    if not path.exists():
        return None
    graph = json.loads(path.read_text(encoding="utf-8"))
    canon = {s["instance_id"]: s["canonical"] for s in graph["latest_states"]}
    same = [r for r in graph["state_runs"]
            if canon.get(r["instance_id"]) == canonical and r["relation"] == run["relation"]]
    exact = [r for r in same if r["start_wallclock"] == run["start_at"]]
    if len(exact) > 1:
        exact = [r for r in exact if r["end_wallclock"] == run["end_at"]] or exact[:1]
    if exact:
        return exact[0]
    inside = [r for r in same if run["start_at"] <= r["start_wallclock"] <= run["end_at"]]
    return min(inside, key=lambda r: r["start_wallclock"]) if inside else None


def fetch_frame(session_id: str, frame: int, dest: Path) -> bool:
    remote = f"/{session_id}/frames/frame_{frame:06d}.png"
    # v2 frames live on the original workspace, whatever the default profile is.
    env = {**os.environ, "MODAL_PROFILE": V2_PROFILE}
    result = subprocess.run(
        ["modal", "volume", "get", "--force", VOLUME, remote, str(dest)],
        capture_output=True, text=True, env=env,
    )
    return result.returncode == 0 and dest.exists()


def render(frame_png: Path, box: list[float], out: Path) -> None:
    image = Image.open(frame_png).convert("RGB")
    draw = ImageDraw.Draw(image)
    draw.rectangle(box, outline=(255, 40, 40), width=6)
    image.thumbnail((900, 900))
    image.save(out, quality=88)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--seed", type=int, default=20261130)
    args = parser.parse_args(argv)

    (OUT / "img").mkdir(parents=True, exist_ok=True)
    client = TestClient(app)
    items, key, missing = [], {}, []
    banks = {}
    for arm in ("yoloe", "sam3"):
        rows = json.loads((ROWS / arm / "rows.json").read_text(encoding="utf-8"))
        for row in rows:
            if row["kind"] != "abstain" or row.get("code") != "FALSE_FOUND":
                continue
            wearer = row["wearer"]
            bank = banks.setdefault(wearer, json.loads((hs.BANKS / f"{wearer}.json").read_text(encoding="utf-8")))
            q = next(q for q in bank["queries"] if q["id"] == row["id"])
            home_id = hs.home(wearer, arm, q["asked_day"])
            answer, _ = hs.ask(client, hs.where_text(q["item"]), home_id, q["asked_at"])
            evidence = (answer.get("evidence") or [{}])[0]
            observation = str(evidence.get("observation_id") or "")
            entry = {"arm": arm, "wearer": wearer, "question": row["id"], "item": row["item"],
                     "answer": answer["answer"], "observation": observation}
            if answer.get("abstained") or not observation.startswith("state:"):
                missing.append({**entry, "why": "answer no longer cites a state"})
                continue
            store = get_store(home_id)
            instance_id = int(observation.split(":")[1])
            run = cited_run(store, instance_id, q["asked_at"])
            canonical = store.one("SELECT canonical FROM instance WHERE instance_id = ?", (instance_id,))[0]
            source = graph_run(run["session_id"], run, canonical) if run else None
            if source is None:
                missing.append({**entry, "why": "cited run not found in scene graph"})
                continue
            item_id = f"{len(items):03d}"
            with tempfile.TemporaryDirectory() as tmp:
                png = Path(tmp) / "f.png"
                if not fetch_frame(run["session_id"], int(source["best_frame"]), png):
                    missing.append({**entry, "why": "frame not on volume"})
                    continue
                render(png, source["best_bbox_2d"], OUT / "img" / f"{item_id}.jpg")
            items.append({"id": item_id, "item": row["item"], "image": f"img/{item_id}.jpg",
                          "detector_label": source["instance_label"]})
            key[item_id] = {**entry, "session": run["session_id"], "frame": source["best_frame"],
                            "relation": run["relation"], "observed_at": run["end_at"]}
            print(item_id, arm, row["item"], "->", source["instance_label"], flush=True)

    # Shuffle so arm order cannot be read from ids; re-number after shuffling.
    random.Random(args.seed).shuffle(items)
    renamed, new_key = [], {}
    for index, item in enumerate(items):
        new_id = f"{index:03d}"
        old = OUT / item["image"]
        target = OUT / "img" / f"q{new_id}.jpg"
        old.rename(target)
        new_key[new_id] = key[item["id"]]
        renamed.append({**item, "id": new_id, "image": f"img/q{new_id}.jpg"})
    (OUT / "items.json").write_text(json.dumps(renamed, indent=1) + "\n", encoding="utf-8")
    (OUT / "key.json").write_text(json.dumps({"key": new_key, "missing": missing}, indent=1) + "\n", encoding="utf-8")
    print(f"{len(renamed)} items exported, {len(missing)} missing")
    return 0


if __name__ == "__main__":
    sys.exit(main())
