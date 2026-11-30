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

---

# v2: days 2 and 5 added, scored through the real ask route

**Finding.** With four days per wearer (20 windows, 10 h of footage, 208
questions), Aegis's memory holds the right place for 19 of 43 objects (0.44,
CI 0.30–0.59) but the app tells the user the right place for only 8 (0.19,
CI 0.10–0.33): the confidence gate withholds most correct memories. It says
"not seen" correctly for 86 of 97 never-mentioned objects (PASS), remembers 22
of 25 objects a day later, and loses nothing when old days are compacted.

## What changed from v1
- **More data, frozen first.** Days 2 and 5 chosen by the v1 rule
  (`heldout_windows_v2.json`); 25 new placements accepted and 29 rejected with
  reasons in `curation_v2.json`; banks committed with SHA-256 (`9c00bf5`)
  before any v2 run. v1 banks are byte-identical.
- **Scored as a user sees it.** Every question goes through `/api/v1/ask`
  with `as_of` = the question time (`scripts/heldout_score.py`). "Memory
  accuracy" keeps the v1 metric for comparison.
- **Scorer validated.** On v1 stores it reproduces the v1 report exactly
  (memory 8/18, not-seen 19/29).
- **New question types.** "When did I last see X?" (E2) and "where is X?" one
  day later (E10 persistence, AC-28 freshness).

## Results (YOLOE, `evaluation/reports/heldout_v2/yoloe/metrics.csv`)

| Eval | Metric | k/n | Value | 95 % CI | Target | Verdict |
|---|---|---|---|---|---|---|
| E1 | "Where": answer the app gives | 8/43 | 0.19 | 0.10–0.33 | 0.70 | FAIL |
| E1 | "Where": memory's best state (v1 metric) | 19/43 | 0.44 | 0.30–0.59 | 0.70 | FAIL |
| E1 | Recall@3 (production ranker) / MRR | 30/43 | 0.70 / 0.56 | 0.55–0.81 | — | — |
| E2 | "When" within 2 min of placement (pre-registered) | 3/43 | 0.07 | 0.02–0.19 | 0.60 | FAIL |
| E2 | … answered time between placement and question (post hoc) | 35/43 | 0.81 | 0.67–0.90 | — | — |
| E3 | Evidence on every non-abstaining answer | 28/28 | 1.00 | 0.88–1.00 | 1.00 | PASS |
| E4 | Correct "not seen" | 86/97 | 0.89 | 0.81–0.94 | 0.80 | PASS |
| E4 | False-found rate | 11/97 | 0.11 | 0.07–0.19 | ≤ 0.05 | FAIL |
| E4 | False-not-found rate | 26/43 | 0.60 | 0.46–0.74 | — | — |
| E4 | Wrong direct answers (false confidence) | 9/17 | 0.53 | 0.31–0.74 | — | — |
| E4 | Stale sighting presented as current (AC-28) | 2/25 | 0.08 | 0.02–0.25 | 0 | FAIL |
| E4 | Expected calibration error, direct answers (n = 17) | — | 0.38 | — | — | — |
| E5 | Compaction drop, memory / answer (11/34, 5/34 before and after; 20/20 wearer-days compacted after the compaction fix) | — | 0 / 0 pts | — | ≤ 15 | PASS |
| E6 | Server latency p95 (in-process ask route, n = 208) | — | 160 ms | — | < 500 ms | PASS |
| E10 | Still remembered one day later | 22/25 | 0.88 | 0.70–0.96 | — | — |
| E11 | Sessions leaked across wearers | 0/120 | 0 | — | 0 | PASS |
| E13 | Store size per hour of capture | — | 1.84 MB | — | — | — |

Server latency mean 88.5 ms, SD 40.9 ms (MemPal reports end-to-end mean
2.17 s; ours excludes network and the phone, so the two are not comparable
until E6 end-to-end is measured).

Failure taxonomy (where + not-seen, 51 failures): WITHHELD 11, FALSE_FOUND 11,
WRONG_ANCHOR 9, MISS_DET 8, FALSE_NOT_FOUND 7.

## What the numbers say
1. **The confidence gate is the biggest single loss.** In 11 of 19 cases
   where memory held the right place, the app answered "I'm not confident
   enough" (`WITHHELD`, all 11 `low_confidence`). The calibration
   (`reasoning.calibrated_confidence`) multiplies by an identity factor of 0
   unless the object–anchor relation is "certain"; 8 of the 11 withheld objects
   had `relation_certain = False`, the other 3 fell below the threshold on
   detection confidence. This is held-out data, so it is reported, not tuned;
   any change must be re-tested on new data.
2. **Detection still limits memory.** 8 objects were never stored
   (`MISS_DET`); 11 "not seen" objects were invented (`FALSE_FOUND`): watch 6,
   wallet 4, remote control 1. Through the ask route the wallet false positives
   seen in v1's memory-level score are mostly held back by the same confidence
   gate.
3. **"When" answers last-seen, not put-down.** The engine reports when the
   object was last seen; the pre-registered question measured the placement
   moment. 35 of 43 answered times fall between placement and question, so
   the engine is consistent but answers a different question.
4. **Persistence works, freshness mostly works.** 22 of 25 objects are still
   in memory a day later; 2 answers gave an old sighting without its time.
5. **Cited evidence is the latest sighting, not the placement.** 0 of 17
   cited crops are within 60 s of the placement caption; the crop shows where
   the object was last seen, which is what the answer claims.

## Bugs found while running v2
- `HomeStore.states_as_of` filters state runs by start time only, so a run
  that continues onto a later day leaks that later sighting into an earlier
  "as of" view. The evaluation scores each day against a snapshot taken right
  after that day (`run_heldout.snapshot`); the store itself still needs the fix
  (clip `end_at`/`last_seen` to the cutoff).
- The pipeline deletes per-frame pointmaps after detection unless
  `vggt.keep_pointmaps` is set, so detect-only reruns on stored geometry are
  impossible; a second detector arm must rerun VGGT.
- The public VGGT mirror (`wincentIsMe/VGGT-Omega`, sha256 `6742f744…`) is not
  byte-identical to the official checkpoint (`c02da418…`). Every Aegis run so
  far used the mirror.

## Not run
- **SAM3 arm:** plumbing done (`--arm sam3`, videos cloned, VGGT pinned to the
  same mirror); HF access is now approved, but updating the Modal secret needs
  the owner. Estimated $8–12.
- **Human or hardware:** E7 rooms, E8 detection boxes, E3 evidence review, E6
  end-to-end latency, E9, E12, E14–E16, E19.

v1 numbers in the first half of this report are as originally reported; with
day-2 memory in front of day 3, the v1 days now score 7/18 on memory accuracy.
