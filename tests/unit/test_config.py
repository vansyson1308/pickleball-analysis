from __future__ import annotations

import pytest

from pickleball_analysis import load_config
from pickleball_analysis.config import Config, deep_merge, ensure_config

SPEC_KEYS = [
    ("players", "margin_back_m", 3.5),
    ("players", "margin_side_m", 1.8),
    ("players", "max_speed_mps", 8.0),
    ("kitchen", "at_line_max_m", 0.6),
    ("qc", "max_player_speed_mps", 8.0),
    ("qc", "max_ball_speed_mps", 35.0),
    ("qc", "max_players_per_side", 2),
]
SPEC_NAMED = [
    ("ball", "max_gap_frames"),
    ("ball", "drag_k"),
    ("hits", "max_player_dist_m"),
    ("rally", "min_dead_s"),
    ("rally", "lost_ball_s"),
    ("rules", "nvz_clear_margin_m"),
    ("pose", "window_s"),
    ("court", "sample_every_s_initial"),
    ("court", "initial_window_s"),
    ("court", "sample_every_s_after"),
    ("persons", "weights"),
    ("objects", "imgsz"),
]


def test_defaults_load_with_attribute_and_dict_access() -> None:
    cfg = load_config()
    assert isinstance(cfg, Config)
    assert cfg["players"]["max_speed_mps"] == cfg.players.max_speed_mps == 8.0
    assert cfg.device == "auto"


@pytest.mark.parametrize(("section", "key", "value"), SPEC_KEYS)
def test_spec_default_values(section: str, key: str, value: float) -> None:
    assert load_config()[section][key] == value


@pytest.mark.parametrize(("section", "key"), SPEC_NAMED)
def test_spec_named_thresholds_exist(section: str, key: str) -> None:
    assert key in load_config()[section]


def test_objects_imgsz_at_least_1280() -> None:
    assert load_config().objects.imgsz >= 1280


def test_override_file_deep_merges(tmp_path) -> None:
    path = tmp_path / "cfg.yaml"
    path.write_text("players:\n  max_speed_mps: 7.5\nnew_section:\n  a: 1\n", encoding="utf-8")
    cfg = load_config(path)
    assert cfg.players.max_speed_mps == 7.5
    assert cfg.players.margin_back_m == 3.5  # untouched sibling survives
    assert cfg.new_section.a == 1


def test_ensure_config_accepts_partial_mapping() -> None:
    cfg = ensure_config({"rally": {"min_dead_s": 3.0}})
    assert cfg.rally.min_dead_s == 3.0
    assert cfg.rally.lost_ball_s == 2.0
    assert ensure_config(cfg) is cfg


def test_deep_merge_does_not_mutate_inputs() -> None:
    base = {"a": {"b": 1, "c": 2}}
    merged = deep_merge(base, {"a": {"b": 5}})
    assert merged == {"a": {"b": 5, "c": 2}}
    assert base == {"a": {"b": 1, "c": 2}}


def test_missing_attribute_raises_attribute_error() -> None:
    with pytest.raises(AttributeError):
        _ = load_config().does_not_exist


def test_non_mapping_file_rejected(tmp_path) -> None:
    path = tmp_path / "bad.yaml"
    path.write_text("- 1\n- 2\n", encoding="utf-8")
    with pytest.raises(ValueError):
        load_config(path)
