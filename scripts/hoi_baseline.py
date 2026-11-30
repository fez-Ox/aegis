"""Step 2 baseline: run today's Aegis detectors on the gate frames.

Uses the frozen arm configs (YOLOE: config/egolife.yaml, SAM3:
config/heldout_sam3.yaml) through the Aegis Modal app's
``Perception.detect_frames``. Each frame is detected on its own; the hand
contact pairs are the detector's existing rule (hand box IoU >= the config's
``hand_contact_iou_threshold``). The 3-D proximity half of today's rule needs
VGGT geometry, which single frames do not have, so only the 2-D half is scored.

    MODAL_PROFILE=friend uv run modal run scripts/hoi_baseline.py --arm yoloe
    -> outputs/evaluation/hoi/preds/<arm>/<frame>.json
"""

from __future__ import annotations

import json
from pathlib import Path

from aegis.core.config import config_to_dict, load_config
from aegis.remote.modal_app import Perception, app

ARMS = {"yoloe": "config/egolife.yaml", "sam3": "config/heldout_sam3.yaml"}


@app.local_entrypoint()
def main(arm: str = "yoloe", frames: str = "outputs/evaluation/hoi/frames") -> None:
    config = config_to_dict(load_config(ARMS[arm]))
    config.pop("hf_token", None)
    files = sorted(Path(frames).glob("*.jpg"))
    result = Perception().detect_frames.remote({f.name: f.read_bytes() for f in files}, config)
    dest = Path("outputs/evaluation/hoi/preds") / arm
    dest.mkdir(parents=True, exist_ok=True)
    for stem, detections in result.items():
        (dest / f"{stem}.json").write_text(json.dumps(detections) + "\n")
    hands = sum(d["is_hand"] for dets in result.values() for d in dets)
    contacts = sum("contact_target_track_id" in d for dets in result.values() for d in dets)
    print(json.dumps({"arm": arm, "frames": len(result), "hands": hands, "hand_contacts": contacts}))
