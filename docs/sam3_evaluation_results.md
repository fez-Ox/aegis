# SAM3 held-out evaluation results (v2) and comparison with YOLOE

Same protocol as `docs/yoloe_evaluation_results.md`: wearers A2–A6, days 2/3/5/6,
20 windows, 120 segments, 208 questions, frozen banks, nothing tuned on held-out
data. The only change is the detector: the pre-registered `config/heldout_sam3.yaml`
(SAM3, 56 text prompts) instead of YOLOE. Every number below is reproducible from
the committed files in `evaluation/reports/heldout_v2/sam3/`.

## Headline

SAM3 does **not** beat YOLOE. "Where" answer accuracy is a statistical tie
(7/43 vs 8/43). SAM3 is significantly worse at keeping its memory right
(memory accuracy 10/43 vs 19/43, p = 0.049) and much worse at saying "not seen"
for things that were never there (49/97 vs 86/97, p < 0.001). SAM3 finds more
objects, including ones the wearer never handled, so the memory confidently
claims to have seen them.

## Paired comparison (same 208 questions, exact McNemar test)

| Question kind | Metric | YOLOE | SAM3 | only YOLOE right | only SAM3 right | p |
|---|---|---|---|---|---|---|
| where (43) | answer accuracy | 8 | 7 | 5 | 4 | 1.00 |
| where (43) | memory accuracy | **19** | 10 | 13 | 4 | **0.049** |
| where (43) | Recall@3 | 30 | 26 | 10 | 6 | 0.45 |
| not seen (97) | correct "not seen" | **86** | 49 | 39 | 2 | **< 0.001** |
| when (43) | within 2 min | 3 | 4 | 2 | 3 | 1.00 |
| stale (25) | correct | 2 | 4 | 2 | 4 | 0.69 |

Source: `evaluation/reports/heldout_v2/sam3/mcnemar_vs_yoloe.json`
(`scripts/heldout_compare.py`).

## SAM3 metric table (95 % Wilson CIs)

| Metric | All | Days 3, 6 (v1 days) | Days 2, 5 (new days) |
|---|---|---|---|
| E1 'where' answer accuracy | 7/43 (16 %, 8–30) | 0/18 | 7/25 (28 %) |
| E1 'where' memory accuracy | 10/43 (23 %) | 0/18 | 10/25 (40 %) |
| E1 Recall@3 | 26/43 (60 %) | | |
| E1 MRR | 0.368 | | |
| E2 'when' within 2 min | 4/43 (9 %) | 4/18 | 0/25 |
| E3 evidence on every answer | 82/82 (100 %) | 38/38 | 44/44 |
| E4 correct 'not seen' | 49/97 (51 %, 41–60) | 7/29 | 42/68 |
| E4 false-found rate | 48/97 (49 %, 40–59) | 22/29 | 26/68 |
| E4 stale-confident | 4/25 (16 %) | | 4/25 |
| E6 server latency p95 | 404 ms (YOLOE 206 ms) | | |
| E11 cross-wearer leakage | 0/120 sessions | | |

Failure taxonomy (where questions plus not-seen): FALSE_FOUND 48,
WRONG_ANCHOR 26, MISS_DET 5, WITHHELD 3, WRONG_ROOM 1, FALSE_NOT_FOUND 1.
False-found is the dominant failure, against 11 for YOLOE.

## Memory footprint and compaction

- Store size after day 6, all five wearers: **23.0 MB for SAM3 vs 18.4 MB for YOLOE**
  (+25 %), because SAM3 keeps more objects and evidence crops.
- Compaction (E5): accuracy 3/34 before and after, 23.0 → 22.1 MB (−4 %), with
  **all 20 wearer-days compacted** after the compaction fix (it failed on 7 of 20
  before). **PASS** for both arms. The size saving is small because evidence crops are
  kept.

## Cost and run notes

- GPU work 11.4 h, $9.09 GPU floor, about $16 billed (Modal L4).
- About $0.13 per segment after the shared-encoder speed-up (detection 1,752 s
  → 171 s per segment on the pilot). Without it the run would have cost about $73.
- The whole run ran inside Modal (`scripts/heldout_remote.py`), so it did not
  depend on the laptop. All 120 segments finished, 0 failed.
- Deviation to note: the shared-encoder path matched the per-prompt path on
  90.8 % of boxes at IoU 0.9 (98.4 % at IoU 0.5) on the pilot, short of the
  99 % bar (`equivalence_pilot.json`). bf16 nondeterminism is the suspected
  cause. The fast-vs-fast noise test that would confirm this was not
  completed. One segment (`egolife_a4_lucia_d3_s00_sam3`) came from the slow
  path.

## Takeaway for the panel

The geometry and memory pipeline is detector-agnostic: swapping in SAM3 needed
no pipeline changes, leaked no sessions and kept evidence on every answer. But
an open-vocabulary detector that finds more is not automatically better for
memory. Over-detection turns into false "I saw it" answers. YOLOE stays the
default detector.

## Blind audit of the "not seen" answer key (added after v2)

A "not seen" question is made when the captions never mention the item in that
hour, but captions are not inventories. All 59 FALSE_FOUND answers (48 SAM3,
11 YOLOE) were exported with the cited frame and object box, shuffled, with
the detector hidden, and labelled by hand
(`scripts/audit_false_found.py`, `evaluation/reports/heldout_v2/audit/`).

| Boxed object really is the item? | SAM3 | YOLOE |
|---|---|---|
| Yes, the answer key was wrong | 10 | 5 |
| No, a real false "found" | 33 | 5 |
| Can't tell | 5 | 1 |

12 questions had the item really present, so they are dropped for **both** arms.
The original answer key is unchanged, and both versions are reported:

| E4 (target) | YOLOE original | YOLOE audited | SAM3 original | SAM3 audited |
|---|---|---|---|---|
| Correct "not seen" (≥ 80 %) | 86/97 (89 %) | 81/85 (95 %) | 49/97 (51 %) | 49/85 (58 %) |
| False found (≤ 5 %) | 11/97 (11 %) FAIL | 4/85 (4.7 %, CI 1.8–11.5) PASS | 48/97 (49 %) | 36/85 (42 %) FAIL |

**Correction (2026-11-30): these audit numbers are provisional.** The first
export matched a store run to its scene-graph run by start time and relation
only. For 15 of the 59 items, another object started a run on the same
keyframe, so the labeller was shown the wrong object. This was an export bug,
not an identity bug in Aegis: the memory did cite a watch, medicine or wallet
instance. An earlier note here said "the cited object was first detected as
something else"; that was wrong and is withdrawn. The matcher now also uses
the object's category, and the 15 frames have been replaced and are being
relabelled. The other 44 labels were checked and showed the right object.
Source: `audited_e4.json` (to be regenerated).
