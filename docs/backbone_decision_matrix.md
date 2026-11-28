# Perception/geometry backbone — experiment decision matrix

All experiments were scored on hand-labelled GT from **seven** egocentric
datasets (five Aegis demos, an EgoLife stress clip, an 11-minute EgoLife
session). A change was adopted only if it improved metrics across the set.

| Experiment | Metric effect | Decision |
|---|---|---|
| Correct detection eval (stretch transform, prompt-aware GT, exhaustive-only precision) | Long-session in-prompt recall 0.60 vs previous bogus F1 0.057 | **Adopted** (evaluation fix) |
| Object-based room typing hints (generic object→room map from the vocabulary; only when no landmark evidence exists, ≥3 distinct objects) | Room typing accuracy **0.286 → 0.571** across seven datasets; all segmentation / region-recall / room-change metrics unchanged | **Adopted** |
| Extended prompts (+laptop/headphones/phone/chair/…) | 5-video F1 0.721 → 0.698; 3/5 videos regress | Rejected |
| Landmark prompts (27) | F1 0.704 → 0.658; all videos regress | Rejected |
| Landmark prompts min (bed/sofa/TV) | F1 unchanged 0.704; zero landmark detections | Rejected |
| Raw SAM3 threshold 0.1 vs 0.2 | identical F1 0.690 after class thresholds | Rejected |
| Room radius sweep 0.3–2.5 across 7 datasets | shipped 2.5 best aggregate (seg 0.920, change F1 0.714) | Kept |
| Overlapping-window VGGT (60/12) | span 1.78→3.08 m but room seg 0.625→0.624, recall 1/3 unchanged, gravity degraded | Opt-in only, default off |
| Low-slice gravity fallback | broke no-floor test, no metric gain | Reverted |
| SAM2 mask refinement `always` (demo01 + demo03) | anchored instances +2/+1, on-surface +4/+6, but demo03 room GT unchanged (1.0/1.0/1.0) and detections mixed | Rejected as default |

## Adopted change details — object room hints

`RoomMemoryConfig.object_room_hints` maps six generic object classes to room
types (`shoes→Entryway`, kitchenware→Kitchen). `extract_room_regions` uses them
only when a zone has **no** landmark evidence at all and at least three
distinct objects of the hinted class; a single stray object or any landmark
evidence keeps the room neutral. This added typing for demo01 (`Entryway`) and
demo_pots (`Kitchen`) without mis-typing demo04/demo05, which have weak
landmark evidence. Wired through `scene_graph.py` and `workers.py` with
defaults; no per-video settings.

## Why the headline detection metrics did not improve

The hand-labelled GT reveals two dominant causes that no generic threshold or
prompt change addresses:

1. **Geometry on the long capture**: three concatenated clips have
   discontinuous camera origins. Single-window VGGT reconstructs 1.78 m of
   motion with gravity confidence 0.371; segmented windows double the span but
   smear the fused floor cloud (gravity falls back to a prior). Rooms and
   placements cannot be grounded without a reliable trajectory.
2. **Domain shift in perception**: SAM3's five-video F1 is 0.721, but on 704×704
   circular fisheye at 5 FPS it misses bottles/plates/hands and emits large
   person/clothes boxes. Distortion-aware handling or a detector trained on
   fisheye is needed; prompt/threshold changes cannot fix it.

## What is robust today

- Answers never fabricate locations; absent classes abstain honestly.
- Evidence coverage is 100 % on every non-abstaining answer across six
  datasets and all answer paths.
- No crashes or malformed outputs on an 11-minute / 3,343-frame input.
- Cross-session matching, confidence, temporal and activity handlers all
  improved or held on their hand-labelled benchmarks.

## Recommended next work (requires new capability, not tuning)

1. Camera-normalisation stage for fisheye (circle detection + equidistant
   remap) with an A/B on the long EgoLife session and the five demos.
2. Segment-wise reconstruction stored as separate sessions for long captures,
   using the existing live-segment machinery, then cross-session matching to
   join rooms — instead of one global VGGT call.
3. A public detection benchmark with exhaustive boxes (Ego4D VQ2D-style) to
   replace selective hand labels; Ego4D access is still the blocker (P2.6).

Current state: 519 tests pass, ruff clean, all experiments and decisions
committed on `develop`.
