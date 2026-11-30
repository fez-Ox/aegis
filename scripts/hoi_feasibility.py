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


def wilson(k: int, n: int, z: float = 1.96) -> list[float] | None:
    if n == 0:
        return None
    p = k / n
    d = 1 + z * z / n
    c = p + z * z / (2 * n)
    h = z * ((p * (1 - p) / n + z * z / (4 * n * n)) ** 0.5)
    return [round((c - h) / d, 3), round((c + h) / d, 3)]


def iou(a: list[float], b: list[float]) -> float:
    x1, y1, x2, y2 = max(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), min(a[3], b[3])
    inter = max(0.0, x2 - x1) * max(0.0, y2 - y1)
    union = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / union if union > 0 else 0.0


def predict(model: str, stem: str, preds: Path, iou_threshold: float) -> dict:
    """Frame-level prediction: wearer hand seen, which sides, any hand in contact."""

    data = json.loads((preds / model / f"{stem}.json").read_text(encoding="utf-8"))
    if model == "visor":
        hands = [r for r in data["raw"] if r["cls"] == 0]
        return {"hand": bool(hands), "sides": {("left", "right")[r["side"]] for r in hands},
                "contact": any(r["contact"] == 1 for r in hands), "n_hands": len(hands)}
    hands = [d for d in data if d["is_hand"]]
    objects = [d for d in data if not d["is_hand"]]
    contact = any(iou(h["bbox"], o["bbox"]) >= iou_threshold for h in hands for o in objects)
    return {"hand": bool(hands), "sides": None, "contact": contact, "n_hands": len(hands)}


def prf(pairs: list[tuple[bool, bool]]) -> dict:
    tp = sum(p and g for p, g in pairs)
    fp = sum(p and not g for p, g in pairs)
    fn = sum(g and not p for p, g in pairs)
    out = {"n": len(pairs), "tp": tp, "fp": fp, "fn": fn,
           "precision": [tp, tp + fp, round(tp / (tp + fp), 3) if tp + fp else None, wilson(tp, tp + fp)],
           "recall": [tp, tp + fn, round(tp / (tp + fn), 3) if tp + fn else None, wilson(tp, tp + fn)]}
    p, r = out["precision"][2], out["recall"][2]
    out["f1"] = round(2 * p * r / (p + r), 3) if p and r else 0.0
    return out


def score(labels_dir: Path, preds: Path, models: list[str], iou_threshold: float) -> int:
    """Frame-level gate metrics against the human labels (unsure answers excluded)."""

    labels = {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in labels_dir.glob("*.json")}
    report: dict = {"frames_labelled": len(labels), "models": {}}
    for model in models:
        rows = []
        for stem, lab in sorted(labels.items()):
            if not (preds / model / f"{stem}.json").exists():
                continue
            rows.append((stem, lab, predict(model, stem, preds, iou_threshold)))
        wearer_hand = [(p["hand"], lab["hands"] != "none") for _, lab, p in rows]
        sure = [(p, lab) for _, lab, p in rows if lab["holding"] != "unsure" and lab["touching"] != "unsure"]
        contact = [(p["contact"], lab["holding"] == "yes" or lab["touching"] == "yes") for p, lab in sure]
        holding = [(p["contact"], True) for p, lab in sure if lab["holding"] == "yes"]
        touching = [(p["contact"], True) for p, lab in sure if lab["touching"] == "yes" and lab["holding"] != "yes"]
        # False possession from someone else: another person handles something,
        # the wearer touches nothing, yet a contact is predicted.
        other_only = [p["contact"] for p, lab in sure
                      if lab["other"] == "yes" and lab["holding"] == "no" and lab["touching"] == "no"]
        no_contact = [p["contact"] for p, lab in sure if lab["holding"] == "no" and lab["touching"] == "no"]
        entry = {
            "wearer_hand_visible": prf(wearer_hand),
            "contact_any": prf(contact),
            "recall_on_holding": [sum(p for p, _ in holding), len(holding), wilson(sum(p for p, _ in holding), len(holding))],
            "recall_on_touch_only": [sum(p for p, _ in touching), len(touching), wilson(sum(p for p, _ in touching), len(touching))],
            "false_contact_when_only_others_handle": [sum(other_only), len(other_only), wilson(sum(other_only), len(other_only))],
            "false_contact_rate_no_contact_frames": [sum(no_contact), len(no_contact), wilson(sum(no_contact), len(no_contact))],
            "mean_hands_per_frame": round(sum(p["n_hands"] for _, _, p in rows) / max(1, len(rows)), 2),
        }
        if model == "visor":
            side_rows = [(p["sides"], lab["hands"]) for _, lab, p in rows if lab["hands"] in ("left", "right", "both")]
            want = {"left": {"left"}, "right": {"right"}, "both": {"left", "right"}}
            entry["side_exact"] = [sum(s == want[h] for s, h in side_rows), len(side_rows)]
        report["models"][model] = entry
    out = ROOT / "gate_report.json"
    out.write_text(json.dumps(report, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=1))
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("select")
    s.add_argument("--seed", type=int, default=20261130)
    sc = sub.add_parser("score")
    sc.add_argument("--labels", type=Path, required=True, help="folder of <frame>.json human labels")
    sc.add_argument("--preds", type=Path, default=ROOT / "preds")
    sc.add_argument("--models", default="visor,sam3,yoloe")
    sc.add_argument("--iou", type=float, default=0.10, help="today's hand_contact_iou_threshold")
    args = parser.parse_args(argv)
    if args.cmd == "select":
        return select(args.seed)
    if args.cmd == "score":
        return score(args.labels, args.preds, args.models.split(","), args.iou)
    return 1


if __name__ == "__main__":
    sys.exit(main())
