"""Run the frozen held-out EgoLife set (A2-A6) through the pipeline and score it.

Reads ``evaluation/annotations/heldout_windows.json`` and, for every wearer,
runs ``egolife_eval.py`` once per window against that wearer's frozen bank in
``evaluation/annotations/heldout/``. Wearers run in parallel (separate memory
stores); a wearer's windows run in day order so day 6 sees day 3's memory.

The videos must already be in the Modal volume (``egolife_fetch.py --modal``).

    uv run python scripts/run_heldout.py              # plan only
    uv run python scripts/run_heldout.py --execute    # GPU, ~$5
    uv run python scripts/run_heldout.py --replay     # CPU, from stored graphs
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

PLAN = Path("evaluation/annotations/heldout_windows.json")
BANKS = Path("evaluation/annotations/heldout")
OUT = Path("outputs/evaluation/heldout")


def home_id(wearer: str) -> str:
    return f"heldout_{wearer.lower()}"


def commands(window: dict, args: argparse.Namespace) -> list[str]:
    wearer, day = window["wearer"], window["day"]
    command = [
        sys.executable,
        "scripts/egolife_eval.py",
        "--participant",
        wearer,
        "--days",
        str(day),
        "--start",
        window["start"],
        "--minutes",
        "30",
        "--home-id",
        home_id(wearer),
        "--bank",
        str(BANKS / f"{wearer}.json"),
        "--out",
        str(OUT / f"{wearer}_d{day}"),
    ]
    if args.execute:
        command += ["--execute", "--no-upload", "--skip-existing"]
        if args.cleanup:
            command.append("--cleanup")
    elif args.replay:
        command.append("--replay")
    return command


def run_wearer(wearer: str, windows: list[dict], args: argparse.Namespace) -> str:
    log = OUT / f"{wearer}.log"
    log.parent.mkdir(parents=True, exist_ok=True)
    with log.open("a", encoding="utf-8") as handle:
        ordered = sorted(windows, key=lambda item: item["day"])
        for position, window in enumerate(ordered):
            command = commands(window, args)
            if args.replay and position > 0:
                command.append("--keep-store")  # day 6 sees day 3's memory
            handle.write("$ " + " ".join(command) + "\n")
            handle.flush()
            result = subprocess.run(command, stdout=handle, stderr=subprocess.STDOUT)
            if result.returncode != 0:
                return f"{wearer}: FAILED on DAY{window['day']} (see {log})"
    return f"{wearer}: ok"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--execute", action="store_true", help="run on Modal GPU")
    mode.add_argument("--replay", action="store_true", help="re-ingest stored graphs")
    parser.add_argument("--wearers", default=None, help="comma list, default all")
    parser.add_argument("--days", default=None, help="comma list of days, default all")
    parser.add_argument(
        "--cleanup",
        action="store_true",
        help="delete extracted frames from the volume (off: they feed room labelling)",
    )
    args = parser.parse_args(argv)

    plan = json.loads(PLAN.read_text(encoding="utf-8"))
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

    with ThreadPoolExecutor(max_workers=len(by_wearer)) as pool:
        results = list(
            pool.map(lambda item: run_wearer(item[0], item[1], args), by_wearer.items())
        )
    for line in results:
        print(line)
    return 1 if any("FAILED" in line for line in results) else 0


if __name__ == "__main__":
    sys.exit(main())
