"""Pull each finished held-out segment's scene graph and evidence crops locally.

``run_pipeline.py`` keeps artifacts on the Modal volume unless ``--download``
is passed, so a GPU run leaves ``outputs/<id>/objects/`` empty on the laptop.
Scoring (``egolife_eval.py --replay``) needs only the scene graph and its
evidence crops (~0.3 MB per segment), not the timeline or 3D dumps.

    uv run python scripts/heldout_fetch_graphs.py
"""

from __future__ import annotations

import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

PLAN = Path("evaluation/annotations/heldout_windows_v2.json")


def main(argv: list[str] | None = None) -> int:
    import argparse

    import modal

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--suffix", default="", help="detector arm suffix, e.g. _sam3")
    parser.add_argument("--plan", type=Path, default=PLAN)
    args = parser.parse_args(argv)

    volume = modal.Volume.from_name("aegis-poc-data")
    plan = json.loads(args.plan.read_text(encoding="utf-8"))
    names = [
        s["dataset_id"] + args.suffix for w in plan["windows"] for s in w.get("segments", [])
    ]
    fetched, have, pending = 0, 0, []
    for name in names:
        local = Path("outputs") / name / "objects"
        graph = local / "r4d_scene_graph.json"
        if graph.exists():
            have += 1
            continue
        remote = f"{name}/outputs/objects"
        try:
            data = b"".join(volume.read_file(f"{remote}/r4d_scene_graph.json"))
        except Exception:  # noqa: BLE001 - segment not finished yet
            pending.append(name)
            continue
        (local / "evidence").mkdir(parents=True, exist_ok=True)
        try:
            crops = volume.listdir(f"{remote}/evidence")
        except Exception:  # noqa: BLE001 - a segment may have no evidence
            crops = []
        def save(entry, local=local) -> None:
            target = local / "evidence" / Path(entry.path).name
            target.write_bytes(b"".join(volume.read_file(entry.path)))

        # Crops are ~1 KB each; the cost is round-trip latency, so fetch them
        # concurrently.
        with ThreadPoolExecutor(max_workers=16) as pool:
            list(pool.map(save, crops))
        # Write the graph last so its presence means the segment is complete.
        graph.write_bytes(data)
        fetched += 1
        print(f"graph {name} (+{len(crops)} crops)", flush=True)
    print(f"fetched {fetched}; {have + fetched}/{len(names)} local; pending {len(pending)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
