"""Check that two SAM3 runs of one segment detected the same things.

Matches boxes per keyframe by label and 2-D IoU (greedy, best first) and
reports the matched fraction of the reference, per-label count differences and
the largest confidence difference among matches. Used to show the
shared-encoder SAM3 path reproduces the per-prompt path before it is used
for the held-out arm.

    uv run python scripts/sam3_equivalence.py \
        outputs/egolife_a4_lucia_d3_s00_sam3 outputs/egolife_a4_lucia_d3_s00_sam3fast
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path


def iou(a: list[float], b: list[float]) -> float:
    x1, y1, x2, y2 = max(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), min(a[3], b[3])
    inter = max(0.0, x2 - x1) * max(0.0, y2 - y1)
    union = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / union if union > 0 else 0.0


def load(run: Path) -> list[dict]:
    data = json.loads((run / "objects" / "detected_objects_3d.json").read_text(encoding="utf-8"))
    return data["boxes_3d"]


def compare(ref: list[dict], new: list[dict], min_iou: float) -> dict:
    by_key: dict[tuple, list[dict]] = defaultdict(list)
    for box in new:
        by_key[(box["frame_id"], box["label"])].append(box)
    matched, max_conf_diff = 0, 0.0
    groups: dict[tuple, list[dict]] = defaultdict(list)
    for box in ref:
        groups[(box["frame_id"], box["label"])].append(box)
    for key, ref_boxes in groups.items():
        pairs = sorted(
            ((iou(r["bbox_2d"], n["bbox_2d"]), i, j) for i, r in enumerate(ref_boxes)
             for j, n in enumerate(by_key.get(key, []))),
            reverse=True,
        )
        used_r, used_n = set(), set()
        for score, i, j in pairs:
            if score < min_iou or i in used_r or j in used_n:
                continue
            used_r.add(i)
            used_n.add(j)
            matched += 1
            diff = abs(ref_boxes[i]["confidence"] - by_key[key][j]["confidence"])
            max_conf_diff = max(max_conf_diff, diff)
    ref_counts, new_counts = Counter(b["label"] for b in ref), Counter(b["label"] for b in new)
    return {
        "reference_boxes": len(ref),
        "new_boxes": len(new),
        "matched": matched,
        "matched_fraction_of_reference": round(matched / len(ref), 4) if ref else None,
        "matched_fraction_of_new": round(matched / len(new), 4) if new else None,
        "max_confidence_diff": round(max_conf_diff, 4),
        "label_count_diff": {
            label: new_counts[label] - ref_counts[label]
            for label in sorted(set(ref_counts) | set(new_counts))
            if new_counts[label] != ref_counts[label]
        },
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("reference", type=Path)
    parser.add_argument("new", type=Path)
    parser.add_argument("--min-iou", type=float, default=0.9)
    parser.add_argument("--pass-at", type=float, default=0.99)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args(argv)
    result = compare(load(args.reference), load(args.new), args.min_iou)
    both = min(result["matched_fraction_of_reference"] or 0, result["matched_fraction_of_new"] or 0)
    result["verdict"] = "PASS" if both >= args.pass_at else "FAIL"
    text = json.dumps(result, indent=1)
    print(text)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text + "\n", encoding="utf-8")
    return 0 if result["verdict"] == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
