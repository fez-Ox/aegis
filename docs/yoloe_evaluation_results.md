# YOLOE held-out evaluation: all results

Everything measured for the YOLOE detector arm on held-out EgoLife footage:
accuracy, honesty, persistence, memory footprint, compaction, latency, privacy,
cost, and the bugs found along the way. Every number comes from committed files
in `evaluation/reports/heldout/` (v1) and `evaluation/reports/heldout_v2/yoloe/`
(v2). Some summaries are condensed from `docs/heldout_evaluation_report.md`.

## 1. What was tested

| | |
|---|---|
| Footage | EgoLife wearers A2_ALICE, A3_TASHA, A4_LUCIA, A5_KATRINA, A6_SHURE (A1_JAKE excluded: the team tuned on it) |
| Amount | v1: days 3, 6 (10 windows, 60 × 5-min segments, 5 h). v2: v1 + days 2, 5 (20 windows, 120 segments, 10 h) |
| Window choice | Fixed by rule before viewing (`scripts/egolife_heldout_plan.py`): the 12:00 hour, or the nearest hour with captions and 6 segments |
| Ground truth | EgoLife dense captions only, never Aegis output. Question banks frozen with SHA-256 before any run (`evaluation/annotations/heldout*/SHA256SUMS`) |
| Questions | 208 in v2: 43 "where is X?", 97 "not seen" (objects never mentioned), 43 "when?", 25 "where, one day later" |
| Pipeline | `config/egolife.yaml`: YOLOE over the full 56-class vocabulary, VGGT-Omega geometry, one memory store per wearer, days replayed in order (2 → 3 → 5 → 6) |
| Scoring | v2: every question through the real `/api/v1/ask` route with `as_of` = question time (`scripts/heldout_score.py`). Wilson 95 % CIs. Never tuned on these scores |
| Scorer check | On v1 stores, the v2 scorer reproduces the v1 results exactly (memory 8/18, not-seen 19/29) |

## 2. Headline results (v2, 208 questions)

| Eval | Metric | k/n | Value | 95 % CI | Target | Verdict |
|---|---|---|---|---|---|---|
| E1 | "Where": answer the app gives | 8/43 | 0.19 | 0.10–0.33 | ≥ 0.70 | FAIL |
| E1 | "Where": memory's best state | 19/43 | 0.44 | 0.30–0.59 | ≥ 0.70 | FAIL |
| E1 | Object present in memory at all | 35/43 | 0.81 | 0.67–0.90 | — | reported |
| E1 | Recall@3 (production ranker) | 30/43 | 0.70 | 0.55–0.81 | — | reported |
| E1 | Mean reciprocal rank | n = 43 | 0.56 | — | — | reported |
| E2 | "When" within 2 min of placement (pre-registered) | 3/43 | 0.07 | 0.02–0.19 | ≥ 0.60 | FAIL |
| E2 | "When" between placement and question (post hoc) | 35/43 | 0.81 | 0.67–0.90 | — | reported |
| E3 | Evidence attached to every non-abstaining answer | 28/28 | 1.00 | 0.88–1.00 | 1.00 | PASS |
| E3 | Cited evidence within 60 s of the placement caption | 0/17 | 0.00 | 0.00–0.18 | — | reported |
| E4 | Correct "not seen" (abstention recall) | 86/97 | 0.89 | 0.81–0.94 | ≥ 0.80 | PASS |
| E4 | Abstention precision | 86/112 | 0.77 | 0.68–0.84 | — | reported |
| E4 | False-found rate | 11/97 | 0.11 | 0.07–0.19 | ≤ 0.05 | FAIL |
| E4 | False-not-found rate | 26/43 | 0.60 | 0.46–0.74 | — | reported |
| E4 | Wrong direct answers (false confidence) | 9/17 | 0.53 | 0.31–0.74 | — | reported |
| E4 | Old sighting presented as current (AC-28) | 2/25 | 0.08 | 0.02–0.25 | 0 | FAIL |
| E4 | Expected calibration error, direct answers | n = 17 | 0.38 | — | — | reported |
| E5 | Compaction accuracy drop | n = 34 | 0 pts | — | ≤ 15 pts | **PASS** (20/20 days compacted), see §5 |
| E6 | Server latency p95 (in-process ask route) | n = 208 | 160 ms | — | < 500 ms | PASS |
| E10 | Still remembered one day later | 22/25 | 0.88 | 0.70–0.96 | — | reported |
| E10 | Right place one day later | 2/25 | 0.08 | 0.02–0.25 | — | reported |
| E11 | Sessions leaked into another wearer's memory | 0/120 | 0 | — | 0 | PASS |
| E13 | Store size per hour of capture | 120 sessions | 1.84 MB | — | — | reported |

Server latency: mean 88.5 ms, SD 40.9 ms. It excludes network and the phone,
so it is not comparable to MemPal's end-to-end 2.17 s.

### By subset

| Subset | "Where" answer | "Where" memory | Correct "not seen" | False-found |
|---|---|---|---|---|
| Days 3, 6 (v1 days) | 0/18 | 7/18 | 29/29 | 0/29 |
| Days 2, 5 (new) | 8/25 | 12/25 | 57/68 | 11/68 |
| All | 8/43 | 19/43 | 86/97 | 11/97 |

### Failure taxonomy ("where" and "not seen", 51 failures)

| Code | Count | Meaning |
|---|---|---|
| WITHHELD | 11 | Memory had the right place; the app said "not confident enough" |
| FALSE_FOUND | 11 | Invented an object never mentioned: watch 6, wallet 4, remote 1 |
| WRONG_ANCHOR | 9 | Detected, placed on the wrong furniture or room |
| MISS_DET | 8 | Never detected, so never stored |
| FALSE_NOT_FOUND | 7 | Stored but answered "not seen" |

## 3. v1 results (days 3, 6 only, as originally reported)

| Metric | k/n | Value | 95 % CI | Target | Verdict |
|---|---|---|---|---|---|
| "Where" (present and right place/room) | 8/18 | 0.44 | 0.25–0.66 | 0.70 | FAIL |
| Object remembered at all | 13/18 | 0.72 | 0.49–0.88 | — | — |
| Honest "not seen" | 19/29 | 0.66 | 0.47–0.80 | — | — |
| … keys and medicine only | 19/19 | 1.00 | 0.83–1.00 | — | — |
| … wallet only | 0/10 | 0.00 | 0.00–0.28 | — | — |

By object: mug 3/3, phone 3/4, box 1/1, bottle 1/3, paper 0/3, charger 0/2,
laptop 0/2. In the 10 misses, 5 objects were never detected (paper ×3, charger ×2), 3 were detected but put in the wrong place, and 2 were detected but not attached to anything. v1 scored the memory store directly. Through
the ask route (v2 scorer), the wallet false positives are held back by the
confidence gate, and day-2 memory in front of day 3 lowers v1-days memory
accuracy from 8/18 to 7/18.

## 4. Persistent memory footprint

Measured on the final YOLOE replay stores (`outputs/_homes/heldout_v2_<wearer>_replay`)
and their per-day snapshots (`…_replay_d<day>`).

### What the store holds (after all 4 days, 10 h of footage)

| Component | Size | Share |
|---|---|---|
| Evidence crops (6,428 JPEGs, shown as proof with answers) | 12.6 MB | 69 % |
| Database `memory.db` (objects, anchors, rooms, sightings, times) | 5.6 MB | 31 % |
| `home_map.json` | < 2 KB each | ~0 % |
| **Total, 5 wearers** | **18.2 MB** | **1.84 MB per capture hour** |

### Growth per wearer (MB, cumulative after each day's 30 min window)

| Wearer | Day 2 | Day 3 | Day 5 | Day 6 |
|---|---|---|---|---|
| A2_ALICE | 1.17 | 2.59 | 4.35 | 4.60 |
| A3_TASHA | 1.37 | 2.69 | 3.50 | 3.89 |
| A4_LUCIA | 0.61 | 1.52 | 3.42 | 3.72 |
| A5_KATRINA | 0.53 | 1.92 | 2.44 | 2.88 |
| A6_SHURE | 0.64 | 1.82 | 2.58 | 3.14 |
| **All five** | **4.32** | **10.54** | **16.29** | **18.23** |

Growth is roughly linear in footage, 0.3–1.9 MB per 30 min window. As a rough
projection, not a measurement: 12 h of wear a day ≈ 22 MB a day before
compaction. Evidence crops dominate, so crop resolution and how many crops are
kept per object are the main levers.

## 5. Compaction (E5)

`scripts/heldout_compaction.py` compacts a copy of each final store with every day
eligible (`hot_days = 1`) and asks the same questions before and after.

| | Before | After |
|---|---|---|
| Memory accuracy (latest placement per object) | 11/34 | 11/34 |
| Answer accuracy | 5/34 | 5/34 |
| Store size | 18.40 MB | 17.64 MB (−4 %) |

**All 20 wearer-days compacted** (after the fix for bug 6, below). The first run
compacted only 10 of 20: event sentences such as "Bottle #42 moved from Sink #1
to None" made the summary check reject the day. The stores were rebuilt from the
same graphs (no GPU); every v2 score is unchanged.

| Wearer | Days compacted | Runs deleted | Summaries written |
|---|---|---|---|
| A2_ALICE | 4/4 | 1,313 | 510 |
| A3_TASHA | 4/4 | 1,004 | 437 |
| A4_LUCIA | 4/4 | 966 | 432 |
| A5_KATRINA | 4/4 | 691 | 364 |
| A6_SHURE | 4/4 | 680 | 432 |

E5 is now a valid PASS: 0-point drop, against a ≤ 15-point bar. The size saving
is small because compaction replaces state runs with summaries but keeps the
evidence crops, which are 69 % of the store (§4).

## 6. Cost

| Run | GPU-h | GPU floor | Estimate |
|---|---|---|---|
| v1 (60 segments) | 3.78 | $3.03 | ~$4.5 |
| v2 total (120 segments, includes v1) | 8.01 | $6.41 | $9.61 at ×1.5 overhead; Modal billing implies ≈ ×1.8 |

Stage split (v2): VGGT 5.16 h, preprocess 2.07 h, detection and lifting 2.84 h.
Modal bills an L4 GPU.

## 7. Bugs found

| # | Where | Bug | Effect | Status |
|---|---|---|---|---|
| 1 | `scripts/egolife_eval.py` | `--execute` never ingested: `run_pipeline` now needs `--download` | Every store empty, abstention looked perfect | Fixed `fac8db3`; graphs recovered by replay, no GPU re-run |
| 2 | `src/aegis/evaluation/egolife.py` `score_query` | A missed room-level query was left unscored instead of wrong | Inflated room accuracy | Fixed `f647474` |
| 3 | `egolife_eval` cost report | Reports $0 under `--no-upload` | Cost invisible | Worked around: `scripts/heldout_cost.py` reads stage times from the volume |
| 4 | Segment ids and caption folders | Not participant-aware: wearers collided | Cross-wearer overwrites | Fixed (ids `egolife_<wearer>_d<day>_s<seg>`) |
| 5 | `HomeStore.states_as_of` | Filters state runs by start time only, so a run continuing onto a later day leaks that later sighting into an earlier "as of" view | Answers can see the future | **Open.** Evaluation works around it with per-day snapshots; store needs to clip `end_at`/`last_seen` to the cutoff |
| 6 | `src/aegis/memory/compaction.py` | 10 of 20 days failed: "summary … has empty or unresolved text", caused by event text "moved from X to None" (`reasoning.event_summary`) | Compaction mostly did not happen | **Fixed**; regression test in `tests/test_reasoning.py`; 20/20 days now compact |
| 7 | Pipeline pointmaps | Deleted after detection unless `vggt.keep_pointmaps` | A second detector cannot reuse geometry; SAM3 must rerun VGGT | Open (design) |
| 8 | VGGT weights | Public mirror `wincentIsMe/VGGT-Omega` (sha256 `6742f744…`) differs from the official checkpoint (`c02da418…`) | Every Aegis run so far used the mirror | Open; SAM3 arm pinned to the mirror for a fair comparison |
| 9 | `tests/test_activity` | Depends on a local store | Fails on a clean checkout | Open |

## 8. What the numbers say

1. **The confidence gate is the biggest single loss.** Memory had the right
   place for 19 objects; the app withheld 11 of them as "not confident enough".
   For 8 of the 11, the cause is the identity factor in
   `reasoning.calibrated_confidence`, which is 0 unless the object–anchor
   relation is "certain". The other 3 fell below the threshold on detection
   confidence. This is a fixable design choice, but because this is held-out
   data, any fix must be re-tested on new footage.
2. **Detection limits memory.** 8 objects were never stored. 11 never-mentioned
   objects were invented (small dark rectangles become "watch" or "wallet").
   YOLOE was already rejected as the demo detector (F1 0.097 vs SAM3 0.721,
   `docs/detection_benchmark.md`); the SAM3 arm tests whether that holds here.
3. **"When" answers last-seen, not put-down.** 35/43 answered times fall
   between placement and question: consistent, but a different question from
   the pre-registered one.
4. **Memory persists.** 22/25 objects are still remembered a day later; the
   store grows about 1.8 MB per capture hour; no data leaks between wearers.

## 9. Limits and not run

- n = 43 "where" questions; all six wearers share one house, so this tests new
  people, routes and days, not new homes.
- Not run (need a human or hardware): E7 rooms (contact sheets and template in
  `evaluation/annotations/heldout_rooms.json`), E8 detection boxes, E3 human
  evidence review, E6 end-to-end phone latency, E9 controlled room, E12 soak,
  E14 speech, E15 security, E16 usability, E19 MemPal comparison.
- SAM3 arm: pilot running; results will go in `evaluation/reports/heldout_v2/sam3/`.
