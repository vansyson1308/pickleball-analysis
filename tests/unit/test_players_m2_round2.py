"""Regression tests for the QC M2 round-2 findings F-M2-9 .. F-M2-13 (builder-owned)."""

from __future__ import annotations

import numpy as np
from synth_helpers import IMAGE_SIZE, camera_matrix, court_kps, person_box

from pickleball_analysis import analyze_detections, load_config
from pickleball_analysis.geometry import NET_Y_M
from pickleball_analysis.track.candidates import Candidate, CutRay, inside_with_uncertainty, refine_cut_depths
from pickleball_analysis.track.players import PlayerTracker
from pickleball_analysis.track.tracklets import Tracklet, TrackletBuilder
from pickleball_analysis.types import FrameDetections

FPS = 30.0
N = 600


def _paths(n: int = N) -> dict[str, np.ndarray]:
    t = np.arange(n) / FPS
    return {
        "nL": np.c_[1.5 + 0.7 * np.sin(t), 2.5 + 0.5 * np.sin(0.8 * t + 1)],
        "nR": np.c_[4.5 + 0.7 * np.sin(1.1 * t + 2), 2.5 + 0.5 * np.sin(0.7 * t)],
        "fL": np.c_[1.5 + 0.7 * np.sin(0.9 * t + 3), 10.9 + 0.5 * np.sin(0.6 * t)],
        "fR": np.c_[4.5 + 0.7 * np.sin(1.2 * t + 1), 10.9 + 0.5 * np.sin(0.9 * t + 2)],
    }


def _stream(paths: dict[str, np.ndarray], extra=(), n: int = N):
    P = camera_matrix()
    out = []
    for f in range(n):
        persons = [person_box(P, *xy) for xy in extra] + [person_box(P, *p[f]) for p in paths.values()]
        out.append(FrameDetections(f, f / FPS, court_kps(P) if f % 60 == 0 else None, persons, [], []))
    return out


def _covered(pl, path: np.ndarray, frames) -> float:
    hit = 0
    for f in frames:
        rows = pl[pl["frame"] == f][["x", "y"]].to_numpy(dtype=float)
        hit += int(len(rows) > 0 and np.min(np.linalg.norm(rows - path[f], axis=1)) < 0.5)
    return hit / len(frames)


def test_f_m2_9_player_waiting_outside_then_walking_in_gets_an_identity() -> None:
    paths = _paths()
    p = paths["nL"]
    p[:240] = (-1.0, 2.0)  # waits 1 m outside the sideline for 8 s, one unbroken tracklet
    p[240:300] = np.linspace((-1.0, 2.0), p[300], 60)
    pl = analyze_detections(_stream(paths), FPS, IMAGE_SIZE, load_config()).players
    assert _covered(pl, paths["nL"], range(330, N)) >= 0.95


def test_f_m2_10_static_sideline_coach_alone_is_not_a_player() -> None:
    """Only the far pair plays; a coach stands still 0.5 m outside the near sideline: no near identity at all."""
    paths = {k: v for k, v in _paths().items() if k.startswith("f")}
    pl = analyze_detections(_stream(paths, extra=[(-0.5, 3.0)]), FPS, IMAGE_SIZE, load_config()).players
    assert not (pl["y"] < NET_Y_M).any()
    assert set(pl["player_id"]) == {"B1", "B2"}


def test_f_m2_11_cut_box_without_3d_camera_never_starts_a_tracklet() -> None:
    b = TrackletBuilder(load_config())
    for f in range(30):
        b.update(f, f / FPS, [Candidate(2.0, -0.5, 0.0, 0.0, 0.9, np.eye(2) * 0.01, cut=True, can_start=False)])
    assert b.finish() == []


def _sample(tr: Tracklet, f: int, xy, width: float, depth: float, ray=None, cut=False) -> None:
    tr.frames.append(f)
    tr.times.append(f / FPS)
    tr.xy.append(tuple(xy))
    tr.uv.append((0.0, 0.0))
    tr.conf.append(0.9)
    tr.cov.append(np.eye(2) * 0.01)
    tr.apps.append(None)
    tr.cuts.append(cut)
    tr.widths.append(width)
    tr.depths.append(depth)
    tr.rays.append(ray)
    tr.covpx.append(np.eye(2) * 0.005)


def test_f_m2_12_cut_box_depth_from_the_persons_own_width() -> None:
    """Width x depth = 400 px·m learned from visible frames; a cut box 100 px wide is at depth 4 m on its ray."""
    pc = load_config().players
    tr = Tracklet(1, np.zeros(4), np.eye(4), 0.0)
    for f in range(20):
        _sample(tr, f, (3.0, 2.0), width=80.0, depth=5.0)
    ray = CutRay(g0=np.array([3.0, 0.0]), toward=np.array([0.0, -1.0]), d_min=0.0, d_max=3.0, z0=6.0, dz=-1.0)
    _sample(tr, 20, (3.0, -0.4), width=100.0, depth=float("nan"), ray=ray, cut=True)
    assert refine_cut_depths([tr], pc) == 1
    assert tr.xy[-1] == (3.0, -2.0)  # depth 6 - d = 4 -> d = 2
    assert tr.cov[-1][1, 1] > tr.cov[-1][0, 0]  # uncertain along the ray


def test_f_m2_12_cut_rows_are_marked_by_a_lower_conf() -> None:
    pc = load_config().players
    t = PlayerTracker(load_config())
    tr = Tracklet(1, np.zeros(4), np.eye(4), 0.0)
    _sample(tr, 0, (2.0, 2.0), 80.0, 5.0)
    _sample(tr, 1, (2.0, 2.0), 80.0, float("nan"), cut=True)
    from pickleball_analysis.track.roster import Identity

    idn = Identity(0, tracklets=[tr])
    idn.player_id = "A1"
    t.identities = [idn]
    obs = t.observations()
    assert obs[1].conf == obs[0].conf * pc.cut_conf_scale


def test_f_m2_13_adaptive_noise_scales_only_the_pixel_part(monkeypatch) -> None:
    import pickleball_analysis.track.players as players

    cfg = load_config()
    t = PlayerTracker(cfg)
    extra = np.eye(2) * 0.36  # cut-ray / floor part
    px = np.eye(2) * 0.01
    cands = [Candidate(2.0, 2.0, 0.0, 0.0, 0.9, extra + px, cov_px=px.copy())]
    t.inputs = [(0, 0.0, cands)]
    monkeypatch.setattr(players, "foot_noise_px", lambda *_: 3.0 * float(cfg.players.meas_sigma_px))
    t._adapt_noise()
    assert t.noise_scale == 9.0
    assert np.allclose(cands[0].cov, extra + 9.0 * px)


def test_uncertain_foot_point_just_outside_cannot_enter_the_area() -> None:
    pc = load_config().players
    back = float(pc.margin_back_m)
    xy = np.array([[3.0, 13.4112 + back - 0.2], [3.0, 13.4112 + back - 0.2]])
    cov = np.array([np.eye(2) * 0.01, np.eye(2) * 0.25])  # sigma 0.1 m vs 0.5 m
    assert inside_with_uncertainty(xy, cov, pc).tolist() == [True, False]


def test_finish_twice_keeps_the_result() -> None:
    stream = _stream(_paths(120), n=120)
    md = analyze_detections(stream, FPS, IMAGE_SIZE, load_config())
    assert set(md.players["player_id"]) == {"A1", "A2", "B1", "B2"}
    t = PlayerTracker(load_config())
    from pickleball_analysis.calib.timeline import build_timeline
    from pickleball_analysis.pipeline import player_candidates

    tl = build_timeline(stream, IMAGE_SIZE, load_config())
    for fd in stream:
        t.update(fd.frame, fd.t, player_candidates(fd, tl.at(fd.frame), IMAGE_SIZE, load_config()))
    t.finish()
    first = [idn.player_id for idn in t.identities]
    t.finish()
    assert [idn.player_id for idn in t.identities] == first and len(first) == 4
