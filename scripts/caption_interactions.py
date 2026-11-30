"""Mine hand-object interaction candidates from EgoLife dense captions (dev only).

EgoLife DenseCaption SRTs are Chinese, one short line per event. A frozen verb
list sorts each line into a candidate kind:

- ``wearer_pick``  the wearer ("我") picks up / holds something
- ``wearer_put``   the wearer puts something down
- ``other_hand``   someone else handles something (no "我" in the line)
- ``unclear_subject`` handling, but no subject named (often the wearer)
- ``none``         no handling verb (walking, talking, looking)

These are **weak** labels, used only to choose which frames a person labels
(and as candidate events). They are never ground truth on their own. Only the
development wearer (A1_JAKE) is mined; held-out wearers are refused.

    uv run python scripts/caption_interactions.py --days 1-7
    -> outputs/evaluation/hoi/caption_events.json
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

import httpx

API = "https://huggingface.co/api/datasets/lmms-lab/EgoLife/tree/main"
RESOLVE = "https://huggingface.co/datasets/lmms-lab/EgoLife/resolve/main"
DEV_WEARER = "A1_JAKE"
CACHE = Path("outputs/evaluation/hoi/captions")
OUT = Path("outputs/evaluation/hoi/caption_events.json")

# Frozen 2026-11-30. Order matters: put verbs are checked before pick verbs
# ("拿起…放到" is a put that ends the interaction).
PUT = re.compile(r"放到|放在|放下|放回|放进|放入|搁在|摆在|丢进|扔进")
PICK = re.compile(r"拿起|拿着|拿出|拿过|握着|端着|举着|捡起|提着|抓起|拎着|拿来")
WEARER = re.compile(r"我")
# Chinese often drops the subject, so "someone else" needs an explicit third
# person: a Latin-letter name (EgoLife names residents in English) or a pronoun.
OTHER = re.compile(r"[A-Za-z]{2,}|他|她|大家|别人|朋友")
SRT_TIME = re.compile(r"(\d+):(\d+):(\d+),(\d+)\s*-->\s*(\d+):(\d+):(\d+),(\d+)")


def seconds(h: str, m: str, s: str, ms: str) -> float:
    return int(h) * 3600 + int(m) * 60 + int(s) + int(ms) / 1000


def parse_srt(text: str) -> list[tuple[float, float, str]]:
    lines, out = text.splitlines(), []
    for i, line in enumerate(lines):
        match = SRT_TIME.search(line)
        if match and i + 1 < len(lines):
            g = match.groups()
            out.append((seconds(*g[:4]), seconds(*g[4:]), lines[i + 1].strip()))
    return out


def kind(text: str) -> str:
    handled = PUT.search(text) or PICK.search(text)
    if not handled:
        return "none"
    if not WEARER.search(text):
        return "other_hand" if OTHER.search(text) else "unclear_subject"
    return "wearer_put" if PUT.search(text) else "wearer_pick"


def caption_files(client: httpx.Client, day: int) -> list[str]:
    response = client.get(f"{API}/EgoLifeCap/DenseCaption/{DEV_WEARER}/DAY{day}")
    if not response.is_success:
        return []
    return sorted(item["path"] for item in response.json() if item["path"].endswith(".srt"))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--wearer", default=DEV_WEARER)
    parser.add_argument("--days", default="1-7")
    parser.add_argument("--max-hours-per-day", type=int, default=3)
    args = parser.parse_args(argv)
    if args.wearer != DEV_WEARER:
        print("refusing: only the development wearer A1_JAKE may be mined", file=sys.stderr)
        return 2
    lo, _, hi = args.days.partition("-")
    days = range(int(lo), int(hi or lo) + 1)

    events = []
    with httpx.Client(follow_redirects=True, timeout=60) as client:
        for day in days:
            files = caption_files(client, day)
            # Spread over the day: first, middle and last caption hours.
            pick = sorted({files[0], files[len(files) // 2], files[-1]})[: args.max_hours_per_day] if files else []
            for path in pick:
                local = CACHE / Path(path).name
                if not local.exists():
                    local.parent.mkdir(parents=True, exist_ok=True)
                    local.write_bytes(client.get(f"{RESOLVE}/{path}").raise_for_status().content)
                hour = int(Path(path).stem.rsplit("_", 1)[-1][:2])
                for start, end, text in parse_srt(local.read_text(encoding="utf-8")):
                    events.append({
                        "wearer": DEV_WEARER, "day": day, "hour": hour,
                        "t": round(hour * 3600 + (start + end) / 2, 2),
                        "start": round(hour * 3600 + start, 2), "end": round(hour * 3600 + end, 2),
                        "kind": kind(text), "text": text,
                    })
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(events, ensure_ascii=False, indent=0) + "\n", encoding="utf-8")
    counts: dict[str, int] = {}
    for event in events:
        counts[event["kind"]] = counts.get(event["kind"], 0) + 1
    print(f"{len(events)} caption lines -> {OUT}: {counts}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
