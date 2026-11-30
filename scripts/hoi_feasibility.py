"""Step 2 gate: are 100DOH or EgoHOS better hand-contact evidence than today's rule?

Development data only (A1_JAKE). Three sub-commands:

    uv run python scripts/hoi_feasibility.py select   # pick + extract 100 frames
    uv run python scripts/hoi_feasibility.py score --labels <dir> --preds <dir>

``select`` stratifies frames by the weak caption kind from
``caption_interactions.py`` (wearer picks or holds, wearer puts down, someone
else handles, nothing handled), downloads the 30 s clip that holds each
moment and extracts the frame. A person then labels every frame on a page
(the frame-level ground truth); the caption kind is never used as ground
truth. Model inference lives in ``scripts/hoi_modal.py``.
"""

from __future__ import annotations

import argparse
import json
import random
import subprocess
import sys
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parent))
from egolife_fetch import download, list_day  # noqa: E402

ROOT = Path("outputs/evaluation/hoi")
EVENTS = ROOT / "caption_events.json"
FRAMES = ROOT / "frames"
CLIPS = Path("outputs/evaluation/hoi/clips")
WEARER = "A1_JAKE"
QUOTA = {"wearer_pick": 35, "wearer_put": 20, "other_hand": 25, "none": 20}


def stamp_seconds(stamp: str) -> int:
    return int(stamp[:2]) * 3600 + int(stamp[2:4]) * 60 + int(stamp[4:6])


def select(seed: int) -> int:
    events = json.loads(EVENTS.read_text(encoding="utf-8"))
    rng = random.Random(seed)
    chosen = []
    for kind, quota in QUOTA.items():
        pool = [e for e in events if e["kind"] == kind and e["end"] - e["start"] >= 1.0]
        by_day: dict[int, list] = {}
        for event in pool:
            by_day.setdefault(event["day"], []).append(event)
        # Round-robin over days so no single day dominates.
        for bucket in by_day.values():
            rng.shuffle(bucket)
        picked, days = [], sorted(by_day)
        while len(picked) < quota and any(by_day[d] for d in days):
            for day in days:
                if by_day[day] and len(picked) < quota:
                    candidate = by_day[day].pop()
                    # At least 20 s apart from frames already picked that day.
                    if all(abs(candidate["t"] - c["t"]) > 20 or c["day"] != day for c in chosen + picked):
                        picked.append(candidate)
        chosen += picked
    rng.shuffle(chosen)

    FRAMES.mkdir(parents=True, exist_ok=True)
    manifest, clips_by_day = [], {}
    with httpx.Client(follow_redirects=True, timeout=120) as client:
        for event in chosen:
            day = event["day"]
            if day not in clips_by_day:
                clips_by_day[day] = list_day(client, WEARER, day)
            clip = None
            for candidate in clips_by_day[day]:
                if stamp_seconds(candidate.stamp) <= event["t"]:
                    clip = candidate
            if clip is None or event["t"] - stamp_seconds(clip.stamp) > 40:
                continue
            path = download(client, clip, CLIPS)
            offset = event["t"] - stamp_seconds(clip.stamp)
            frame_id = f"f{len(manifest):03d}"
            out = FRAMES / f"{frame_id}.jpg"
            probe = subprocess.run(
                ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
                capture_output=True, text=True,
            )
            duration = float(probe.stdout.strip() or 0)
            if offset > duration - 0.3:
                continue  # the moment falls in the gap between two clips
            result = subprocess.run(
                ["ffmpeg", "-loglevel", "error", "-y", "-ss", f"{offset:.2f}", "-i", str(path),
                 "-frames:v", "1", "-q:v", "3", str(out)],
                check=False,
            )
            if result.returncode != 0 or not out.exists():
                continue
            manifest.append({"id": frame_id, "day": day, "t": event["t"], "clip": clip.path,
                             "offset": round(offset, 2), "caption_kind": event["kind"],
                             "caption": event["text"]})
            print(frame_id, event["kind"], event["text"], flush=True)
            if len(manifest) >= sum(QUOTA.values()):
                break
    (ROOT / "frames.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"{len(manifest)} frames -> {FRAMES}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("select")
    s.add_argument("--seed", type=int, default=20261130)
    args = parser.parse_args(argv)
    if args.cmd == "select":
        return select(args.seed)
    return 1


if __name__ == "__main__":
    sys.exit(main())
