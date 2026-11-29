# Held-out evaluation: five unseen EgoLife wearers

**Finding.** On 5 h of footage nobody had tuned on, Aegis answers 8 of 18
"where is my X?" questions correctly (0.44, 95 % CI 0.25–0.66), below the SC1
target of 0.70. It says "not seen" correctly for keys (9/9) and medicine
(10/10) but invents a wallet in all 10 windows (0/10). Every miss traces to
perception, not to memory or ranking.

## Protocol

| | |
|---|---|
| Footage | EgoLife A2_ALICE, A3_TASHA, A4_LUCIA, A5_KATRINA, A6_SHURE; days 3 and 6; 30 min each near 12:00 → 60 × 5-min segments, 704×704 fisheye, 5 fps |
| Window rule | fixed before viewing: `scripts/egolife_heldout_plan.py` → `evaluation/annotations/heldout_windows.json` |
| Ground truth | EgoLife dense captions only, never Aegis output; banks frozen with SHA-256 before any run (`evaluation/annotations/heldout/`) |
| Pipeline | `config/egolife.yaml` (YOLOE over the full vocabulary, same protocol as the A1_JAKE study), commit `5ac0481`–`fac8db3` |
| Scoring | `scripts/run_heldout.py --replay` then `scripts/panel_scoreboard.py`; each wearer is its own memory store, day 6 replayed on top of day 3 |
| Cost | 3.78 GPU-h measured from the volume, $3.03 GPU floor, ~$4.5 with an assumed ×1.5 container overhead (`cost.json`) |

## Results

| Metric | k/n | Value | 95 % CI | Target | Verdict |
|---|---|---|---|---|---|
| "Where" accuracy (present and right place/room) | 8/18 | 0.444 | 0.25–0.66 | 0.70 | FAIL |
| Object remembered at all | 13/18 | 0.722 | 0.49–0.88 | — | — |
| Honest "not seen" | 19/29 | 0.655 | 0.47–0.80 | — | — |
| … keys and medicine only | 19/19 | 1.000 | 0.83–1.00 | — | — |
| … wallet only | 0/10 | 0.000 | 0.00–0.28 | — | — |

By object: mug 3/3, cell phone 3/4, box 1/1, bottle 1/3, paper 0/3,
charger 0/2, laptop 0/2. By wearer: LUCIA 3/6, KATRINA 2/3, the others 1/3.

## Failure taxonomy (10 "where" misses)

| Cause | Count | Cases |
|---|---|---|
| Not detected | 5 | paper ×3, charger ×2 |
| Detected, wrong place | 3 | laptop on bed → "Dining Table"; bottle on table → "Bed"; bottle in kitchen → unnamed room |
| Detected, no anchor | 2 | phone (LUCIA d6), laptop (SHURE d6) |

The wallet false positives are the same failure from the other side: YOLOE
fires on small dark rectangles (phones, card holders) as "wallet".

## What this does and does not show

- n = 18 cannot clear 0.70 with confidence even at 13/18; n ≥ 30 needs about
  seven more wearer-days (~$4 GPU). The abstention split (19/19 vs 0/10) is
  already decisive.
- All six wearers share one house. This tests new people, routes and days, not
  new homes.
- YOLOE was rejected as the demo detector (F1 0.097 vs SAM3 0.721,
  `docs/detection_benchmark.md`). A SAM3 arm over the full vocabulary is
  pre-registered (`config/heldout_sam3.yaml`) but not run: it needs
  `facebook/sam3` access on the Modal HF token.
- Room typing has no ground truth yet: 60 contact sheets and a blank template
  (`evaluation/annotations/heldout_rooms.json`) await a human labeller.

## Bugs found while running it

- `egolife_eval.py --execute` never ingested (run_pipeline now needs
  `--download`), so every store was empty and abstention scored perfectly.
  Fixed in `fac8db3`; the GPU graphs were recovered by replay, no re-run.
- `score_query` left a missed room-level query unscored instead of wrong
  (`f647474`).
- `egolife_eval` reports $0 cost under `--no-upload`; `heldout_cost.py` reads
  the real stage times from the volume.
