"""Run a held-out arm's GPU stages entirely inside Modal, so the laptop can go offline.

One ``run_segments_remote`` call per wearer (in parallel) walks that wearer's
segments in day order: preprocess -> VGGT -> detection, skipping any segment
whose scene graph is already on the volume. Started detached, the app keeps
running if this machine disconnects or sleeps. Afterwards, pull the graphs and
build the memory stores locally exactly as before:

    uv run modal run --detach scripts/heldout_remote.py --arm sam3
    uv run python scripts/heldout_fetch_graphs.py --suffix _sam3
    uv run python scripts/run_heldout.py --replay --arm sam3

No secret is sent with the call; the Modal functions read ``aegis-secrets``.
"""

from __future__ import annotations

import json
from pathlib import Path

from aegis.core.config import config_to_dict, load_config
from aegis.remote.modal_app import app, run_segments_remote

ARMS = {"yoloe": ("config/egolife.yaml", ""), "sam3": ("config/heldout_sam3.yaml", "_sam3")}
PLAN = Path("evaluation/annotations/heldout_windows_v2.json")


def segments_by_wearer(suffix: str, wearers: set[str], days: set[int]) -> dict[str, list[str]]:
    plan = json.loads(PLAN.read_text(encoding="utf-8"))
    out: dict[str, list[str]] = {}
    for window in sorted(plan["windows"], key=lambda w: (w["wearer"], w["day"])):
        if wearers and window["wearer"] not in wearers:
            continue
        if days and window["day"] not in days:
            continue
        out.setdefault(window["wearer"], []).extend(
            seg["dataset_id"] + suffix for seg in window["segments"]
        )
    return out


@app.local_entrypoint()
def main(arm: str = "sam3", wearers: str = "", days: str = "", dry_run: bool = False) -> None:
    config_path, suffix = ARMS[arm]
    config = config_to_dict(load_config(config_path))
    config.pop("hf_token", None)
    plan = segments_by_wearer(
        suffix,
        {w for w in wearers.split(",") if w},
        {int(d) for d in days.split(",") if d},
    )
    for wearer, ids in plan.items():
        print(f"{wearer}: {len(ids)} segments, {ids[0]} .. {ids[-1]}")
    if dry_run:
        return
    calls = {wearer: run_segments_remote.spawn(ids, config) for wearer, ids in plan.items()}
    for wearer, call in calls.items():
        print(f"{wearer}: spawned {call.object_id}", flush=True)
    for wearer, call in calls.items():
        results = call.get()
        counts: dict[str, int] = {}
        for row in results:
            key = row["status"].split(":")[0]
            counts[key] = counts.get(key, 0) + 1
        print(f"{wearer}: {counts}", flush=True)
        for row in results:
            if row["status"].startswith("failed"):
                print(f"  {row}", flush=True)
