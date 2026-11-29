from aegis.evaluation import heldout as h


def test_wilson_matches_eval_plan_examples() -> None:
    assert h.wilson(7, 10) == (0.397, 0.892)
    assert h.wilson(35, 50) == (0.562, 0.809)
    assert h.wilson(0, 0) is None


def test_place_hit_uses_class_name_and_exact_room() -> None:
    table = ["table", "desk"]
    assert h.place_hit("Dining Table #3", "Room #1", table, None)
    assert not h.place_hit("Bed #2", "Room #1", table, None)
    assert not h.place_hit(None, "Kitchen", table, None)
    assert h.place_hit("Desk #4", "Kitchen", None, "Kitchen")
    assert not h.place_hit("Desk #4", "Room #2", None, "Kitchen")
    assert not h.place_hit("Desk #4", "Room #2", None, None)


def test_ranked_recall_and_reciprocal_rank() -> None:
    cands = [{"anchor_label": "Bed #1"}, {"anchor_label": "Desk #2"}, {"anchor_label": "Chair #1"}]
    hits = h.ranked_hits(cands, ["desk"], None)
    assert hits == [False, True, False]
    assert not h.recall_at(hits, 1) and h.recall_at(hits, 3)
    assert h.reciprocal_rank(hits) == 0.5
    assert h.reciprocal_rank([False]) == 0.0


def test_where_code_taxonomy() -> None:
    assert h.where_code(True, True, {"abstained": True}, None) == h.WITHHELD
    assert h.where_code(False, False, {"abstained": True}, None) == h.MISS_DET
    assert h.where_code(False, True, {"abstained": True}, None) == h.FALSE_NOT_FOUND
    assert h.where_code(True, True, {"abstained": False, "correct": True}, None) is None
    assert h.where_code(False, True, {"abstained": False, "correct": False, "room_label": "Room #2"}, "Kitchen") == h.WRONG_ROOM
    assert h.where_code(False, True, {"abstained": False, "correct": False}, None) == h.WRONG_ANCHOR


def test_time_checks() -> None:
    t = "2026-01-07T12:18:33+00:00"
    assert h.within("2026-01-07T12:20:00+00:00", t, 120)
    assert not h.within("2026-01-07T12:21:00+00:00", t, 120)
    assert not h.within(None, t, 120)
    assert h.between("2026-01-07T12:25:00+00:00", t, "2026-01-07T12:30:00+00:00")
    assert not h.between("2026-01-07T12:10:00+00:00", t, "2026-01-07T12:30:00+00:00")


def test_stale_confident_requires_old_sighting_without_a_time() -> None:
    asked = "2026-01-08T12:30:00+00:00"
    old = "2026-01-07T12:00:00+00:00"
    assert h.stale_confident({"abstained": False, "last_seen_wallclock": old, "answer": "It's on Desk #1."}, asked)
    assert not h.stale_confident({"abstained": False, "last_seen_wallclock": old, "answer": "Last seen 1 day ago on Desk #1."}, asked)
    assert not h.stale_confident({"abstained": False, "last_seen_wallclock": "2026-01-08T12:20:00+00:00", "answer": "On Desk #1."}, asked)
    assert not h.stale_confident({"abstained": True}, asked)


def test_abstention_rates() -> None:
    rows = [
        {"kind": "where", "abstained": False, "answer_correct": True},
        {"kind": "where", "abstained": False, "answer_correct": False},
        {"kind": "where", "abstained": True, "answer_correct": False},
        {"kind": "abstain", "abstained": True, "answer_correct": True},
        {"kind": "abstain", "abstained": False, "answer_correct": False},
    ]
    r = h.abstention(rows)
    assert r["abstention_precision"] == (1, 2)
    assert r["abstention_recall"] == (1, 2)
    assert r["false_found"] == (1, 2)
    assert r["false_not_found"] == (1, 3)
    assert r["false_confidence"] == (1, 2)


def test_ece_perfect_and_overconfident() -> None:
    assert h.ece([0.9, 0.9], [True, True])["ece"] == 0.1
    assert h.ece([1.0, 1.0], [False, False])["ece"] == 1.0
    assert h.ece([], [])["ece"] is None


def test_mcnemar_exact() -> None:
    assert h.mcnemar_exact(0, 0) == 1.0
    assert round(h.mcnemar_exact(0, 6), 4) == 0.0312
    assert h.mcnemar_exact(3, 3) == 1.0


def test_latency_percentiles() -> None:
    s = h.latency([float(x) for x in range(1, 101)])
    assert s["p50"] == 50.0 and s["p95"] == 95.0 and s["max"] == 100.0 and s["mean"] == 50.5
    assert h.latency([]) == {"n": 0}
