"""Step 4: a carried object keeps where it was last seen resting.

The store attaches ``last_supported`` (pure data). The answer engine uses it
only when ``AnswerPolicy.use_last_supported`` is on; the default reproduces
the v2 answer exactly.
"""

from __future__ import annotations

from aegis.memory.store import open_store
from aegis.nlq import AnswerEngine, AnswerPolicy

T0 = "2026-01-07T10:00:00.000000+00:00"


def _store(tmp_path):
    store = open_store("home01", tmp_path)
    store.insert("room", {"room_id": 1, "label": "Kitchen", "room_type": "Kitchen", "label_source": "auto",
                          "signature": "[]", "created_at": T0, "updated_at": T0})
    store.insert("anchor", {"anchor_id": 7, "canonical": "dining table", "label": "Dining Table #1",
                            "ordinal": 1, "room_id": 1})
    store.insert("session", {"session_id": "s1", "started_at": T0, "ended_at": "2026-01-07T10:05:00.000000+00:00",
                             "time_source": "capture", "ingested_at": T0, "graph_sha256": "x", "keyframe_count": 3})
    store.insert("instance", {"instance_id": 1, "canonical": "keys", "label": "Keys #1", "importance": "normal",
                              "created_at": T0, "observation_count": 6, "last_relation": "carried_by_user",
                              "last_relation_certain": 1, "last_room_id": 1,
                              "last_seen_at": "2026-01-07T10:03:00.000000+00:00", "last_confidence": 0.9})

    def run(run_id, relation, anchor, start, end, conf):
        store.insert("state_run", {"run_id": run_id, "instance_id": 1, "session_id": "s1", "relation": relation,
                                   "relation_certain": 1, "anchor_id": anchor, "room_id": 1,
                                   "start_at": f"2026-01-07T10:0{start}:00.000000+00:00",
                                   "end_at": f"2026-01-07T10:0{end}:00.000000+00:00",
                                   "observation_count": 3, "confidence": conf})

    run(1, "on_surface", 7, 0, 1, 0.8)
    run(2, "carried_by_user", None, 2, 3, 0.9)
    return store


def test_store_attaches_last_supported_to_carried_states(tmp_path) -> None:
    store = _store(tmp_path)
    (state,) = store.states_as_of("2026-01-07T10:04:00+00:00")
    assert state["relation"] == "carried_by_user"
    support = state["last_supported"]
    assert support["anchor_label"] == "Dining Table #1"
    assert support["relation"] == "on_surface"
    assert support["room_label"] == "Kitchen"
    # Before the pick-up the object is simply on the table: nothing attached.
    (earlier,) = store.states_as_of("2026-01-07T10:01:30+00:00")
    assert earlier["relation"] == "on_surface" and "last_supported" not in earlier
    store.close()


def _memory(state):
    return {"latest_objects": [{**state, "is_active_view": False}], "dataset_id": "home01"}


def test_default_policy_keeps_the_v2_answer(tmp_path) -> None:
    store = _store(tmp_path)
    (state,) = store.states_as_of("2026-01-07T10:04:00+00:00")
    result = AnswerEngine().ask("where are my keys?", _memory(state))
    assert "carrying your keys" in result.answer
    assert result.anchor_label is None
    store.close()


def test_last_supported_policy_names_the_place(tmp_path) -> None:
    store = _store(tmp_path)
    (state,) = store.states_as_of("2026-01-07T10:04:00+00:00")
    engine = AnswerEngine(policy=AnswerPolicy(use_last_supported=True))
    result = engine.ask("where are my keys?", _memory(state))
    assert not result.abstained
    assert result.answer.startswith("I last saw you pick up your keys from Dining Table #1")
    assert "haven't seen where you put them" in result.answer
    assert result.anchor_label == "Dining Table #1"
    assert result.room_label == "Kitchen"
    store.close()


def test_in_view_carried_object_is_still_held(tmp_path) -> None:
    store = _store(tmp_path)
    (state,) = store.states_as_of("2026-01-07T10:04:00+00:00")
    engine = AnswerEngine(policy=AnswerPolicy(use_last_supported=True))
    memory = {"latest_objects": [{**state, "is_active_view": True}], "dataset_id": "home01"}
    result = engine.ask("where are my keys?", memory)
    assert "pick up" not in result.answer
