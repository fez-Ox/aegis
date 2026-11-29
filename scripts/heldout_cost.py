"""Measured GPU time and cost of the held-out run, read from the Modal volume.

``egolife_eval.py`` prices segments from a local ``benchmark_stats.json`` that
a ``--no-upload`` run never downloads, so its report shows $0. This reads each
segment's stats straight from the volume instead. The figure covers GPU stage
time only; Modal also bills container start-up and model loading, so treat it
as a lower bound; the estimate applies an assumed ×1.5 for that overhead.

    uv run python scripts/heldout_cost.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

PLAN = Path("evaluation/annotations/heldout_windows_v2.json")
GPU_STAGES = {"vggt", "detect_and_lift"}
L4_USD_PER_HOUR = 0.80
OVERHEAD = 1.5


def main(argv: list[str] | None = None) -> int:
    import argparse

    import modal

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--suffix", default="", help="detector arm suffix, e.g. _sam3")
    parser.add_argument("--plan", type=Path, default=PLAN)
    args = parser.parse_args(argv)

    volume = modal.Volume.from_name("aegis-poc-data")
    plan = json.loads(args.plan.read_text(encoding="utf-8"))
    done, gpu_seconds, stage_totals = 0, 0.0, {}
    names = [
        s["dataset_id"] + args.suffix for w in plan["windows"] for s in w.get("segments", [])
    ]
    for name in names:
        try:
            raw = b"".join(volume.read_file(f"{name}/outputs/benchmark_stats.json"))
        except Exception:  # noqa: BLE001 - segment not finished yet
            continue
        stages = json.loads(raw).get("stages", {})
        done += 1
        for stage, info in stages.items():
            seconds = float(info.get("elapsed_seconds", 0.0))
            stage_totals[stage] = stage_totals.get(stage, 0.0) + seconds
            if stage in GPU_STAGES:
                gpu_seconds += seconds
    gpu_hours = gpu_seconds / 3600
    floor = gpu_hours * L4_USD_PER_HOUR
    per_segment = floor / done if done else 0.0
    report = {
        "segments_done": done,
        "segments_total": len(names),
        "gpu_hours": round(gpu_hours, 3),
        "usd_gpu_floor": round(floor, 2),
        "usd_estimate_with_overhead": round(floor * OVERHEAD, 2),
        "usd_projected_total": round(per_segment * len(names) * OVERHEAD, 2),
        "stage_hours": {k: round(v / 3600, 3) for k, v in stage_totals.items()},
    }
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
