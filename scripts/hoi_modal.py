"""Run a candidate hand-object model on a folder of frames (Step 2 gate).

The model lives in its own Modal image (separate app "aegis-hoi"), so nothing
here touches the Aegis image. Frames go up in the call, JSON comes back.

    MODAL_PROFILE=friend uv run modal run scripts/hoi_modal.py --frames outputs/evaluation/hoi/frames
    -> outputs/evaluation/hoi/preds/visor/<frame>.json (+ <frame>.mask.png)

Candidate history (2026-11-30): the planned 100DOH (Shan et al., CVPR 2020)
and EgoHOS (Zhang et al., ECCV 2022) checkpoints are only on Google Drive,
and both links now answer "file does not exist" (also from a browser). The
replacement is **VISOR-HOS** (EPIC-KITCHENS VISOR, Darkhalil et al., NeurIPS
2022 D&B): PointRend instance segmentation trained on egocentric kitchen
video. Per hand it predicts side (left/right), contact (yes/no) and an offset
to the object in contact; objects come as masks. The association is the
repo's own ``hos_postprocessing``. Weights are served by Dropbox over HTTPS.
"""

from __future__ import annotations

import json
import time
from pathlib import Path

import modal

app = modal.App("aegis-hoi")
GPU = "L4"
VISOR_COMMIT = "8566507382add7dd037a83e7233950e0ad1ea78e"
WEIGHTS = "https://www.dropbox.com/s/bfu94fpft2wi5sn/model_final_hos.pth?dl=1"

RUNNER = r'''
import glob, json, os, sys, time
import cv2, numpy as np, torch
sys.path.insert(0, "/opt/visor")
os.chdir("/opt/visor")
from detectron2.config import get_cfg
from detectron2.engine import DefaultPredictor
from detectron2.projects import point_rend
import demo  # registers HOS heads and gives hos_postprocessing, unchanged

cfg = get_cfg()
point_rend.add_pointrend_config(cfg)
cfg.merge_from_file("./configs/hos/hos_pointrend_rcnn_R_50_FPN_1x.yaml")
cfg.MODEL.ROI_HEADS.NUM_CLASSES = 2
cfg.MODEL.POINT_HEAD.NUM_CLASSES = 2
cfg.MODEL.ROI_HEADS.SCORE_THRESH_TEST = 0.5
cfg.MODEL.WEIGHTS = "./checkpoints/model_final_hos.pth"
predictor = DefaultPredictor(cfg)
os.makedirs("/tmp/out", exist_ok=True)
for path in sorted(glob.glob("/tmp/in/*.jpg")):
    im = cv2.imread(path)
    t0 = time.time()
    raw = predictor(im)
    torch.cuda.synchronize()
    dt = time.time() - t0
    post = demo.hos_postprocessing(raw)["instances"].to("cpu")
    inst = raw["instances"].to("cpu")
    def rows(instances):
        out = []
        for i in range(len(instances)):
            row = {"box": [round(float(v), 1) for v in instances.pred_boxes.tensor[i].tolist()],
                   "score": round(float(instances.scores[i]), 4),
                   "cls": int(instances.pred_classes[i])}
            if row["cls"] == 0:
                row["side"] = int(np.argmax(instances.pred_handsides[i].numpy()))
                contact = instances.pred_contacts[i].numpy()
                row["contact"] = int(np.argmax(contact))
                row["contact_prob"] = [round(float(v), 4) for v in contact]
                row["offset"] = [round(float(v), 4) for v in instances.pred_offsets[i].numpy()]
            out.append(row)
        return out
    rec = {"detect_s": round(dt, 4), "raw": rows(inst), "post": rows(post)}
    # One label mask: 1 left hand, 2 right hand, 3 object in contact (post-processed).
    mask = np.zeros(im.shape[:2], np.uint8)
    for i in range(len(post)):
        if int(post.pred_classes[i]) == 1:
            mask[post.pred_masks[i].numpy()] = 3
    for i in range(len(post)):
        if int(post.pred_classes[i]) == 0:
            mask[post.pred_masks[i].numpy()] = 1 + int(np.argmax(post.pred_handsides[i].numpy()))
    stem = os.path.basename(path)[:-4]
    cv2.imwrite(f"/tmp/out/{stem}.mask.png", mask)
    open(f"/tmp/out/{stem}.json", "w").write(json.dumps(rec))
print("done")
'''

visor_image = (
    modal.Image.from_registry("nvidia/cuda:11.8.0-devel-ubuntu22.04", add_python="3.11")
    .apt_install("git", "libgl1", "libglib2.0-0", "ninja-build", "build-essential", "curl")
    .pip_install("torch==2.1.2", "torchvision==0.16.2", index_url="https://download.pytorch.org/whl/cu118")
    .pip_install("numpy==1.26.4", "opencv-python-headless<4.11", "tqdm", "pycocotools", "fvcore", "iopath",
                 "pillow", "matplotlib", "setuptools<70", "wheel")
    .run_commands(
        "git clone https://github.com/facebookresearch/detectron2.git /opt/detectron2",
        "cd /opt/detectron2 && git rev-parse HEAD > /opt/detectron2.commit"
        " && CC=gcc CXX=g++ TORCH_CUDA_ARCH_LIST='8.6;8.9' FORCE_CUDA=1 pip install --no-build-isolation -e .",
        f"git clone https://github.com/epic-kitchens/VISOR-HOS.git /opt/visor && cd /opt/visor && git checkout {VISOR_COMMIT}",
        f"mkdir -p /opt/visor/checkpoints && curl -sSL -o /opt/visor/checkpoints/model_final_hos.pth '{WEIGHTS}'"
        " && sha256sum /opt/visor/checkpoints/model_final_hos.pth > /opt/visor/weights.sha256",
    )
)


@app.function(image=visor_image, gpu=GPU, timeout=3600)
def run_visor(frames: dict[str, bytes]) -> dict:
    import subprocess

    folder = Path("/tmp/in")
    folder.mkdir(parents=True, exist_ok=True)
    for name, data in frames.items():
        (folder / name).write_bytes(data)
    Path("/tmp/runner.py").write_text(RUNNER)
    t0 = time.time()
    proc = subprocess.run(["python", "/tmp/runner.py"], capture_output=True, text=True)
    wall = time.time() - t0
    out = {}
    for path in Path("/tmp/out").glob("*.json"):
        stem = path.stem
        out[stem] = {"json": json.loads(path.read_text()), "mask": (Path("/tmp/out") / f"{stem}.mask.png").read_bytes()}
    return {
        "preds": out, "wall_s": wall, "returncode": proc.returncode,
        "log": proc.stdout[-2000:] + proc.stderr[-4000:],
        "detectron2_commit": Path("/opt/detectron2.commit").read_text().strip(),
        "weights_sha256": Path("/opt/visor/weights.sha256").read_text().split()[0],
    }


@app.local_entrypoint()
def main(frames: str = "outputs/evaluation/hoi/frames", limit: int = 0) -> None:
    files = sorted(Path(frames).glob("*.jpg"))
    if limit:
        files = files[:limit]
    result = run_visor.remote({f.name: f.read_bytes() for f in files})
    dest = Path("outputs/evaluation/hoi/preds/visor")
    dest.mkdir(parents=True, exist_ok=True)
    for stem, rec in result["preds"].items():
        (dest / f"{stem}.json").write_text(json.dumps(rec["json"]) + "\n")
        (dest / f"{stem}.mask.png").write_bytes(rec["mask"])
    detect = [rec["json"]["detect_s"] for rec in result["preds"].values()]
    meta = {"model": "visor-hos", "frames": len(files), "returned": len(result["preds"]),
            "wall_s": round(result["wall_s"], 1),
            "median_detect_s": round(sorted(detect)[len(detect) // 2], 4) if detect else None,
            "gpu": GPU, "returncode": result["returncode"], "visor_commit": VISOR_COMMIT,
            "detectron2_commit": result["detectron2_commit"], "weights_sha256": result["weights_sha256"]}
    (dest / "_run.json").write_text(json.dumps({**meta, "log": result["log"]}, indent=1) + "\n")
    print(json.dumps(meta))
    if result["returncode"] != 0 or not result["preds"]:
        print(result["log"])

