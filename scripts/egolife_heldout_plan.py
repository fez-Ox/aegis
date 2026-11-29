"""Pick the held-out EgoLife windows by a fixed rule, before anyone sees them.

Rule (decided before inspecting any footage or caption content):

- wearers A2-A6 only; A1_JAKE is the development set and is excluded;
- days 3 and 6 for every wearer;
- a 30-minute window starting on the hour. 12:00 is preferred (same protocol
  as the A1_JAKE study); otherwise the hour closest to 12:00 that has a dense
  caption file *and* fills all six 5-minute segments (>= 3 clips each).

The output records every probe, so the choice is auditable:

    uv run python scripts/egolife_heldout_plan.py \
        --out evaluation/annotations/heldout_windows.json
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import httpx

from aegis.evaluation.egolife import (
    dataset_id,
    group_segments,
    parse_clip,
    select_window,
)

API = "https://huggingface.co/api/datasets/lmms-lab/EgoLife/tree/main"
WEARERS = ("A2_ALICE", "A3_TASHA", "A4_LUCIA", "A5_KATRINA", "A6_SHURE")


def caption_hours(client: httpx.Client, wearer: str, day: int) -> set[int]:
    response = client.get(f"{API}/EgoLifeCap/DenseCaption/{wearer}/DAY{day}")
    if not response.is_success:
        return set()
    hours = set()
    for item in response.json():
        stem = item["path"].rsplit("_", 1)[-1].split(".")[0]
        if stem.isdigit():
            hours.add(int(stem[:2]))
    return hours


def day_clips(client: httpx.Client, wearer: str, day: int) -> list:
    response = client.get(f"{API}/{wearer}/DAY{day}?recursive=true")
    response.raise_for_status()
    clips = []
    for item in response.json():
        if item.get("type") != "file":
            continue
        parsed = parse_clip(item["path"], int(item.get("size", 0)))
        if parsed is not None and parsed[0] == day:
            clips.append(parsed[1])
    return clips


def choose(
    client: httpx.Client, wearer: str, day: int, minutes: int, segment_minutes: int
) -> dict:
    captions = caption_hours(client, wearer, day)
    clips = day_clips(client, wearer, day)
    needed = minutes // segment_minutes
    probes = []
    for hour in sorted(range(8, 24), key=lambda h: (abs(h - 12), h)):
        start = f"{hour:02d}:00"
        groups = group_segments(
            select_window(clips, start, minutes), start, segment_minutes, min_clips=3
        )
        ok = hour in captions and len(groups) == needed
        probes.append(
            {"start": start, "captions": hour in captions, "segments": len(groups)}
        )
        if ok:
            return {
                "wearer": wearer,
                "day": day,
                "start": start,
                "segments": [
                    {
                        "dataset_id": dataset_id(day, index, wearer),
                        "clips": len(group),
                        "bytes": sum(clip.size_bytes for clip in group),
                    }
                    for index, group in enumerate(groups)
                ],
                "probes": probes,
            }
    return {"wearer": wearer, "day": day, "start": None, "probes": probes}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--days", default="3,6")
    parser.add_argument("--minutes", type=int, default=30)
    parser.add_argument("--segment-minutes", type=int, default=5)
    parser.add_argument(
        "--out", type=Path, default=Path("evaluation/annotations/heldout_windows.json")
    )
    args = parser.parse_args(argv)
    days = [int(day) for day in args.days.split(",")]

    windows = []
    with httpx.Client(follow_redirects=True, timeout=120) as client:
        for wearer in WEARERS:
            for day in days:
                window = choose(client, wearer, day, args.minutes, args.segment_minutes)
                windows.append(window)
                segs = window.get("segments", [])
                size = sum(seg["bytes"] for seg in segs) / 1e9
                print(
                    f"{wearer} DAY{day}: start={window['start']} "
                    f"segments={len(segs)} {size:.2f} GB"
                )

    payload = {
        "rule": (
            "wearers A2-A6, days "
            + args.days
            + f", {args.minutes}-min window on the hour closest to 12:00 with "
            "captions and all segments filled; chosen before inspecting content"
        ),
        "minutes": args.minutes,
        "segment_minutes": args.segment_minutes,
        "windows": windows,
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    total = sum(len(w.get("segments", [])) for w in windows)
    missing = [f"{w['wearer']} DAY{w['day']}" for w in windows if w["start"] is None]
    print(f"{total} segments -> {args.out}; unfilled: {missing or 'none'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
