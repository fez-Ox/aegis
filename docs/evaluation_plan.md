# Aegis Evaluation Plan (FYP-2)

This document sets out **what** Aegis must be evaluated on, **how** each
evaluation is run, and **why** it matters. It is the working checklist for FYP-2.

It draws on:

- the FYP-1 final report:
  - Success Criteria SC1–SC9 (Ch. 1);
  - NFRs and acceptance checks AC-01–AC-35 (Ch. 4);
  - testing (Ch. 8);
  - the FYP-2 plan (Ch. 10);
- the mid report's room metrics;
- `docs/evaluation_suite.md`, which holds the full protocol details.

When this plan and `evaluation_suite.md` differ on a protocol detail,
`evaluation_suite.md` is correct. This document decides what gets done, in what
order, and against which threshold.

---

## 0. Ground rules (apply to every evaluation)

1. **Measured vs. unmeasured.** A number counts as a result only when a
   committed script produced it from data, and the result file carries a
   provenance header. That header is `scripts/_evidence.py` for the scripts and
   the harness's own header for `aegis.evaluation.*`. It records the commit,
   config hash, hardware, `--laptop`/`--phone` and operator. Anything else is
   labelled *unmeasured*.
2. **Freeze before scoring.** For each held-out set (`demo05`, the EgoLife bank,
   the pilot logs), freeze the config, prompts, thresholds and query bank
   *before* looking at the scores. Record the SHA-256. Do not tune after
   looking. If you must change something, start a new frozen version and report
   both.
3. **Ground truth is independent of Aegis.** Never write ground truth by copying
   Aegis's output (anchor names, room IDs, event times). Use hand annotation,
   caregiver logs, measurements or third-party captions.
4. **Report denominators and intervals.** Give every proportion as `k/n`, plus a
   95% Wilson interval. Small samples are weak evidence: 7/10 correct is
   0.70, but the interval is [0.40, 0.89], which does not convincingly clear a
   70% bar. **Use n ≥ 30 per headline metric**; 35/50 gives [0.56, 0.81].
5. **NOT RUN is never zero.** A tier or metric without ground truth is reported
   as `NOT RUN` or `NOT IMPLEMENTED`.
6. **Failures are results.** Report misses with a failure taxonomy (Section 6).
   A negative result with a clear cause is more defensible than a polished
   number with no ground truth.

---

## 1. Where we stand at the end of FYP-1

| Already measured | Result | Source |
|---|---|---|
| Unit/integration tests | 451 pass, 79% line coverage (floor 75%) | `uv run pytest` |
| Detector A/B (hand-labelled frames) | SAM 3 F1 0.721 (P 0.718, R 0.724) vs. YOLOE 0.097; 3.3 FP/image | `scripts/detector_bench.py` |
| Memory compaction (schema 1 → 2) | demo04 7.2×, demo03 5.7×; 100% last-known retention | `evaluation/memory_audit.py` |
| Storage projection | 13.51 → 2.11 MiB/h (linear projection, not a long run) | `scripts/measure_store_growth.py` |
| End-to-end run (CPU, 79 frames) | VGGT 831 s / detect+lift 27 s / deploy 8 s, one run | `scripts/run_e2e.py` |
| EgoLife 7-day study | 74 segments, $8.71; 12/12 instances persist 1–4 days; full history never beats 24 h ablation | `scripts/egolife_eval.py` |
| GPU cost | 0.086 GPU-h ≈ $0.069 per 5-min segment (L4) | EgoLife run |
| Ego4D readiness | NO_GO (0/100 usable, ~10.8 weeks of prerequisites) | `evaluation/option_c.py` |

The acceptance tally is **7 pass, 10 partial, 1 fail (AC-20) and 17 not run**.
Everything below exists to move the 17 not-run and 10 partial checks into the
measured column.

### Targets that must be agreed with the supervisor first

| Topic | Report (SC/NFR) | Harness (`demo05.yaml` / suite) | Proposal |
|---|---|---|---|
| Spatial query accuracy | SC1 ≥ 70% "where" correct | `query_accuracy` ≥ 0.80 (instance + anchor + room + relation, stricter) | Report both. Pass/fail uses **SC1 (70%)**; the 0.80 grounded figure is a stretch target. |
| Latency | SC4/NFR-P1 ≤ 5 s p95 **end-to-end** (query → displayed) | p95 < 500 ms on the **HTTP route** | They measure different things. Report both, and pass/fail on 5 s end-to-end. |
| Detection | none in SC | F1 ≥ 0.80 | The bench gives 0.721 today. Either accept a lower target or report it as a known gap. |
| Room metrics | SC9: seg ≥ 0.90, change F1 ≥ 0.70, correct-room ≥ 0.90 | same | Keep these. Room-region P/R is reported with no target. |

---

## 2. Evaluation inventory: what, why, how

Each entry gives the requirement it closes, why it matters, how to run it, the
threshold, and its dependency or FYP-2 task (P-numbers from report Ch. 10).

### E1. Spatial retrieval accuracy: "Where is my X?"
- **Closes:** SC1, NFR-P4, AC-09 (also feeds AC-11 and AC-14).
- **Why:** this is the core promise of the product. If "where" answers are
  wrong, nothing else matters. A wrong confident location is worse than no
  answer for a person with memory impairment.
- **How:**
  1. Annotate the held-out `demo05` clip using the templates in
     `evaluation/templates/`: `queries.jsonl`, `rooms.json`, `events.jsonl`,
     `detections.jsonl`, `persistence.jsonl`, plus the `annotation_guide.md`.
  2. Run the pipeline on `demo05` without changing config.
  3. Score with `uv run python -m aegis.evaluation.run --config evaluation/configs/demo05.yaml`.
  4. Ask ≥ 30 "where" queries, not the 10 in AC-09. Use the real API route
     (`query.mode: api`).
- **Metrics:**
  - Top-1 correct place;
  - grounded accuracy (instance + anchor + room + relation);
  - Recall@3 and MRR (the app shows up to 3 candidates);
  - per-object breakdown.
- **Threshold:** ≥ 70% Top-1 (SC1).
- **Ablations:** `full`, `no_persistence`, `no_memory` and `no_rooms`. These
  show *which* component the score depends on.
- **Depends on:** P2.5 (demo05 annotation). Current status is `NOT_READY`.

### E2. Temporal retrieval: "When did I…?", "What did I do?"
- **Closes:** SC2, NFR-P4, AC-10.
- **Why:** caregivers and patients ask about *events*, such as "did I take my
  pills?" or "when did I last have my keys?". Spatial memory alone does not
  answer these.
- **How:**
  1. Implement temporal intent first (P1.1).
  2. Build a bank of ≥ 30 when/what queries, including relative expressions
     ("yesterday", "this morning", "two days ago"), with ground truth from the
     event annotations or session log.
  3. Score the time window with the configured tolerance and score the event
     identity.
  4. On EgoLife, use tiers T3 (coarse time) and T4 (exact-timestamp oracle);
     see `evaluation_suite.md` §15.
- **Metrics:**
  - accuracy;
  - Cue-Filter Precision (T3);
  - Temporal-Index Accuracy (T4);
  - parse accuracy of relative expressions.
- **Threshold:** ≥ 60% (SC2).
- **Depends on:** P1.1. Not implemented yet.

### E3. Evidence grounding
- **Closes:** SC5, FR5.4, AC-11, AC-14, NFR-U2.
- **Why:** an answer without evidence cannot be checked by a caregiver.
  Grounding is the main defence against hallucination.
- **How:**
  1. For every non-abstaining answer from E1 and E2, check that it cites a
     stored observation: an evidence crop or frame ref, a timestamp, an anchor
     and a room.
  2. Check that the cited evidence actually supports the answer, by human
     review of a ≥ 30 sample.
  3. For AC-14, also check that the answer text is ≤ 2 short sentences.
- **Metrics:**
  - evidence coverage (% of answers with evidence);
  - evidence correctness (% where the evidence matches the claim);
  - answer length compliance.
- **Threshold:** 100% coverage of non-abstaining answers.
- **Depends on:** P1.4.

### E4. Safe failure, abstention and freshness
- **Closes:** SC6, FR5.5, AC-12 (already passing on unit tests), AC-28,
  NFR-R3.
- **Why:** a dementia assistant that invents a location erodes trust and can
  cause distress. "I haven't seen it since Tuesday" is the correct behaviour.
- **How:**
  - **Unanswerable queries:** ≥ 20 objects never observed (`keys`, `wallet`,
    `medication`, and invented items). Expect `found: false` or "not sure".
  - **Stale objects:** objects last seen > 6 h ago. The answer must say "last
    seen at X, at time T" and must not present it as current (AC-28).
  - **Unobserved moves** (pilot study, E10): the answer must express
    uncertainty.
  - **Calibration:** after P1.2, plot confidence against accuracy and choose
    the abstention threshold on a *dev* split, never on the test split.
- **Metrics:**
  - abstention precision and recall;
  - False-Confidence Rate (wrong `direct` answers);
  - false-found rate;
  - false-not-found rate;
  - Expected Calibration Error (once calibrated).
- **Thresholds:**
  - ≥ 80% correct abstention (AC-12);
  - false-found ≤ 0.05;
  - zero confident stale answers.
- **Depends on:** P1.2 (calibration) and P1.3 (freshness).

### E5. Accuracy retained after compaction
- **Closes:** SC3, FR4.1–4.5, AC-07, AC-08, AC-23, AC-35.
- **Why:** memory must stay bounded on a phone or laptop for months. That only
  works if summarising old days does not destroy the answers.
- **How:**
  1. Run the E1/E2 query banks on the uncompacted store.
  2. Force compaction (old days become summaries, then weekly and monthly
     roll-ups) and re-run the same banks.
  3. Check that every answer served from summaries carries `tier` /
     "summarised" (AC-23).
  4. Re-run the failed-verification case (AC-35, already passing).
- **Metrics:**
  - accuracy before and after, with the point drop;
  - last-known-state retention;
  - % of summary-derived answers labelled;
  - bytes before and after.
- **Threshold:** drop ≤ 15 points (SC3); 100% labelled (AC-23).
- **Tool:** `evaluation/memory_audit.py` (now uses auto-generated probes;
  replace them with the human query banks).

### E6. Latency
- **Closes:** SC4, NFR-P1, AC-19 (and P2.8).
- **Why:** a user with memory impairment may forget the question if the answer
  takes too long. Five seconds is the agreed ceiling.
- **How:**
  - **Server:** 1 warm-up, then ≥ 100 requests on the real FastAPI route
    (`latency_requests: 100` in the config). Report p50, p95, max and errors.
  - **End-to-end:** from the app, time query submit → answer displayed for
    ≥ 30 queries. Repeat for text and speech, on Wi-Fi and on mobile data, and
    with a cold vs. warm Modal container.
  - Re-measure at day 7 / day 30 of the pilot to show latency does not grow
    with the store.
- **Metrics:** p50, p95 and max per condition. Report cold-start separately,
  never averaged in.
- **Threshold:** p95 ≤ 5 s end-to-end; p95 < 500 ms server-side as a target.
- **Gap:** there is no end-to-end timing script yet. Add app-side timestamps
  or a small client script.

### E7. Room-level spatial memory
- **Closes:** SC9, FR3.4, FR3.6, FR5.6, AC-22 (AC-31 and AC-32 already pass).
  These are also the mid report's four room metrics.
- **Why:** "it's in the kitchen" is how people actually look for things. If
  rooms are wrong, every room-constrained answer is wrong.
- **How:**
  1. Annotate room intervals and transitions:
     `{"rooms": [{"name", "intervals"}], "transitions": [{"t"}]}`.
  2. Run `uv run python scripts/evaluate_rooms.py --dataset-id <id> --ground-truth data/<id>/rooms_ground_truth.json --laptop ... --phone ...`.
  3. For the correct-room query rate, rename the rooms to the ground-truth
     names through the API, then ask room-constrained queries.
  4. Map predicted room IDs to ground-truth rooms by maximum frame agreement
     (`Room #2` does not have to equal GT room 2).
- **Metrics:**
  - keyframe room segmentation accuracy;
  - room-change event F1 (±1 s);
  - correct-room query rate;
  - room-region precision/recall (Hydra-style).
- **Thresholds:** segmentation ≥ 0.90, change F1 ≥ 0.70, correct-room ≥ 0.90.
- **Depends on:** the TC12 fix (scale-relative room linking, defect D-6) and
  P2.3. **Run this after the fix, then run it again on multi-session data.**
  Room identity across sessions was the main failure on EgoLife.

### E8. Perception: detection, tracking, events, keyframes, placements
- **Closes:** AC-02, AC-04, AC-05, and the hand-contact decision (M6).
- **Why:** memory is only as good as what it sees. These metrics locate a
  retrieval failure: it was a missed detection, an identity switch, or a missed
  pickup.
- **How and metrics:**

| Sub-eval | Script | Ground truth | Metric | Threshold |
|---|---|---|---|---|
| Detection (held-out) | `aegis.evaluation.run` on demo05 | `detections.jsonl` | P / R / F1 at IoU 0.5, per-class AP | F1 ≥ 0.80 (harness) |
| Tracking | same | instance IDs in annotations | IDF1, ID switches, MOTA, fragmentation | IDF1 ≥ 0.75 |
| Keyframes | `scripts/evaluate_keyframes.py` | `scene_changes.json` | % of known changes kept | ≥ 80% (AC-02) |
| Placements | `scripts/evaluate_placements.py` | `placements.json` | last-known anchor accuracy, duplicate-identity rate | ≥ 70%, dup ≤ 20% (AC-04) |
| Activity order | `scripts/evaluate_activity_order.py` | `actions.json` | % of events matched in order and time (±2 s) | ≥ 70% (AC-05) |
| Hand contact | `scripts/evaluate_hand_contact.py` | `hand_events.json` | pickup/putdown recall (±1 s) | if recall < 0.7, evaluate a dedicated hand-object detector |

- **Notes:**
  - Hands are excluded from detection scores.
  - HOTA is *not* approximated; export MOT files for TrackEval if needed.
- **Depends on:** P2.2 (placement and activity ground truth).

### E9. Controlled room (geometry ground truth)
- **Closes:** P2.4. Supports FR3.1/3.2 and the claim "anchors and relations are
  right".
- **Why:** this is the only way to check the 3D layer against a tape measure.
  Monocular VGGT is scale-ambiguous, so raw metric error would be misleading.
- **How:**
  1. Set up one room with a floor grid and a known-size reference object.
  2. Place 5–10 objects covering `inside`, `on_surface`, `on_floor` and
     `carried_by_user`. Measure each object 3 times and take the median.
  3. Fit a Umeyama similarity transform from predicted to measured positions,
     then run `aegis.evaluation.controlled_room`.
- **Metrics:**
  - scale-aligned centre error (mean, median, p95);
  - fitted scale factor;
  - relation, anchor and room accuracy.
- **Thresholds:**
  - mean error ≤ 0.30 m;
  - relation ≥ 0.80, anchor ≥ 0.80, room ≥ 0.90.
- **Status:** the harness exists. Nothing has been recorded yet.

### E10. Long-term persistence
- **Closes:** P2.7 and the report's "memory across days" claim. Extends the
  EgoLife result.
- **Why:** this is the thesis claim. Unlike a captioning diary, Aegis keeps
  object state across days. EgoLife showed the store *retains* instances,
  but it did not show that long history *helps answering*. That gap must be
  closed or honestly reported.
- **How (7-day pilot; 30-day if time allows):**
  1. Use one home, 2–3 rooms and 8–12 objects. Record one 15–30 min walkthrough
     per day plus event clips.
  2. Collect ground truth independently of Aegis:
     - a fixed object inventory;
     - a caregiver move log (time, object, from, to, observed or not);
     - a morning and evening verification walk.
  3. Collect ≥ 20 logged moves and ≥ 100 query opportunities.
  4. Cover the cases in `evaluation_suite.md` §7.4: static and occluded,
     observed move, **unobserved move**, removed from home, similar duplicates,
     cross-room carry, re-observation after days, room rename.
  5. Re-run EgoLife with the tiered protocol (T1–T4), the `recency_only`,
     `salience` and `full` rankers, and the 24 h ablation. Add an enrolled
     personal item so that T1 can run.
- **Metrics:**
  - persistence recall at 1, 7 and 30 days;
  - observed-move accuracy;
  - unobserved-move calibration;
  - identity precision;
  - false-merge rate;
  - false-found and false-not-found rates;
  - query accuracy;
  - storage slope;
  - latency at day N;
  - a survival curve of recall against gap length.
- **Thresholds:**
  - persistence recall ≥ 0.90 at 1 day, ≥ 0.85 at 7 days;
  - false-merge ≤ 0.02;
  - unobserved-move calibration ≥ 0.90.
- **Falsified if:**
  - recall falls below target;
  - false merges exceed 2%;
  - a confident current location is given after an unobserved move;
  - a removed object is still reported as present;
  - storage or latency grows without bound.
- **Needs instrumentation:** `session_id`/`capture_day`, a `moved_unobserved`
  event and an `as_of` query (see suite §7.7). `states_as_of` already exists
  in `HomeStore`.

### E11. Dataset/home isolation (leakage)
- **Closes:** a privacy and safety property implied by NFR-S2 and FR8.
- **Why:** answering from another resident's memory is worse than saying "I
  don't know".
- **How:** the harness `leakage` block probes each dataset with labels unique to
  the others, plus `keys`, `wallet`, `glasses`, `medication` and `phone`.
- **Metric and threshold:** leakage rate = **0**.

### E12. Reliability and live ingestion
- **Closes:** NFR-R1, NFR-R2, NFR-P2, AC-01, AC-03, AC-21, AC-27, AC-29, AC-33
  (P2.1).
- **Why:** a wearable capture runs unattended for hours. A crash or silent
  stall means lost memory the user doesn't know about.
- **How:**

| Test | Procedure | Pass |
|---|---|---|
| 1-hour soak (AC-33, NFR-R1) | Stream from the phone for 60 min on the real pipeline; log the backlog every 10 s | No crash; no stall > 30 s |
| 5-min capture (AC-01) | Stream 5 min | All frames timestamped; ≥ 1 fps |
| 10-min backlog (NFR-P2) | Stream 10 min and track the unprocessed backlog | Backlog ≤ 30 s |
| Disconnect (AC-03) | Physically cut Wi-Fi for 10 s mid-stream | Gap recorded; resumes within 15 s without restart |
| Engine pause (AC-29) | Pause the memory engine for 10 s | Frames buffered; backlog recovers within 15 s |
| Capture pause (AC-21) | Pause capture for 30 s | No frames stored; gap logged; resumes |
| Crash recovery (AC-27, NFR-R2) | `kill -9` during ingestion, then restart | Store consistent; loss ≤ 1 min of data |

- **Gap:** there is no soak or log script yet. Write a small driver that
  records backlog, memory use and errors over time to a CSV.

### E13. Storage growth under retention
- **Closes:** NFR-P3, AC-07 (currently synthetic or projected).
- **Why:** the projection is linear from short clips, and it must be replaced
  by a real long-run measurement.
- **How:** during the E10 pilot, log store bytes (SQLite file, crops) per day
  after compaction. Fit a slope and report it. Also run
  `scripts/measure_store_growth.py --days 30` as the synthetic comparison.
- **Metrics:** bytes per day and slope; bytes per hour of capture; crop share.
- **Threshold:** sublinear or bounded growth after the 3-day window.

### E14. Speech input
- **Closes:** AC-13, FR6.1/6.2 (and AC-24 speech-only flow).
- **Why:** speech is the natural input for older users, but it is best-effort
  (NFR-U4). We need to know how often it breaks the query.
- **How:**
  1. Have ≥ 3 speakers say the same ≥ 10 queries, including accented English,
     on the phone's on-device ASR.
  2. Compare each transcript with its reference text.
  3. Compare the speech answer with the typed answer for the same query.
- **Metrics:**
  - word error rate (WER);
  - % of transcripts accurate enough to give the same answer;
  - speech/text answer agreement.
- **Threshold:** transcription accuracy ≥ 80% (AC-13); report WER as well.

### E15. Security, privacy and access control
- **Closes:** SC7, NFR-S1–S5, AC-16, AC-17, AC-18, AC-20, AC-26, AC-30
  (P1.7, P1.8).
- **Why:** this is a continuous camera inside a private home, used by
  vulnerable people. Access control and deletion are ethical requirements,
  not features.
- **How:**

| Check | Procedure | Pass |
|---|---|---|
| Invalid credentials (AC-16) | 5 bad logins | 100% denied; username, timestamp and result logged |
| Revocation (AC-17) | Revoke during a session | New requests denied |
| Audit (AC-18) | 5 caregiver actions | All appear in the user's access log |
| Scope (AC-26) | 3 in-scope and 2 out-of-scope requests, including a raw-video route | In-scope succeed; out-of-scope rejected |
| Encryption/deletion (AC-20) | Inspect the store at rest; trigger full delete; inspect the DB | AES-256 at rest; TLS in transit; no rows or crops remain |
| Raw-frame retention (AC-30) | Inspect storage 24 h after a session | No raw frames older than 24 h |
| CORS | Request from an unlisted origin | Blocked |

- **Extra:** run a short OWASP-style API check:
  - unauthenticated access to every route;
  - path traversal on the evidence/crop routes;
  - an oversized upload.
- **Depends on:** P1.7 and P1.8. Currently fails (AC-20) or has not been run.

### E16. Usability and accessibility
- **Closes:** SC8, NFR-U1, NFR-U3, AC-15, AC-24.
- **Why:** the target users are older adults and caregivers. A correct answer
  the user can't find or read is a failure.
- **How (only after ethics approval; healthy volunteers, no patients):**
  1. Recruit ≥ 5 first-time participants. Each asks one query unaided by
     speech or text (AC-15), then completes 3–5 scripted tasks: ask a
     question, read the evidence, check the timeline, and, as a caregiver,
     enroll an item.
  2. Run the System Usability Scale (SUS) questionnaire after the session.
     This is an addition the report does not require, but it is a standard and
     comparable number.
  3. Check accessibility: 3 text sizes; WCAG AA contrast ≥ 4.5:1 with a
     contrast checker on every screen; screen-reader labels on the main
     controls.
- **Metrics:**
  - time to first answer;
  - task completion rate;
  - error count;
  - SUS score;
  - contrast ratios.
- **Thresholds:**
  - ≤ 60 s to first answer (NFR-U1);
  - 5/5 participants unaided (SC8);
  - contrast ≥ 4.5:1;
  - SUS ≥ 68 (industry average) as a proposed target.

### E17. Cost and resource use (added)
- **Why:** the system must be affordable for a family to run, and the
  examiners will ask.
- **How:** from Modal billing and the run logs, report:
  - GPU-hours and $ per hour of capture;
  - CPU-fallback time per frame;
  - phone battery drain per hour of streaming;
  - network upload MB per hour.
- **Known now:** $0.069 per 5-min segment (≈ $0.83 per hour of capture on an
  L4).
- **Missing:** battery and bandwidth have not been measured.

### E18. Software quality (continuous)
- **Why:** regressions in memory logic are silent until a query fails.
- **How:** CI on every push:
  - `uv run pytest` (451 tests);
  - coverage ≥ 75%;
  - Ruff lint and format;
  - Flutter widget tests (14 Patient, 11 Caregiver).
- **For each FYP-2 package:** add at least one test or evaluation script that
  produces its result (report Ch. 10 rule).

### E19. External comparison: MemPal (Maniar et al., IUI '25)
- **Why:** MemPal is the closest prior system and is already cited in Ch. 2
  (`mempal2025`). Like Aegis, it uses a wearable egocentric camera, answers
  "where are my X?", localises rooms from a home tour, and has an "I'm not sure"
  fallback. Examiners will ask how Aegis compares. MemPal stores a *text diary*
  (GPT-4V captions in a vector DB). Aegis stores a *room–anchor–object scene
  graph with state runs*. That difference is the thesis, so it has to be shown
  on data.
- **What we can and cannot compare:** MemPal is closed (GPT-4V, no released
  code or data), and its user study had N = 15 older adults with ethics
  approval. We cannot re-run MemPal, and we must not claim to beat their user
  study. We *can*:
  1. compare against their published numbers using **their protocol**;
  2. compare against a **MemPal-style baseline on our own data**.

#### E19a. Published-number comparison (same protocol, different homes)

Use MemPal's object-finding protocol (their §5.1):
- **Objects:** their 20 objects, with substitutes where needed: folder, cup,
  phone, bottle, medication, glasses, headphones, book, charger, remote, ID
  card, ring, wallet, watch, magnifying glass, tape, scissors, ruler, mouse,
  keys.
- **Placement:** half hidden and half visible, spread evenly across rooms. The
  wearer places them while recording.
- **Retrieval:** query every object about 40 minutes later.
- **Scoring:** label each answer with MemPal's four categories. Two annotators
  label independently, without knowing which condition they are scoring.

| MemPal measure | MemPal result | Aegis equivalent | Aegis eval |
|---|---|---|---|
| Correct audio answer (room + background right) | 72% (66/92) | Top-1 correct place | E1 |
| Incorrect location (object right, room wrong) | 22% | `WRONG_ROOM` | E1/E7 |
| Object misidentified | 24% | `ID_SWITCH` / `FALSE_MERGE` / wrong label | E8 |
| No object detected | 12% | `MISS_DET` | E8 |
| Room localisation accuracy | 78% | keyframe room segmentation accuracy | E7 |
| Query latency (voice in → audio out) | mean 2.17 s (SD 0.68), n = 204 | end-to-end latency; report **mean and SD** too, as well as p95 | E6 |
| SUS | 69.4 (SD 17.3), n = 12 | SUS | E16 |
| Abstention | "I'm not sure" (not scored) | abstention precision/recall | E4 (Aegis scores it, MemPal does not) |

Then **extend the protocol where MemPal stopped**. Their §8.1.2 says
retrieval after only 40 minutes was a limitation, because participants
remembered placing the objects. Re-query the same objects after **1 day and 7
days**, with logged moves in between (E10). This is where a persistent state
graph should beat a caption diary, so it is the comparison that makes the
thesis point.

**Caveats to state in the thesis:**
- The homes, cameras and users are different. MemPal used a 235° neck-worn
  fisheye; Aegis uses a phone.
- MemPal's figures come from a real older-adult study; ours come from
  volunteers.
- The numbers are context only, not a head-to-head result.

#### E19b. MemPal-style baseline on our data (fair head-to-head)

Build a small caption-diary baseline that follows MemPal's documented design
(their §4.3, App. B):
1. Caption keyframes in which a hand is visible with a VLM: hand-held object,
   activity, background.
2. Tag each caption with the current room.
3. Embed the text (MiniLM) and store it with its timestamp.
4. Answer with the most recent exact object match. Otherwise use top-k = 10
   cosine retrieval, then an LLM answers in the form "last seen at [time] in
   [room] near [background]".

Run it and Aegis on the **same frozen frames and the same query banks**:
`demo05`, the EgoLife bank and the E10 pilot. Score both with the same rules.

| Compare | Expected Aegis advantage | Expected baseline advantage |
|---|---|---|
| Top-1 place, same session | anchor and relation precision ("on the desk" rather than "near a figurine") | richer free-text description |
| After 1 day and 7 days, after moves | state runs replace the old location | the diary may return a stale caption |
| Similar duplicates | instance IDs | none (MemPal's 24% misidentified) |
| Unanswerable queries | calibrated abstention | uncalibrated "not sure" |
| Storage per hour and cost per hour | compaction | text is small, but there is a VLM call per batch |

- **Report:** the same metrics as E1, E4 and E10 for both systems, the
  per-category failure counts, and a paired comparison on identical queries
  (McNemar's test on correct/incorrect pairs).
- **Cost:** the baseline needs VLM calls, so budget it the same way as E17.
- **Fallback if time is short:** if the baseline cannot be built, do E19a only
  and say so plainly.

#### Study-design lessons to adopt from MemPal (affects E16)
- **A within-subject baseline beats a SUS score alone.** Run each participant
  with no aid vs. Aegis, in counterbalanced order. Measure:
  - retrieval success within 3 minutes;
  - path length (rooms searched);
  - Raw NASA-TLX;
  - 7-point Likert confidence and recall difficulty.
  With non-normal data, use Friedman and Wilcoxon tests with Bonferroni
  correction (n is small).
- **Report results with all trials included.** MemPal's headline result
  excluded trials where the system answered wrongly (28% of MemPal trials).
  With those trials included, its significance against no aid was lost
  (p = .054). Report **all trials** as the primary result and the filtered
  set only as secondary.
- **Collect the same 7-point Likert items** (helpfulness, ease of use, trust,
  answer length) so the numbers are directly comparable.

---

## 3. Order of work (dependencies)

```
Iteration 3
  P2.5 annotate demo05 ─────────────┬─> E1 spatial ─> E3 evidence ─> E5 compaction drop
  P1.1 temporal intent ──> E2 ──────┘          └─> E4 abstention/calibration (P1.2, P1.3)
  TC12 room-link fix ──> E7 rooms (P2.3)
  E8 perception sub-evals (run on demo05 at the same time as E1)
  E11 leakage (comes free with the demo05 harness run)

Iteration 4
  P1.7/P1.8 auth + encryption ──> E15 security
  P2.1 soak driver ──> E12 reliability ──> E6 latency (P2.8)
  P2.4 controlled room ──> E9
  P2.7 7-day pilot ──> E10 persistence + E13 storage + E6 latency at day N
  Ethics approval ──> E16 usability + E14 speech (same sessions)
  E19a MemPal protocol (run inside E10 pilot setup); E19b baseline after E1 bank is frozen
  E17 cost (from the logs of everything above)
```

The critical path is **annotating demo05**. It unblocks E1, E3, E5, E8 and E11
and the scored half of E4 in one go. Start it first.

---

## 4. Datasets and ground truth

| Dataset | Use | Ground truth | Status |
|---|---|---|---|
| `demo05` (Sort Dirty Clothes) | Held-out test: E1, E3–E5, E8, E11 | Hand annotation (templates in `evaluation/templates/`) | Frozen config; **not annotated** |
| demo01–04, walk01 | Development only (never report test scores on them) | n/a | Used |
| EgoLife A1_JAKE, 7 days | E2 (T3/T4), E10 multi-day | Third-party dense captions; 17-query frozen bank | Run once; re-run with tiers |
| Controlled room | E9 | Tape measure CSV | Not recorded |
| 7-day home pilot | E10, E13, E6 | Caregiver move log + verification walks | Not started |
| Detector bench | E8 detection A/B | `evaluation/annotations/detection_bench.json` | Done |
| Ego4D | Not used (NO_GO) | n/a | Revisit only if access arrives |

Annotation rule: two people annotate a 20% overlap and report agreement
(Cohen's κ for labels, IoU for boxes). Disagreements are resolved before
scoring, never after.

---

## 5. What every result file must contain

- Provenance: commit, dirty flag, config SHA-256, input SHA-256, hardware,
  operator, date.
- The exact command used to reproduce it.
- Each metric as `k/n` with a 95% Wilson interval and its threshold, marked
  PASS, FAIL or NOT RUN.
- Per-item rows (per query, per object) so that failures can be inspected.
- A failure taxonomy count (Section 6).

Write the output to `evaluation/reports/<eval>/summary.{json,md}` and cite it in
the thesis by path and commit.

---

## 6. Failure taxonomy (use the same labels everywhere)

| Code | Meaning |
|---|---|
| `MISS_DET` | Object never detected |
| `ID_SWITCH` / `FALSE_MERGE` | Identity broken / two objects merged |
| `WRONG_ANCHOR` / `WRONG_ROOM` / `WRONG_REL` | Located on the wrong surface, in the wrong room, or with the wrong relation |
| `MISSED_EVENT` | Pickup or placement not detected |
| `STALE_CONFIDENT` | Old location presented as current |
| `FALSE_FOUND` / `FALSE_NOT_FOUND` | Hallucinated presence / missed presence |
| `PARSE` | Query or time expression misunderstood |
| `ASR` | Speech transcription error caused the wrong answer |
| `COMPACTION_LOSS` | Correct before compaction, wrong after |

---

## 7. What we will not claim

- Clinical benefit or safety for people with dementia (no patient study).
- Generalisation beyond the annotated clips, the pilot home and EgoLife.
- Metric 3D accuracy without the controlled-room scale check.
- A public-benchmark score (Ego4D is NO_GO).
- Any number from a readiness report, a projection or a single run presented as
  a measurement.

---

## 8. Acceptance-check map

| AC | Eval | | AC | Eval | | AC | Eval |
|---|---|---|---|---|---|---|---|
| 01 | E12 | | 13 | E14 | | 25 | E2 (timeline vs. session log) |
| 02 | E8 | | 14 | E3 | | 26 | E15 |
| 03 | E12 | | 15 | E16 | | 27 | E12 |
| 04 | E8 | | 16 | E15 | | 28 | E4 |
| 05 | E8 | | 17 | E15 | | 29 | E12 |
| 06 | ✅ pass | | 18 | E15 | | 30 | E15 |
| 07 | E5 / E13 | | 19 | E6 | | 31 | ✅ pass |
| 08 | E5 | | 20 | E15 (fail now) | | 32 | ✅ pass |
| 09 | E1 | | 21 | E12 | | 33 | E12 |
| 10 | E2 | | 22 | E7 | | 34 | ✅ pass (re-check in E10) |
| 11 | E3 | | 23 | E5 | | 35 | ✅ pass |
| 12 | E4 (✅ unit) | | 24 | E14 / E16 | | | |

SC map:

| Success criterion | Eval |
|---|---|
| SC1 | E1 |
| SC2 | E2 |
| SC3 | E5 |
| SC4 | E6 |
| SC5 | E3 |
| SC6 | E4 |
| SC7 | E15 |
| SC8 | E16 |
| SC9 | E7 |
