"""`detect.profile` (SPEC v2.29, D47): a named set of detector settings from `profiles:`, laid over the defaults and
under the user's own keys; each model may run its own engine and precision (`persons:` / `objects:`)."""

from __future__ import annotations

import numpy as np
import pytest
import yaml

from pickleball_analysis.config import load_config
from pickleball_analysis.detect import engine as E
from pickleball_analysis.detect import precision as P
from pickleball_analysis.detect.precision import Predictor


class Model:
    """A stand-in model: three boxes of confidence 0.9 per frame; records each call's number of frames."""

    def __init__(self) -> None:
        self.calls: list[int] = []
        self.rows = np.array([[0, 0, 5, 5, 0.9, 0]] * 3, float)

    def predict(self, images, **kw):
        self.calls.append(len(images))
        return [type("R", (), {"boxes": type("B", (), {"data": self.rows})()})() for _ in images]


def frames(n: int = 4) -> list[np.ndarray]:
    return [np.zeros((1080, 1920, 3), np.uint8)] * n


def settings(cfg) -> tuple:
    return cfg.detect.profile, cfg.detect.engine, str(cfg.detect.half), cfg.persons.every


def test_the_default_is_quality_and_fast_is_round_2():
    assert load_config().detect.profile == "quality"
    assert settings(load_config(overrides={"detect": {"profile": "fast"}})) == ("fast", "tensorrt", "auto", 3)


def test_a_key_the_user_sets_wins_over_the_profile(tmp_path):
    mine = tmp_path / "mine.yaml"
    mine.write_text(yaml.safe_dump({"detect": {"profile": "fast", "half": "auto"}, "persons": {"every": 2}}), "utf-8")
    assert settings(load_config(mine)) == ("fast", "tensorrt", "auto", 2)
    pytorch = load_config(mine, overrides={"detect": {"engine": "pytorch"}})  # even the value the defaults hold
    assert settings(pytorch) == ("fast", "pytorch", "auto", 2)


def test_a_profile_of_the_users_own_and_an_unknown_one():
    cfg = load_config(overrides={"detect": {"profile": "mine"}, "profiles": {"mine": {"persons": {"every": 4}}}})
    assert settings(cfg) == ("mine", "pytorch", "auto", 4)  # the defaults under it, not another profile's
    with pytest.raises(ValueError, match="'nope' is not one of"):
        load_config(overrides={"detect": {"profile": "nope"}})


def test_half_false_runs_an_fp32_engine_through_the_same_check(monkeypatch):
    """SPEC v2.29's q2: `half: false` with `engine: tensorrt` is an FP32 engine, used once it agrees with PyTorch."""
    asked, trt = [], Model()
    monkeypatch.setattr(E, "engine_for", lambda *a, **k: asked.append(k["half"]) or E.Path("w.b8.fp32.engine"))
    monkeypatch.setattr(E, "load_engine", lambda path: trt)
    monkeypatch.setattr(P, "gpu_name", lambda device: "NVIDIA GeForce GTX 1650")
    cfg = load_config(overrides={"detect": {"engine": "tensorrt", "half": False, "fp16_audit_frames": 0}})
    p = Predictor(Model(), "objects", "cuda:0", 1280, cfg, weights="w.pt", batch=8)
    p(frames())
    p(frames())
    assert asked == [False] and (p.engine, p.half) == ("tensorrt", False) and "tensorrt fp32" in p.note
    assert p.model.calls == [4] and trt.calls == [8, 8]  # the check (its frames padded), then the engine alone


def test_each_model_reads_its_own_engine_and_half(monkeypatch):
    """`persons:` / `objects:` set their own engine and half (a profile's settings), else `detect:`'s."""
    monkeypatch.setattr(E, "engine_for", lambda *a, **k: E.Path("w.engine"))
    monkeypatch.setattr(E, "load_engine", lambda path: Model())
    monkeypatch.setattr(P, "gpu_name", lambda device: "NVIDIA GeForce GTX 1650")
    cfg = load_config(overrides={"detect": {"engine": "pytorch", "half": "auto", "fp16_audit_frames": 0},
                                 "persons": {"engine": "tensorrt"}, "objects": {"half": False}})  # fmt: skip
    persons = Predictor(Model(), "persons", "cuda:0", 960, cfg, weights="w.pt", batch=8, section="persons")
    objects = Predictor(Model(), "objects", "cuda:0", 1280, cfg, weights="w.pt", batch=8, section="objects")
    court = Predictor(Model(), "court", "cuda:0", 640, cfg)
    for p in (persons, objects, court):
        p(frames())
        p(frames())
    assert (persons.engine, persons.half) == ("tensorrt", True)
    assert (objects.engine, objects.half) == ("pytorch", False) and "fp32" in objects.note
    assert court.engine == "pytorch"
