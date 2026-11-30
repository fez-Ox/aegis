"""The shared-encoder SAM3 path must give exactly what the per-prompt path gives.

Runs on CPU with fake model, processor and tensors (no torch, no weights): the
fake model's output for a batch element depends only on (image, prompt), which
is the property the real speed-up relies on.
"""

from __future__ import annotations

from contextlib import nullcontext
from types import SimpleNamespace

from aegis.core.config import PerceptionConfig
from aegis.perception.detector import Sam3Adapter, expand_vision


class FakeTensor:
    def __init__(self, items):
        self.items = list(items)

    @property
    def shape(self):
        return (len(self.items),)

    def expand(self, n, *rest):
        assert len(self.items) == 1
        return FakeTensor(self.items * n)

    def to(self, *args, **kwargs):
        return self

    def tolist(self):
        return list(self.items)


class FakeOutput(dict):
    def __getattr__(self, key):
        return self[key]


class FakeBatch(dict):
    def to(self, *args, **kwargs):
        return self


class FakeProcessor:
    def __call__(self, images=None, text=None, return_tensors=None):
        batch = FakeBatch()
        if images is not None:
            batch["pixel_values"] = FakeTensor(images)
            batch["original_sizes"] = FakeTensor([[704, 704]] * len(images))
        if text is not None:
            batch["input_ids"] = FakeTensor(text)
            batch["attention_mask"] = FakeTensor([1] * len(text))
        return batch

    def post_process_instance_segmentation(self, outputs, threshold, mask_threshold, target_sizes):
        assert len(target_sizes) == len(outputs.pairs)
        return [
            {"scores": [((hash(pair) % 1000) / 1000)], "boxes": [FakeTensor([1, 2, 3, 4])], "masks": None,
             "pair": pair}
            for pair in outputs.pairs
        ]


class FakeModel:
    dtype = "bf16"

    def __init__(self):
        self.vision_calls = 0
        self.text_calls = 0

    def get_vision_features(self, pixel_values):
        self.vision_calls += len(pixel_values.items)
        return FakeOutput(fpn_hidden_states=(pixel_values,), fpn_position_encoding=(pixel_values,))

    def get_text_features(self, input_ids, attention_mask):
        self.text_calls += 1
        return FakeOutput(pooler_output=input_ids)

    def __call__(self, pixel_values=None, vision_embeds=None, input_ids=None, text_embeds=None,
                 attention_mask=None, original_sizes=None):
        if pixel_values is not None:
            self.vision_calls += len(pixel_values.items)
            images = pixel_values.items
        else:
            images = vision_embeds.fpn_hidden_states[0].items
        prompts = input_ids.items if input_ids is not None else text_embeds.pooler_output.items
        assert len(images) == len(prompts)
        return SimpleNamespace(pairs=list(zip(images, prompts, strict=True)))


def make_adapter(n_prompts: int) -> Sam3Adapter:
    adapter = Sam3Adapter(PerceptionConfig())
    adapter._model, adapter._processor = FakeModel(), FakeProcessor()
    adapter.set_classes([f"class{i}" for i in range(n_prompts)])
    return adapter


FAKE_TORCH = SimpleNamespace(no_grad=nullcontext)


def test_fast_path_matches_slow_path():
    adapter = make_adapter(56)
    for image in ("frame_a", "frame_b"):
        slow = adapter._predict_slow(image, FAKE_TORCH)
        fast = adapter._predict_fast(image, FAKE_TORCH)
        assert [p["pair"] for p in fast] == [p["pair"] for p in slow]
        assert [p["scores"] for p in fast] == [p["scores"] for p in slow]
        assert len(fast) == 56


def test_fast_path_encodes_each_frame_once_and_caches_text():
    adapter = make_adapter(56)
    for image in ("f1", "f2", "f3"):
        adapter._predict_fast(image, FAKE_TORCH)
    assert adapter._model.vision_calls == 3  # slow path: 3 * 56
    assert adapter._model.text_calls == 4  # ceil(56 / 16) chunks, once


def test_expand_vision_views_every_tensor():
    vision = FakeOutput(fpn_hidden_states=(FakeTensor(["x"]), FakeTensor(["y"])), last_hidden_state=FakeTensor(["z"]))
    grown = expand_vision(vision, 4)
    assert [t.items for t in grown.fpn_hidden_states] == [["x"] * 4, ["y"] * 4]
    assert grown.last_hidden_state.items == ["z"] * 4
