"""Contact sheets and a blank room-label template for the held-out A2-A6 set.

The room ground truth must come from a person looking at the frames, never
from Aegis output. This builds one 24-frame sheet per 5-minute segment (one
frame every ~12.5 s, timestamped) and a template in the same format as
``evaluation/annotations/rooms_ground_truth.json`` for the labeller to fill.

Frames are read straight from the Modal volume (``<id>/frames/frame_NNNNNN.png``,
written by the pipeline's preprocess stage at ``video.sample_fps``), so only
the 24 frames a sheet needs are transferred. Segments whose frames do not exist
yet are skipped; rerun to pick them up. Existing sheets are never rebuilt.

    uv run python scripts/heldout_contact_sheets.py
"""

from __future__ import annotations

import argparse
import io
import json
import sys
from pathlib import Path

from PIL import Image, ImageDraw

PLAN = Path("evaluation/annotations/heldout_windows_v2.json")
SHEETS = Path("outputs/evaluation/heldout/contact_sheets")
TEMPLATE = Path("evaluation/annotations/heldout_rooms.json")
VOLUME = "aegis-poc-data"
FPS = 5  # config/egolife.yaml video.sample_fps

ROOM_NAMES = [
    "Living Room",
    "Kitchen",
    "Dining Room",
    "Bedroom",
    "Bathroom",
    "Hallway",
    "Stairs",
    "Outdoor",
]


def frame_names(volume, name: str) -> list[str]:
    try:
        entries = volume.listdir(f"{name}/frames")
    except Exception:  # noqa: BLE001 - not extracted yet
        return []
    return sorted(
        entry.path
        for entry in entries
        if entry.path.endswith(".png") and "/frame_" in entry.path
    )


def build_sheet(volume, frames: list[str], out: Path, count: int, width: int) -> None:
    picks = [frames[round(i * (len(frames) - 1) / (count - 1))] for i in range(count)]
    tiles = []
    for path in picks:
        data = b"".join(volume.read_file(path))
        image = Image.open(io.BytesIO(data)).convert("RGB")
        image = image.resize((width, round(image.height * width / image.width)))
        index = int(Path(path).stem.split("_")[-1])
        seconds = index / FPS
        draw = ImageDraw.Draw(image)
        label = f"t={int(seconds // 60)}:{seconds % 60:04.1f}"
        draw.rectangle([0, 0, 92, 18], fill=(0, 0, 0))
        draw.text((4, 3), label, fill=(255, 255, 255))
        tiles.append(image)
    columns = 6
    rows = (len(tiles) + columns - 1) // columns
    pad = 4
    tile_h = tiles[0].height
    sheet = Image.new(
        "RGB",
        (columns * (width + pad) + pad, rows * (tile_h + pad) + pad),
        (24, 24, 24),
    )
    for i, tile in enumerate(tiles):
        x = pad + (i % columns) * (width + pad)
        y = pad + (i // columns) * (tile_h + pad)
        sheet.paste(tile, (x, y))
    out.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out, quality=85)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--count", type=int, default=24)
    parser.add_argument("--width", type=int, default=240)
    args = parser.parse_args(argv)

    import modal

    volume = modal.Volume.from_name(VOLUME)
    plan = json.loads(PLAN.read_text(encoding="utf-8"))

    template = (
        json.loads(TEMPLATE.read_text(encoding="utf-8"))
        if TEMPLATE.exists()
        else {
            "_instructions": [
                "Fill by looking ONLY at the contact sheet (or the video), never at "
                "Aegis output. Times are seconds from segment start; intervals are "
                "half-open [start, end).",
                "rooms: [{name, intervals: [[start, end], ...]}]; transitions: "
                "[seconds, ...] where the wearer enters a new room.",
                "Use one of room_names. If unsure, give the best guess and say so in "
                "note. Set status to LABELLED and put your initials in labeller.",
            ],
            "room_names": ROOM_NAMES,
            "labeller": "",
            "datasets": {},
        }
    )
    datasets = template["datasets"]

    built, waiting = 0, []
    for window in plan["windows"]:
        for segment in window.get("segments", []):
            name = segment["dataset_id"]
            sheet = SHEETS / f"{name}.jpg"
            frames: list[str] = []
            if not sheet.exists():
                frames = frame_names(volume, name)
                if len(frames) < args.count:
                    waiting.append(name)
                    continue
                build_sheet(volume, frames, sheet, args.count, args.width)
                built += 1
                print(f"sheet {name} ({len(frames)} frames)", flush=True)
            entry = datasets.setdefault(
                name,
                {
                    "wearer": window["wearer"],
                    "day": window["day"],
                    "status": "UNLABELLED",
                    "rooms": [],
                    "transitions": [],
                    "note": "",
                },
            )
            entry["contact_sheet"] = str(sheet)
            if frames:
                entry["duration"] = round(len(frames) / FPS, 1)

    TEMPLATE.write_text(json.dumps(template, indent=1) + "\n", encoding="utf-8")
    total = len(list(SHEETS.glob("*.jpg")))
    print(f"built {built}; {total}/60 sheets; waiting on frames: {len(waiting)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
