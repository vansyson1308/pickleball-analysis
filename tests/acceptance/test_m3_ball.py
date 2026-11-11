"""M3 round 1 — AC-3.0: the `ball` table is the match ball (2-D track) on D-SYN via analyze_detections.

Why this gate exists (QC, 2026-11-11, real footage D-PUB): on the two labelled public clips the detector offers the
ball in 0.94 / 0.72 of the labelled frames, but the M0 tracker is on the ball in 0.46 / 0.32 of them and somewhere else
in 0.54 / 0.67 — it sits on a fixture the detector takes for a ball in 56 % of all frames, follows things moving on
the courts behind, and takes a 240 px graphic for a ball. Everything after the 2-D track (bounces, hits, 3-D fit,
rallies, score) inherits that, so the track is gated first, alone.

Measures (source pixels, R = 6 px; GT = `Scenario.gt.ball`, frames in which the ball is in play and inside the image):
- recall  = share of GT frames with a `ball` row within R of the true centre (`det` and `interp` rows both count);
- wrong   = share of GT frames with a `ball` row farther than R (the table says the ball is somewhere it is not);
- stray   = share of all `ball` rows on frames in which no ball is in play (between rallies).
Reference on the same streams: QC oracle (the detection nearest to the truth, gaps <= 8 frames interpolated linearly)
recall 0.99; a 110-line QC scratch tracker (persistent places removed, size gate, motion-gated tracklets, longest first)
recall 0.97 - 1.00, wrong 0.002 - 0.011, stray 0.002; the M0 tracker recall 0.93, wrong 0.06 - 0.07, stray 0.32 - 0.36.
Thresholds: recall >= 0.95, wrong <= 0.02, stray <= 0.02.

Hazard variants add to the `high_fps` stream what the real clips contain (each measured on D-PUB, see
qc/probes/m3/pub_ball.py and qc/fixtures/pub/*_ball_gt.json):
- `static`      a fixture behind the far baseline that the detector reports as a ball in 56 % of the frames, a second
                one near the top of the frame in 15 %;
- `graphic`     a 240 px graphic flying across the picture for 1.2 s, three times, reported as a ball;
- `second_ball` the ball of the court behind (same flight, 17 m further, 2.5 s later), detected in 70 % of its frames
                (AC-3.0b, expected to fail in round 1 - see the test).
"""

from __future__ import annotations

import dataclasses

import numpy as np
import pytest

from qc.acc import analyzed, require
from qc.sim import scenarios as S
from qc.sim.court import BALL_DIAM
from qc.sim.detections import ball_truth

R_PX = 6.0
RECALL_MIN, WRONG_MAX, STRAY_MAX = 0.95, 0.02, 0.02
SCENARIOS = ["end_change_match", "high_fps"]
HAZARDS = [
    "static",
    "graphic",
    pytest.param(
        "second_ball",
        marks=pytest.mark.xfail(
            strict=False,
            reason="AC-3.0b: whose ball it is needs the players or the flight physics - gated from M3 round 2",
        ),
    ),
]


def _visible_gt(sc):
    g = sc.gt.ball
    w, h = sc.image_size
    return g[(g["u"] >= 0) & (g["u"] < w) & (g["v"] >= 0) & (g["v"] < h)].set_index("frame")


def _score(sc, ball):
    g = _visible_gt(sc)
    b = ball.dropna(subset=["u", "v"])
    assert not b["frame"].duplicated().any(), "ball table: more than one row per frame"
    assert set(b["source"].unique()) <= {"det", "interp", "fit"}, set(b["source"].unique())
    b = b.set_index("frame")
    common = g.index.intersection(b.index)
    d = np.hypot(b.loc[common, "u"] - g.loc[common, "u"], b.loc[common, "v"] - g.loc[common, "v"]).to_numpy()
    in_play = set(sc.gt.ball["frame"].tolist())
    stray = float(np.mean([f not in in_play for f in b.index])) if len(b) else 0.0
    return {
        "recall": float((d <= R_PX).sum() / len(g)),
        "wrong": float((d > R_PX).sum() / len(g)),
        "stray": stray,
        "rows": int(len(b)),
        "gt_frames": int(len(g)),
    }


@pytest.fixture(scope="module", params=SCENARIOS)
def run(request):
    require("pickleball_analysis", "analyze_detections")
    sc = S.ALL[request.param]()
    md = analyzed(sc)
    if md.ball is None or len(md.ball) == 0:
        pytest.skip("ball table empty")
    return sc, md


def test_ac_3_0_the_track_is_on_the_ball(run):
    sc, md = run
    r = _score(sc, md.ball)
    assert r["recall"] >= RECALL_MIN, r


def test_ac_3_0_the_track_is_not_somewhere_else(run):
    sc, md = run
    r = _score(sc, md.ball)
    assert r["wrong"] <= WRONG_MAX, r


def test_ac_3_0_no_ball_rows_when_no_ball_is_in_play(run):
    sc, md = run
    r = _score(sc, md.ball)
    assert r["stray"] <= STRAY_MAX, r


# ---------------------------------------------------------------------------------------------- hazards
def _hazard_stream(sc, kind: str):
    """The scenario's detection stream plus one hazard (deterministic). Only `balls` is touched."""
    from pickleball_analysis.types import Box

    rng = np.random.default_rng(20261111)
    cam = sc.raw["camera"]
    w, h = sc.image_size
    fps = sc.fps
    n = sc.match.n_frames

    def box(u, v, size, conf):
        return Box(float(u - size / 2), float(v - size / 2), float(u + size / 2), float(v + size / 2), float(conf))

    extra: dict[int, list] = {}
    if kind == "static":
        far = cam.project(np.array([[4.6, 16.4, 1.0]]))[0]  # on the fence behind the far baseline, 1 m up
        places = [(float(far[0]), float(far[1]), 0.56, 9.0), (0.70 * w, 0.07 * h, 0.15, 12.0)]
        for f in range(n):
            for u, v, p, size in places:
                if rng.random() < p:
                    extra.setdefault(f, []).append(
                        box(u + rng.normal(0, 0.7), v + rng.normal(0, 0.7), size, rng.uniform(0.3, 0.75))
                    )
    elif kind == "graphic":
        in_play = np.isfinite(ball_truth(sc.match)).all(axis=1)
        starts = np.nonzero(in_play)[0]
        dur = int(round(1.2 * fps))
        for q in (0.2, 0.5, 0.8):  # three times, each starting while a ball is in play
            f0 = int(starts[int(q * (len(starts) - 1))])
            for i in range(dur):
                if f0 + i >= n:
                    break
                u = w * (0.1 + 0.8 * i / dur)
                v = h * (0.35 + 0.1 * np.sin(6.28 * i / dur))
                extra.setdefault(f0 + i, []).append(box(u, v, 240.0, rng.uniform(0.5, 0.8)))
    elif kind == "second_ball":
        xyz = ball_truth(sc.match)
        shift = int(round(2.5 * fps))
        other = np.full_like(xyz, np.nan)
        other[shift:] = xyz[:-shift] + np.array([1.5, 17.0, 0.0])
        ok = np.isfinite(other).all(axis=1)
        uv = cam.project(np.nan_to_num(other, nan=0.0))
        depth = cam.depth(np.nan_to_num(other, nan=0.0))
        for f in np.nonzero(ok)[0]:
            u, v = uv[f]
            if depth[f] > 0.5 and 0 <= u < w and 0 <= v < h and rng.random() < 0.7:
                size = max(cam.focal * BALL_DIAM / depth[f], 3.0)
                extra.setdefault(int(f), []).append(
                    box(u + rng.normal(0, 1.0), v + rng.normal(0, 1.0), size, rng.uniform(0.3, 0.8))
                )
    else:  # pragma: no cover
        raise ValueError(kind)
    n_extra = sum(len(v) for v in extra.values())
    assert n_extra > 100, (kind, n_extra)
    for fd in sc.stream():
        add = extra.get(int(fd.frame))
        if add:
            balls = list(fd.balls) + add
            order = rng.permutation(len(balls))
            fd = dataclasses.replace(fd, balls=[balls[i] for i in order])
        yield fd


_HAZARD_RUNS: dict = {}


def _hazard_run(kind: str):
    pa = require("pickleball_analysis", "analyze_detections")
    sc = S.high_fps()
    if kind not in _HAZARD_RUNS:
        _HAZARD_RUNS[kind] = pa.analyze_detections(
            _hazard_stream(sc, kind), sc.fps, sc.image_size, None, sc.match_meta()
        )
    return sc, _HAZARD_RUNS[kind]


@pytest.mark.parametrize("kind", HAZARDS)
def test_ac_3_0_hazards_do_not_take_the_track(kind):
    """With the hazard in the stream the same three numbers hold. `second_ball` (AC-3.0b) is expected to fail until
    round 2: another court's ball in flight is a real ball, and only the players or the flight physics tell whose it
    is (QC scratch tracker: recall 0.91, wrong 0.09, stray 0.19)."""
    sc, md = _hazard_run(kind)
    r = _score(sc, md.ball)
    assert r["recall"] >= RECALL_MIN, (kind, r)
    assert r["wrong"] <= WRONG_MAX, (kind, r)
    assert r["stray"] <= STRAY_MAX, (kind, r)
