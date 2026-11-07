"""I1-I5 property tests (docs/prompts/M2_identity.md §3, docs/design/M2_identity.md §6) on random scenes from
`scenegen`. Written in Phase A, before the redesign: they are expected to fail on the M1 tracker of origin/main."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest
from scenegen import FAMILIES, FPS, generate, invariant_violations, run

SEEDS = (101, 202)
HORIZON_S = 60.0  # I4: rows before T - horizon may not change when frames after T are added
TAIL_S = 20.0


def _canon(df: pd.DataFrame) -> pd.DataFrame:
    cols = [c for c in ("frame", "player_id", "x", "y") if c in df.columns]
    return df[cols].sort_values(["frame", "player_id"]).reset_index(drop=True)


@pytest.mark.parametrize("seed", SEEDS)
@pytest.mark.parametrize("family", sorted(FAMILIES))
def test_i1_i3_hold_on_random_scenes(family: str, seed: int) -> None:
    """I1 speed, I2 one place per id and frame, I3 <= 2 player ids per side and per team."""
    df = run(generate(family, seed))
    assert invariant_violations(df) == {"I1_speed": 0, "I2_two_places": 0, "I3_per_side": 0, "I3_per_team": 0}


@pytest.mark.parametrize(("family", "seed"), [("substitution", 7), ("warmup_coach", 8), ("end_change", 9)])
def test_i4_later_frames_do_not_change_earlier_rows(family: str, seed: int) -> None:
    """Running on 0..T and on 0..T+Δ gives the same persons and roles for t < T - horizon: the same (frame, id) rows,
    and each row the same person. Positions are compared to 5 cm only because the session calibration (SPEC §5.2) is
    refitted on the longer stream and moves every foot point by ~0.1 mm; identity is compared exactly."""
    scene = generate(family, seed)
    t_cut = scene.n - int(TAIL_S * FPS)
    assert t_cut - HORIZON_S * FPS >= 10 * FPS, f"generator made a scene too short for I4 ({scene.n} frames)"
    full = run(scene)
    part = run(scene, n_frames=t_cut)
    keep = int(t_cut - HORIZON_S * FPS)
    a = _canon(full[full["frame"] < keep])
    b = _canon(part[part["frame"] < keep])
    pd.testing.assert_frame_equal(a[["frame", "player_id"]], b[["frame", "player_id"]])
    pd.testing.assert_frame_equal(a, b, check_exact=False, atol=0.05, rtol=0)


def _far_strays(scene, k: int, rng) -> list[tuple[int, float, float]]:
    """k single-frame strays at least 4 m from every person of the scene, inside the camera view."""
    spots = [(-4.5, 4.0), (10.6, 9.0), (-4.5, 15.0), (10.6, 2.0), (3.05, -4.0)]
    out: list[tuple[int, float, float]] = []
    paths = np.stack([p.path for p in scene.persons.values()])
    while len(out) < k:
        f = int(rng.integers(0, scene.n))
        x, y = spots[int(rng.integers(len(spots)))]
        d = np.hypot(paths[:, f, 0] - x, paths[:, f, 1] - y)
        if np.all(~np.isfinite(d) | (d > 4.0)):
            out.append((f, x, y))
    return out


@pytest.mark.parametrize(("family", "seed"), [("match", 11), ("hidden", 12), ("bystander", 13)])
def test_i5_box_order_and_far_strays_do_not_change_output(family: str, seed: int) -> None:
    """Shuffling boxes within every frame and adding single strays far from everybody leaves the table unchanged."""
    scene = generate(family, seed)
    base = _canon(run(scene))
    shuffled = _canon(run(scene, shuffle=True))
    pd.testing.assert_frame_equal(base, shuffled, check_exact=False, atol=1e-6, rtol=0)
    strays = _far_strays(scene, 40, np.random.default_rng(seed))
    stray = _canon(run(scene, extra_strays=strays))
    pd.testing.assert_frame_equal(base, stray, check_exact=False, atol=1e-6, rtol=0)
