"""I1-I5 property tests (docs/prompts/M2_identity.md §3, docs/design/M2_identity.md, F-M2-44) on random scenes from
`scenegen`. Every run uses the same fixed camera (`scenegen.builder_camera`), so calibration never differs (R4)."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest
from scenegen import FAMILIES, FPS, generate, invariant_violations, run, run_match

SEEDS = (101, 202)
HORIZON_S = 60.0  # I4: rows before T - horizon may not change when frames after T are added (= l2_window_s)


def _canon(df: pd.DataFrame) -> pd.DataFrame:
    """Rows sorted, ids renamed by order of first row: L2 persons + L3 roles compared, not L4 naming (R7 names the
    main players by total playing time, which later frames may change)."""
    d = df[["frame", "player_id", "x", "y"]].sort_values(["frame", "x", "y"], kind="stable").reset_index(drop=True)
    first = {pid: f"p{k}" for k, pid in enumerate(dict.fromkeys(d["player_id"]))}
    return d.assign(player_id=d["player_id"].map(first)).sort_values(["frame", "player_id"]).reset_index(drop=True)


@pytest.mark.parametrize("seed", SEEDS)
@pytest.mark.parametrize("family", sorted(FAMILIES))
def test_i1_i3_hold_on_random_scenes(family: str, seed: int) -> None:
    """I1 on the linked samples (their own covariances), I2 one place per id and frame, I3 <= per_side player ids
    per side / team on the emitted rows (the L3 role solver is retired)."""
    scene = generate(family, seed)
    md = run_match(scene)
    per_side = 1 if scene.mode == "singles" else 2
    inv = md.metrics["tracking"]["invariants"]
    rows = invariant_violations(md.players, per_side=per_side)
    assert set(inv) >= {"I1_speed", "I2_two_places", "I3_per_side", "I3_per_team"}
    assert all(count == 0 for count in inv.values()), inv
    assert rows["I2_two_places"] == 0 and rows["I3_per_team"] == 0, rows


@pytest.mark.parametrize(
    ("family", "seed"), [("substitution", 7), ("warmup_coach", 8), ("end_change", 9), ("drink_break", 10)]
)
@pytest.mark.parametrize("offset_s", [0.0, 5.0, 30.0, 59.0])
def test_i4_later_frames_do_not_change_earlier_rows(family: str, seed: int, offset_s: float) -> None:
    """The cut T is swept through the scene's event (event + 0 / 5 / 30 / 59 s): running on 0..T and on the whole
    scene gives the same persons, roles and positions (<= 1e-6) for t < T - horizon."""
    scene = generate(family, seed)
    t_cut = int(scene.params["event"] + offset_s * FPS)
    assert t_cut < scene.n, f"generator made a scene too short for I4 ({scene.n} frames)"
    keep = int(t_cut - HORIZON_S * FPS)
    full = run(scene)
    part = run(scene, n_frames=t_cut)
    a = _canon(full[full["frame"] < keep])
    b = _canon(part[part["frame"] < keep])
    pd.testing.assert_frame_equal(a, b, check_exact=False, atol=1e-6, rtol=0)


def _strays(scene, rng) -> list[tuple[int, int, float, float]]:
    """False-box tracklets: 20 of 0.2-1 s at >= 4 m from everybody, 10 of 2-5 s in the court 1-1.5 m beside a
    player, and frames filled up to `max_candidates` (24 boxes)."""
    paths = np.stack([p.path for p in scene.persons.values()])
    players = [p.path for p in scene.persons.values() if p.player is not None and p.player.any()]
    out: list[tuple[int, int, float, float]] = []
    while len(out) < 20:
        f, k = int(rng.integers(0, scene.n - 31)), int(rng.integers(6, 31))
        x, y = float(rng.uniform(-3.0, 9.0)), float(rng.uniform(-4.0, 17.0))
        d = np.hypot(paths[:, f : f + k, 0] - x, paths[:, f : f + k, 1] - y)
        if np.all(~np.isfinite(d) | (d >= 4.0)):
            out.append((f, k, x, y))
    while len(out) < 30:
        f, k = int(rng.integers(0, scene.n - 151)), int(rng.integers(60, 151))
        base = players[int(rng.integers(len(players)))][f]
        if not np.isfinite(base).all():
            continue
        ang, r = rng.uniform(0, 2 * np.pi), rng.uniform(1.0, 1.5)
        x, y = float(base[0] + r * np.cos(ang)), float(base[1] + r * np.sin(ang))
        d = np.hypot(paths[:, f : f + k, 0] - x, paths[:, f : f + k, 1] - y)
        if 0 <= x <= 6.1 and 0 <= y <= 13.4 and np.all(~np.isfinite(d) | (d >= 1.0)):
            out.append((f, k, x, y))
    f0 = int(rng.integers(0, scene.n - 31))
    out += [(f0, 30, -2.5 + 0.5 * (i % 6), 16.0 + 0.5 * (i // 6)) for i in range(24)]  # fills max_candidates
    return out


@pytest.mark.parametrize(("family", "seed"), [("match", 11), ("hidden", 12), ("bystander", 13), ("handover", 14)])
def test_i5_box_order_and_strays_do_not_change_the_players(family: str, seed: int) -> None:
    """Shuffling boxes within every frame leaves the table unchanged; stray tracklets (also in the court beside
    players, and filling max_candidates) never change a real player's rows (strays may get rows of their own)."""
    scene = generate(family, seed)
    base = run(scene).sort_values(["frame", "player_id"]).reset_index(drop=True)
    shuffled = run(scene, shuffle=True).sort_values(["frame", "player_id"]).reset_index(drop=True)
    pd.testing.assert_frame_equal(base, shuffled, check_exact=False, atol=1e-6, rtol=0)
    stray = run(scene, extra_strays=_strays(scene, np.random.default_rng(seed)))
    cols = ["frame", "player_id", "x", "y"]
    merged = base[cols].merge(stray[cols], on=["frame", "player_id"], how="left", suffixes=("", "_s"))
    lost = merged["x_s"].isna().sum()
    moved = (np.hypot(merged["x"] - merged["x_s"], merged["y"] - merged["y_s"]) > 1e-6).sum() - lost
    assert lost == 0 and moved == 0, f"strays changed real players: {lost} rows lost, {moved} rows moved"
