"""Clone finished held-out segments for a second detector arm, on the volume.

Copies ``frames/``, ``metadata.json``, ``source_metadata.json`` and
``outputs/geometry/`` from ``<id>`` to ``<id><suffix>`` inside the Modal
volume (server side, nothing downloaded). The arm then runs only the
``detect`` stage, so both detectors see identical frames and geometry and VGGT
is not paid twice. Never deletes or overwrites: a clone that already has
geometry is skipped.

    uv run python scripts/heldout_clone_geometry.py --suffix _sam3 [--only <id>]
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

PLAN = Path("evaluation/annotations/heldout_windows_v2.json")
VOLUME = "aegis-poc-data"
ITEMS = ("frames", "metadata.json", "source_metadata.json", "outputs/geometry")


def exists(volume, path: str) -> bool:
    try:
        volume.listdir(path)
        return True
    except Exception:  # noqa: BLE001 - not there
        return False


def main(argv: list[str] | None = None) -> int:
    import modal

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--suffix", required=True)
    parser.add_argument("--only", default=None, help="comma list of source ids")
    args = parser.parse_args(argv)
    if not args.suffix.startswith("_"):
        parser.error("suffix must start with _")

    volume = modal.Volume.from_name(VOLUME)
    plan = json.loads(PLAN.read_text(encoding="utf-8"))
    names = [s["dataset_id"] for w in plan["windows"] for s in w.get("segments", [])]
    if args.only:
        names = [n for n in names if n in set(args.only.split(","))]
    done, skipped, waiting = 0, 0, []
    for name in names:
        target = name + args.suffix
        if exists(volume, f"{target}/outputs/geometry"):
            skipped += 1
            continue
        if not exists(volume, f"{name}/outputs/geometry"):
            waiting.append(name)
            continue
        subprocess.run(
            ["uv", "run", "modal", "volume", "cp", "-r", VOLUME,
             f"{name}/frames", f"{target}/frames"],
            check=True,
        )
        for item in ("metadata.json", "source_metadata.json"):
            subprocess.run(
                ["uv", "run", "modal", "volume", "cp", VOLUME, f"{name}/{item}",
                 f"{target}/{item}"],
                check=True,
            )
        subprocess.run(
            ["uv", "run", "modal", "volume", "cp", "-r", VOLUME,
             f"{name}/outputs/geometry", f"{target}/outputs/geometry"],
            check=True,
        )
        done += 1
        print(f"cloned {name} -> {target}", flush=True)
    print(f"cloned {done}; already {skipped}; waiting on geometry {len(waiting)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
