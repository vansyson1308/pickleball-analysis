"""I1-I5 property tests (docs/prompts/M2_identity.md §3, docs/design/M2_identity.md) on random scenes from `scenegen`.
Every run uses the same fixed camera (`scenegen.builder_camera`), so calibration never differs between runs (R4)."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest
from scenegen import FAMILIES, FPS, generate, invariant_violations, run

SEEDS = (101, 202)
HORIZON_S = 60.0  # I4: rows before T - horizon may not change when frames after T are added (= l2_window_s)
TAIL_S = 20.0


def _canon(df: pd.DataFrame) -> pd.DataFrame:
    """Rows sorted, ids renamed by order of first row: L2 persons + L3 roles compared, not L4 naming (SPEC §5.4 names
    the main players by total playing time, which later frames may change)."""
    d = df[["frame", "player_id", "x", "y"]].sort_values(["frame", "x", "y"], kind="stable").reset_index(drop=True)
    first = {pid: f"p{k}" for k, pid in enumerate(dict.fromkeys(d["player_id"]))}
    return d.assign(player_id=d["player_id"].map(first)).sort_values(["frame", "player_id"]).reset_index(drop=True)


@pytest.mark.parametrize("seed", SEEDS)
@pytest.mark.parametrize("family", sorted(FAMILIES))
def test_i1_i3_hold_on_random_scenes(family: str, seed: int) -> None:
    """I1 speed, I2 one place per id and frame, I3 <= 2 (singles 1) player ids per side and per team."""
    scene = generate(family, seed)
    df = run(scene)
    per_side = 1 if scene.mode == "singles" else 2
    assert invariant_violations(df, per_side=per_side) == {
        "I1_speed": 0,
        "I2_two_places": 0,
        "I3_per_side": 0,
        "I3_per_team": 0,
    }


@pytest.mark.parametrize(
    ("family", "seed"), [("substitution", 7), ("warmup_coach", 8), ("end_change", 9), ("drink_break", 10)]
)
def test_i4_later_frames_do_not_change_earlier_rows(family: str, seed: int) -> None:
    """Running on 0..T and on 0..T+Δ gives the same persons, roles and positions (<= 1e-6) for t < T - horizon."""
    scene = generate(family, seed)
    t_cut = scene.n - int(TAIL_S * FPS)
    assert t_cut - HORIZON_S * FPS >= 10 * FPS, f"generator made a scene too short for I4 ({scene.n} frames)"
    full = run(scene)
    part = run(scene, n_frames=t_cut)
    keep = int(t_cut - HORIZON_S * FPS)
    a = _canon(full[full["frame"] < keep])
    b = _canon(part[part["frame"] < keep])
    pd.testing.assert_frame_equal(a, b, check_exact=False, atol=1e-6, rtol=0)


def _strays(scene, rng) -> list[tuple[int, int, float, float]]:
    """False-box tracklets of 0.2-1 s (6-30 frames): 20 at >= 4 m from everybody, 20 at 1.5-3 m from a player."""
    paths = np.stack([p.path for p in scene.persons.values()])
    players = [p.path for p in scene.persons.values() if p.player is not None and p.player.any()]
    out: list[tuple[int, int, float, float]] = []
    far = near = 0
    while far < 20 or near < 20:
        f, k = int(rng.integers(0, scene.n - 31)), int(rng.integers(6, 31))
        if far < 20:
            x, y = float(rng.uniform(-3.0, 9.0)), float(rng.uniform(-4.0, 17.0))
        else:
            base = players[int(rng.integers(len(players)))][f]
            if not np.isfinite(base).all():
                continue
            ang, r = rng.uniform(0, 2 * np.pi), rng.uniform(1.5, 3.0)
            x, y = float(base[0] + r * np.cos(ang)), float(base[1] + r * np.sin(ang))
        d = np.hypot(paths[:, f : f + k, 0] - x, paths[:, f : f + k, 1] - y)
        d = d[np.isfinite(d)]
        if far < 20:
            if d.size and d.min() >= 4.0:
                out.append((f, k, x, y))
                far += 1
        elif d.size and d.min() >= 1.5:
            out.append((f, k, x, y))
            near += 1
    return out


@pytest.mark.parametrize(("family", "seed"), [("match", 11), ("hidden", 12), ("bystander", 13), ("handover", 14)])
def test_i5_box_order_and_strays_do_not_change_output(family: str, seed: int) -> None:
    """Shuffling boxes within every frame, and adding short stray tracklets away from everybody, leave the players
    table unchanged."""
    scene = generate(family, seed)
    base = run(scene).sort_values(["frame", "player_id"]).reset_index(drop=True)
    shuffled = run(scene, shuffle=True).sort_values(["frame", "player_id"]).reset_index(drop=True)
    pd.testing.assert_frame_equal(base, shuffled, check_exact=False, atol=1e-6, rtol=0)
    stray = run(scene, extra_strays=_strays(scene, np.random.default_rng(seed)))
    stray = stray.sort_values(["frame", "player_id"]).reset_index(drop=True)
    pd.testing.assert_frame_equal(base, stray, check_exact=False, atol=1e-6, rtol=0)
