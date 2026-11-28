"""Object-based room typing fallback tests."""

from __future__ import annotations

from aegis.core.models import BoundingBox3D
from aegis.memory.rooms import extract_room_regions

POSES = [
    {
        "frame_id": index,
        "timestamp": float(index),
        "matrix": [
            [1, 0, 0, float(index) * 0.05],
            [0, 1, 0, 0.0],
            [0, 0, 1, 0.0],
            [0, 0, 0, 1],
        ],
    }
    for index in range(6)
]


def _box(label: str, track_id: int, x: float) -> BoundingBox3D:
    return BoundingBox3D(
        frame_id=0,
        timestamp=0.0,
        track_id=track_id,
        label=label,
        confidence=0.9,
        center=(x, 0.0, 0.2),
        size=(0.2, 0.2, 0.2),
        bbox_2d=(0, 0, 10, 10),
    )


def test_object_hints_type_unsigned_room() -> None:
    boxes = [_box("shoes", track, 0.0) for track in range(1, 5)]
    regions = extract_room_regions(
        POSES,
        boxes,
        object_room_hints={"shoes": "Entryway"},
        object_hint_min_votes=3,
    )
    assert regions
    assert regions[0].room_type == "Entryway"
    assert "Entryway" in regions[0].evidence_labels


def test_too_few_hints_keep_room_neutral() -> None:
    boxes = [_box("shoes", track, 0.0) for track in range(1, 3)]
    regions = extract_room_regions(
        POSES,
        boxes,
        object_room_hints={"shoes": "Entryway"},
        object_hint_min_votes=3,
    )
    assert regions[0].room_type == "Room"


def test_landmark_evidence_blocks_object_hints() -> None:
    boxes = [_box("shoes", track, 0.0) for track in range(1, 5)]
    boxes.append(_box("stove", 9, 0.0))
    regions = extract_room_regions(
        POSES,
        boxes,
        object_room_hints={"shoes": "Entryway"},
        object_hint_min_votes=3,
        landmark_min_votes=2,
    )
    assert regions[0].room_type == "Room"
    assert "Stove" in regions[0].evidence_labels


def test_hints_are_opt_in() -> None:
    boxes = [_box("shoes", track, 0.0) for track in range(1, 5)]
    regions = extract_room_regions(POSES, boxes)
    assert regions[0].room_type == "Room"
