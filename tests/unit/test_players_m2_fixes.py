"""Regression tests for the QC M2 review findings F-M2-1 .. F-M2-7 (builder-owned)."""

from __future__ import annotations

import numpy as np
from synth_helpers import IMAGE_SIZE, camera_matrix, court_kps, person_box, project

from pickleball_analysis import analyze_detections, load_config
from pickleball_analysis.geometry import NET_Y_M
from pickleball_analysis.track.candidates import filter_candidates
from pickleball_analysis.track.players import Observation, _plausible_rows, _SmoothParams, plan_segments
from pickleball_analysis.track.roster import Identity, assign_teams
from pickleball_analysis.track.tracklets import Tracklet
from pickleball_analysis.types import Box, FrameDetections

FPS = 30.0
N = 300
W, H = IMAGE_SIZE


def _moving_players(n: int = N) -> dict[str, np.ndarray]:
    t = np.arange(n) / FPS
    return {
        "nL": np.c_[1.5 + 0.7 * np.sin(t), 2.5 + 0.5 * np.sin(0.8 * t + 1)],
        "nR": np.c_[4.5 + 0.7 * np.sin(1.1 * t + 2), 2.5 + 0.5 * np.sin(0.7 * t)],
        "fL": np.c_[1.5 + 0.7 * np.sin(0.9 * t + 3), 10.9 + 0.5 * np.sin(0.6 * t)],
        "fR": np.c_[4.5 + 0.7 * np.sin(1.2 * t + 1), 10.9 + 0.5 * np.sin(0.9 * t + 2)],
    }


def _stream(paths: dict[str, np.ndarray], extra=None, n: int = N, start: dict[str, int] | None = None, P=None):
    """`extra(P, f)` -> list of extra boxes for frame f (listed first: lowest tracklet ids)."""
    P = camera_matrix() if P is None else P
    out = []
    for f in range(n):
        persons = list(extra(P, f)) if extra else []
        persons += [person_box(P, *p[f]) for k, p in paths.items() if f >= (start or {}).get(k, 0)]
        out.append(FrameDetections(f, f / FPS, court_kps(P) if f % 60 == 0 else None, persons, [], []))
    return out


def _ghost_rows(pl, paths, side: str = "near") -> int:
    rows = pl[(pl["y"] < NET_Y_M) if side == "near" else (pl["y"] >= NET_Y_M)]
    f = rows["frame"].to_numpy(dtype=int)
    xy = rows[["x", "y"]].to_numpy(dtype=float)
    keys = [k for k in paths if k.startswith(side[0])]
    d = np.min([np.linalg.norm(xy - paths[k][f], axis=1) for k in keys], axis=0)
    return int((d > 1.0).sum())


def test_f_m2_1_cut_box_bystander_between_camera_and_court_is_never_a_player() -> None:
    P = camera_matrix(cam_pos=(3.048, -6.0, 2.5))  # low club camera: a bystander in front of it is half visible
    # a person ~1 m outside the back margin (3.5 m) whose head is in the image but whose feet are below it
    y_by = next(
        y
        for y in np.arange(-4.4, -5.5, -0.05)
        if project(P, [[2.4, y, 0.0]])[0][1] > H + 40 and project(P, [[2.4, y, 1.75]])[0][1] < H - 60
    )

    def bystander(P, f):
        b = person_box(P, 2.4, y_by)
        return [Box(b.x1, b.y1, b.x2, float(H - 1), 0.95)]

    paths = _moving_players()
    stream = _stream(paths, bystander, P=P, start={"nL": 240, "nR": 240})  # alone at the near end for 8 s
    pl = analyze_detections(stream, FPS, IMAGE_SIZE, load_config()).players
    near = pl[pl["y"] < NET_Y_M]
    assert _ghost_rows(pl, paths) == 0 and near["frame"].min() >= 240
    assert near[near["frame"] >= 260].groupby("frame")["player_id"].nunique().min() == 2


def test_f_m2_2_static_sideline_coach_does_not_take_a_roster_slot() -> None:
    def coach(P, f):
        return [person_box(P, -0.5, 3.0, conf=0.99)]

    paths = _moving_players()
    pl = analyze_detections(_stream(paths, coach), FPS, IMAGE_SIZE, load_config()).players
    assert _ghost_rows(pl, paths) == 0
    near = pl[pl["y"] < NET_Y_M]
    assert near.groupby("frame")["player_id"].nunique().min() == 2


def test_f_m2_2_coach_on_court_before_warm_up_is_not_merged() -> None:
    def coach(P, f):
        return [person_box(P, 2.0, 3.0)] if f < 60 else []

    paths = _moving_players()
    stream = _stream(paths, coach, start={k: 90 for k in paths})
    pl = analyze_detections(stream, FPS, IMAGE_SIZE, load_config()).players
    assert pl["frame"].min() >= 90  # no identity starts on the coach


def test_f_m2_3_long_gap_without_appearance_is_kept_but_reported() -> None:
    P = camera_matrix()
    spots = [(1.5, 2.5), (4.5, 2.5), (1.5, 10.9), (4.5, 10.9)]
    stream = []
    for f in range(450):
        persons = [] if 150 <= f < 330 else [person_box(P, *xy) for xy in spots]
        stream.append(FrameDetections(f, f / FPS, court_kps(P) if f % 60 == 0 else None, persons, [], []))
    md = analyze_detections(stream, FPS, IMAGE_SIZE, load_config())
    warnings = md.metrics["tracking"]["warnings"]
    assert sorted(w["player_id"] for w in warnings) == ["A1", "A2", "B1", "B2"]
    assert all(w["frame_start"] == 149 and w["frame_end"] == 330 for w in warnings)


def _obs(xy: np.ndarray, sigma: float) -> list[Observation]:
    r = np.eye(2) * sigma**2
    return [Observation(i, i / FPS, "A1", 0, 0.0, 0.0, float(x), float(y), 0.9, r) for i, (x, y) in enumerate(xy)]


def test_f_m2_4_noise_never_splits_a_segment_but_a_held_jump_does() -> None:
    sp = _SmoothParams.from_config(load_config())
    rng = np.random.default_rng(3)
    t = np.arange(900) / FPS
    walk = np.c_[2.0 + 1.5 * np.sin(0.7 * t), 3.0 + 1.0 * np.sin(0.5 * t)]
    noisy = walk + rng.normal(0, 0.25, walk.shape)
    assert len(plan_segments(_obs(noisy, 0.25), sp)) == 1
    spike = walk.copy()
    spike[400] += 2.0  # one bad foot point (merged box): dropped, no split
    segs = plan_segments(_obs(spike, 0.05), sp)
    assert len(segs) == 1 and 400 not in [o.frame for o in segs[0]]
    jump = walk.copy()
    jump[600:] += 3.0  # the track really jumps (held): split at the jump
    segs = plan_segments(_obs(jump, 0.05), sp)
    assert len(segs) == 2 and segs[1][0].frame == 600


def test_f_m2_5_speed_is_never_above_the_limit() -> None:
    sp = _SmoothParams.from_config(load_config())
    obs = _obs(np.array([[1.0, 1.0], [2.0, 1.0], [1.0, 1.0], [2.0, 1.0]]), 0.01)  # 30 m/s zig-zag
    rows = _plausible_rows("A1", obs, np.arange(4), np.arange(4) / FPS, sp)
    speeds = np.array([r["speed"] for r in rows])
    assert len(rows) == 4 and np.all(np.isnan(speeds) | (speeds <= sp.max_speed))


def _tracklet(tid: int, frames: range, xy=(2.0, 2.0)) -> Tracklet:
    tr = Tracklet(tid, np.zeros(4), np.eye(4), 0.0)
    for f in frames:
        tr.frames.append(f)
        tr.times.append(f / FPS)
        tr.xy.append(xy)
        tr.uv.append((0.0, 0.0))
        tr.conf.append(0.9)
        tr.cov.append(np.eye(2) * 0.01)
        tr.apps.append(None)
        tr.cuts.append(False)
        tr.widths.append(float("nan"))
        tr.depths.append(float("nan"))
        tr.rays.append(None)
        tr.covpx.append(None)
    return tr


def test_f_m2_7_preempted_fragment_restores_the_trimmed_tail() -> None:
    idn = Identity(0)
    first = _tracklet(1, range(0, 51))
    idn.add(first)
    idn.add(_tracklet(2, range(40, 46)))  # overlapping fragment trims the tail of `first`
    assert first.frames[-1] == 39
    idn.pop()
    assert first.frames[-1] == 50 and len(first) == 51


def test_f_m2_7_team_fallback_pairs_by_cooccurrence() -> None:
    """Identities never all present together: partners are the pair that shares a side."""
    a = Identity(0, tracklets=[_tracklet(1, range(0, 50), (1.5, 2.0))])
    b = Identity(1, tracklets=[_tracklet(2, range(0, 50), (4.5, 2.0))])
    c = Identity(2, tracklets=[_tracklet(3, range(60, 100), (1.5, 11.0))])
    d = Identity(3, tracklets=[_tracklet(4, range(60, 100), (4.5, 11.0))])
    assign_teams([a, b, c, d], 2, list(range(100)))
    assert {a.team, b.team} == {"A"} and {c.team, d.team} == {"B"}


def test_f_m2_7_nan_appearance_is_ignored() -> None:
    bad = np.full(10, np.nan)
    cands = filter_candidates(np.zeros((1, 2)), np.array([[3.0, 3.0]]), [0.9], 1.8, 3.5, None, [bad])
    assert cands[0].app is None


def test_f_m2_4_foot_noise_is_measured_from_the_tracklets() -> None:
    from pickleball_analysis.track.tracklets import foot_noise_px

    rng = np.random.default_rng(5)
    tr = _tracklet(1, range(0, 600))
    t = np.arange(600) / FPS
    tr.uv = [(400.0, float(v)) for v in 300.0 + 40.0 * np.sin(0.8 * t) + rng.normal(0, 6.0, 600)]
    assert abs(foot_noise_px([tr], 200) - 6.0) < 0.8
    assert foot_noise_px([_tracklet(2, range(0, 50))], 200) is None  # too few samples


def test_f_m2_4_noisy_detector_triggers_covariance_scaling(monkeypatch) -> None:
    from pickleball_analysis.track.players import PlayerTracker

    rng = np.random.default_rng(6)
    paths = _moving_players()
    stream = _stream(paths)
    for fd in stream:
        for b in fd.persons:
            b.y2 += float(rng.normal(0, 12.0))  # 3x the configured foot noise
    seen = {}
    orig = PlayerTracker._adapt_noise

    def spy(self):
        orig(self)
        seen["scale"] = self.noise_scale

    monkeypatch.setattr(PlayerTracker, "_adapt_noise", spy)
    pl = analyze_detections(stream, FPS, IMAGE_SIZE, load_config()).players
    assert seen["scale"] > 2.0  # (12/4)² = 9 nominal; tracklets truncate the noise tails, so it is underestimated
    assert set(pl["player_id"]) == {"A1", "A2", "B1", "B2"} and np.nanmax(pl["speed"]) <= 8.0
