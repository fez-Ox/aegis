"""Run the frozen held-out EgoLife set (A2-A6) through the pipeline and score it.

For every wearer, runs ``egolife_eval.py`` once per window against that
wearer's frozen bank. Wearers run in parallel (separate memory stores); a
wearer's windows run in day order so later days see earlier memory.

``--version``: ``v1`` = days 3, 6 (``heldout_windows.json``, banks in
``heldout/``); ``v2`` = days 2, 3, 5, 6 (``heldout_windows_v2.json``, banks in
``heldout_v2/``). v1 outputs are never overwritten by v2.

``--arm``: ``yoloe`` runs ``config/egolife.yaml``; ``sam3`` runs the
pre-registered ``config/heldout_sam3.yaml``, both end to end, the SAM3 arm on
the same videos cloned with ``heldout_clone_geometry.py`` (``<id>_sam3``).

    uv run python scripts/run_heldout.py                                 # plan only
    uv run python scripts/run_heldout.py --execute --days 2,5            # YOLOE, GPU
    uv run python scripts/run_heldout.py --execute --arm sam3            # SAM3, GPU
    uv run python scripts/run_heldout.py --replay [--arm sam3]           # CPU
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

VERSIONS = {
    "v1": {
        "plan": Path("evaluation/annotations/heldout_windows.json"),
        "banks": Path("evaluation/annotations/heldout"),
        "out": Path("outputs/evaluation/heldout"),
        "home": "heldout",
    },
    "v2": {
        "plan": Path("evaluation/annotations/heldout_windows_v2.json"),
        "banks": Path("evaluation/annotations/heldout_v2"),
        "out": Path("outputs/evaluation/heldout_v2"),
        "home": "heldout_v2",
    },
}
ARMS = {
    "yoloe": {"config": "config/egolife.yaml", "suffix": "", "stage": "full"},
    "sam3": {"config": "config/heldout_sam3.yaml", "suffix": "_sam3", "stage": "full"},
}


def arm_suffix(arm: str) -> str:
    return ARMS[arm]["suffix"]


def out_dir(args: argparse.Namespace) -> Path:
    base = VERSIONS[args.version]["out"]
    return base if args.version == "v1" else base / args.arm


def home_id(wearer: str, args: argparse.Namespace) -> str:
    return f"{VERSIONS[args.version]['home']}_{wearer.lower()}{arm_suffix(args.arm)}"


def snapshot(home: str, day: int) -> None:
    """Freeze the replay store as it stands after this window.

    HomeStore.states_as_of filters state runs by start time only, so a run that
    began earlier and continued on a later day reports that later sighting:
    an "as of" view of a store holding later days can see the future. Scoring
    each window against the store as it was then avoids that.
    """

    root = Path("outputs/_homes")
    shutil.copytree(root / f"{home}_replay", root / f"{home}_replay_d{day}", dirs_exist_ok=True)


def commands(window: dict, args: argparse.Namespace) -> list[str]:
    wearer, day = window["wearer"], window["day"]
    arm = ARMS[args.arm]
    command = [
        sys.executable,
        "scripts/egolife_eval.py",
        "--config-path",
        arm["config"],
        "--participant",
        wearer,
        "--days",
        str(day),
        "--start",
        window["start"],
        "--minutes",
        "30",
        "--home-id",
        home_id(wearer, args),
        "--bank",
        str(VERSIONS[args.version]["banks"] / f"{wearer}.json"),
        "--out",
        str(out_dir(args) / f"{wearer}_d{day}"),
    ]
    if arm["suffix"]:
        command += ["--dataset-suffix", arm["suffix"]]
    if args.execute:
        command += ["--execute", "--no-upload", "--skip-existing", "--stage", arm["stage"]]
        if args.cleanup:
            command.append("--cleanup")
    elif args.replay:
        command.append("--replay")
    return command


def run_wearer(wearer: str, windows: list[dict], args: argparse.Namespace) -> str:
    log = out_dir(args) / f"{wearer}.log"
    log.parent.mkdir(parents=True, exist_ok=True)
    with log.open("a", encoding="utf-8") as handle:
        ordered = sorted(windows, key=lambda item: item["day"])
        for position, window in enumerate(ordered):
            command = commands(window, args)
            if args.replay and position > 0:
                command.append("--keep-store")  # later days see earlier memory
            handle.write("$ " + " ".join(command) + "\n")
            handle.flush()
            result = subprocess.run(command, stdout=handle, stderr=subprocess.STDOUT)
            if result.returncode != 0:
                return f"{wearer}: FAILED on DAY{window['day']} (see {log})"
            if args.replay:
                snapshot(home_id(wearer, args), window["day"])
    return f"{wearer}: ok"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--execute", action="store_true", help="run on Modal GPU")
    mode.add_argument("--replay", action="store_true", help="re-ingest stored graphs")
    parser.add_argument("--version", choices=sorted(VERSIONS), default="v2")
    parser.add_argument("--arm", choices=sorted(ARMS), default="yoloe")
    parser.add_argument("--wearers", default=None, help="comma list, default all")
    parser.add_argument("--days", default=None, help="comma list of days, default all")
    parser.add_argument(
        "--cleanup",
        action="store_true",
        help="delete extracted frames from the volume (off: they feed room labelling)",
    )
    args = parser.parse_args(argv)
    if args.version == "v1" and args.arm != "yoloe":
        parser.error("v1 was YOLOE only")

    plan = json.loads(VERSIONS[args.version]["plan"].read_text(encoding="utf-8"))
    by_wearer: dict[str, list[dict]] = {}
    for window in plan["windows"]:
        if window["start"] is None:
            continue
        if args.days and str(window["day"]) not in args.days.split(","):
            continue
        by_wearer.setdefault(window["wearer"], []).append(window)
    if args.wearers:
        keep = set(args.wearers.split(","))
        by_wearer = {k: v for k, v in by_wearer.items() if k in keep}

    if not (args.execute or args.replay):
        for wearer, windows in by_wearer.items():
            for window in windows:
                print(" ".join(commands(window, args)))
        print("Plan only. Add --execute to run on Modal.")
        return 0

    with ThreadPoolExecutor(max_workers=max(1, len(by_wearer))) as pool:
        results = list(
            pool.map(lambda item: run_wearer(item[0], item[1], args), by_wearer.items())
        )
    for line in results:
        print(line)
    return 1 if any("FAILED" in line for line in results) else 0


if __name__ == "__main__":
    sys.exit(main())
