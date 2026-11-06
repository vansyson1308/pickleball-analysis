# ruff: noqa  -- QC repro script, not product code
import numpy as np

from pickleball_analysis import load_config
from pickleball_analysis.metrics import player_distance_m
from pickleball_analysis.track import players as pl

cfg = load_config()
rng = np.random.default_rng(2)
calls = {"n": 0, "maxdepth": 0}
orig = pl._plausible_rows


def wrap(*a, **k):
    calls["n"] += 1
    calls["maxdepth"] = max(calls["maxdepth"], a[-1] if len(a) > 8 else k.get("depth", 0))
    return orig(*a, **k)


pl._plausible_rows = wrap
for sig in (0.03, 0.1, 0.25):
    n = 9000
    t = np.arange(n) / 30
    # piecewise: target points every 1.5 s, move at up to 5 m/s, smooth accel
    pts = np.c_[rng.uniform(0.5, 5.5, n // 45 + 2), rng.uniform(0.5, 6.0, n // 45 + 2)]
    tk = np.arange(len(pts)) * 1.5
    x = np.interp(t, tk, pts[:, 0])
    y = np.interp(t, tk, pts[:, 1])
    zx = x + rng.normal(0, sig, n)
    zy = y + rng.normal(0, sig, n)
    obs = [pl.Observation(i, t[i], "A1", 0, 0, 0, zx[i], zy[i], 0.9, np.eye(2) * sig**2) for i in range(n)]
    calls.update(n=0, maxdepth=0)
    df = pl.build_players_table(obs, list(range(n)), list(t), cfg)
    d_true = np.hypot(np.diff(x), np.diff(y)).sum()
    print(
        f"sig={sig} vmax_true={np.hypot(np.diff(x), np.diff(y)).max() * 30:.2f} max speed {df.speed.max():.2f} dist {player_distance_m(df, 8.0, 30):.0f} true {d_true:.0f} recursion calls {calls['n']} maxdepth {calls['maxdepth']}"
    )
