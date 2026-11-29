"""Clone finished held-out segments for a second detector arm, on the volume.

Copies ``video.mp4`` and ``source_metadata.json`` from ``<id>`` to
``<id><suffix>`` inside the Modal volume (server side, nothing downloaded).
The arm then runs the full pipeline on the same video. Detect-only reuse of the
first arm's geometry is not possible: the pipeline deletes per-frame pointmaps
after detection unless ``vggt.keep_pointmaps`` is set, and the frozen configs
do not set it. VGGT is feed-forward, so the recomputed geometry matches up to
GPU numerics. Never deletes or overwrites: a clone that has its video is
skipped.

    uv run python scripts/heldout_clone_geometry.py --suffix _sam3 [--only <id>]
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

PLAN = Path("evaluation/annotations/heldout_windows_v2.json")
VOLUME = "aegis-poc-data"
ITEMS = ("video.mp4", "source_metadata.json")


def exists(volume, path: str) -> bool:
    try:
        volume.listdir(path)
        return True
    except Exception:  # noqa: BLE001 - not there
        return False


def file_exists(volume, path: str) -> bool:
    folder, name = path.rsplit("/", 1)
    try:
        return any(e.path.endswith("/" + name) for e in volume.listdir(folder))
    except Exception:  # noqa: BLE001 - folder missing
        return False


def clone(volume, name: str, target: str) -> None:
    """Copy every file under ITEMS, grouped by destination folder.

    The volume is a v1 Modal volume, which has no recursive copy, so files are
    listed recursively and copied in batches into their mirrored folders.
    """

    groups: dict[str, list[str]] = {}
    for item in ITEMS:
        if "." in item:
            groups.setdefault(target, []).append(f"{name}/{item}")
            continue
        for entry in volume.listdir(f"{name}/{item}", recursive=True):
            if entry.type.name != "FILE":
                continue
            rel = entry.path[len(name) + 1 :]
            folder = f"{target}/{rel.rsplit('/', 1)[0]}"
            groups.setdefault(folder, []).append(entry.path)
    for folder in groups:
        files = groups[folder]
        # A file-to-file copy creates the folder; batches then need it to exist.
        first, rest = files[0], files[1:]
        volume.copy_files([first], f"{folder}/{first.rsplit('/', 1)[-1]}")
        for i in range(0, len(rest), 200):
            volume.copy_files(rest[i : i + 200], folder)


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
        if file_exists(volume, f"{target}/video.mp4"):
            skipped += 1
            continue
        if not file_exists(volume, f"{name}/video.mp4"):
            waiting.append(name)
            continue
        clone(volume, name, target)
        done += 1
        print(f"cloned {name} -> {target}", flush=True)
    print(f"cloned {done}; already {skipped}; source video missing {len(waiting)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
