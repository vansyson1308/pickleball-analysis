"""M2 player tracking: Kalman/RTS, appearance descriptors, identity linking, teams, side cap, re-ID across gaps."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest
from synth_helpers import IMAGE_SIZE, linear_path, make_stream

from pickleball_analysis import analyze_detections, load_config
from pickleball_analysis.geometry import NET_Y_M
from pickleball_analysis.io.detections import load_detections, save_detections
from pickleball_analysis.track import kalman as kf
from pickleball_analysis.track.appearance import DIM, frame_descriptors, hellinger, occluded_fraction
from pickleball_analysis.track.players import (
    Candidate,
    LinkParams,
    TrackletBuilder,
    assign_teams,
    cap_per_side,
    link_identities,
)
from pickleball_analysis.types import Box

FPS = 30.0


def _static(x: float, y: float, n: int) -> list[tuple[float, float]]:
    return [(x, y)] * n


def _analyze(stream, **kw):
    return analyze_detections(stream, FPS, IMAGE_SIZE, load_config(), **kw)


# ------------------------------------------------------------------ Kalman / RTS
def test_rts_recovers_constant_velocity_and_bridges_gaps() -> None:
    rng = np.random.default_rng(0)
    t = np.arange(90) / FPS
    true = np.c_[1.0 + 2.0 * t, 3.0 - 1.0 * t]
    z = true + rng.normal(0, 0.05, true.shape)
    z[40:50] = np.nan  # missing measurements: prediction only
    r = np.repeat((0.05**2 * np.eye(2))[None], len(t), axis=0)
    s, p = kf.rts_smooth(t, z, r, q=1.0, speed_sigma=2.0)
    assert np.median(np.linalg.norm(s[:, :2] - true, axis=1)) < 0.03
    assert np.median(np.hypot(s[10:, 2], s[10:, 3])) == pytest.approx(np.hypot(2.0, 1.0), rel=0.05)
    assert np.isfinite(s).all() and (np.linalg.eigvalsh(p[45]) > 0).all()


# ------------------------------------------------------------------ appearance
def _shirt_image(colours: list[tuple[int, int, int]], width: int = 100) -> np.ndarray:
    img = np.zeros((400, width * len(colours), 3), np.uint8)
    for i, c in enumerate(colours):
        img[:, i * width : (i + 1) * width] = c
    return img


def test_descriptors_separate_colours_and_skip_occluded_torsos() -> None:
    img = _shirt_image([(255, 255, 255), (20, 20, 20), (0, 0, 200)])
    boxes = [Box(10, 50, 90, 350, 0.9), Box(110, 50, 190, 350, 0.9), Box(210, 50, 290, 350, 0.9)]
    d = frame_descriptors(img, boxes, max_occlusion=0.25)
    assert all(x is not None and x.shape == (DIM,) and x.sum() == pytest.approx(1.0) for x in d)
    assert hellinger(d[0], d[0]) == pytest.approx(0.0, abs=1e-9)
    assert hellinger(d[0], d[1]) > 0.5 and hellinger(d[1], d[2]) > 0.5  # white / black / red differ
    front = Box(15, 80, 95, 380, 0.9)  # stands in front of box 0 (feet lower in the image)
    assert occluded_fraction(boxes[0], [boxes[0], front]) > 0.9
    assert frame_descriptors(img, [boxes[0], front], max_occlusion=0.25)[0] is None


def test_appearance_round_trips_through_detections_file(tmp_path) -> None:
    stream, _ = make_stream({"p": _static(1.0, 2.0, 3)}, 3, FPS)
    stream[0].appearance = [np.full(DIM, 1.0 / DIM)]
    stream[1].appearance = [None]
    path = save_detections(stream, tmp_path / "d.jsonl.gz")
    back = list(load_detections(path))
    assert back[0].appearance is not None and np.allclose(back[0].appearance[0], 1.0 / DIM, atol=1e-3)
    assert back[1].appearance == [None] and back[2].appearance is None


# ------------------------------------------------------------------ tracklets + identity linking (world-level)
def _run_builder(tracks: dict[str, list], n: int, apps: dict[str, np.ndarray] | None = None, drop=None):
    cfg = load_config()
    b = TrackletBuilder(cfg)
    for f in range(n):
        cands = []
        for name, path in tracks.items():
            if path[f] is None or (drop and drop(name, f)):
                continue
            cands.append(
                Candidate(
                    path[f][0], path[f][1], 0.0, 0.0, 0.9, np.eye(2) * 0.03**2, None if apps is None else apps[name]
                )
            )
        b.update(f, f / FPS, cands)
    return b.finish(), LinkParams.from_config(cfg, "doubles")


def test_referee_outside_the_sideline_never_gets_an_identity() -> None:
    n = 120
    tracks = {
        "p1": _static(1.5, 2.0, n),
        "p2": _static(4.5, 2.0, n),
        "p3": _static(1.5, 11.0, n),
        "p4": _static(4.5, 11.0, n),
        "ref": _static(7.6, NET_Y_M, n),  # inside the 1.8 m candidate margin, outside the playing area
    }
    tls, prm = _run_builder(tracks, n)
    idents = link_identities(tls, prm)
    assert len(idents) == 4
    for idn in idents:
        assert all(abs(x - 7.6) > 1.0 for tr in idn.tracklets for x, _ in tr.xy)


def test_long_occlusion_relinked_by_appearance_not_by_proximity() -> None:
    """Two far players are hidden for 3 s; when they reappear swapped in x, appearance keeps the identities."""
    n = 240
    red, blue = np.zeros(DIM), np.zeros(DIM)
    red[0], blue[10] = 1.0, 1.0
    a = _static(1.5, 11.0, 60) + [None] * 90 + _static(4.5, 11.0, 90)
    b = _static(4.5, 11.0, 60) + [None] * 90 + _static(1.5, 11.0, 90)
    tracks = {"red": a, "blue": b, "n1": _static(1.5, 2.0, n), "n2": _static(4.5, 2.0, n)}
    tls, prm = _run_builder(
        tracks, n, apps={"red": red, "blue": blue, "n1": red * 0 + 1 / DIM, "n2": red * 0 + 1 / DIM}
    )
    idents = link_identities(tls, prm)
    far = [idn for idn in idents if idn.tracklets[0].xy[0][1] > NET_Y_M]
    assert len(far) == 2
    for idn in far:
        assert len(idn.tracklets) == 2
        x0, x1 = idn.tracklets[0].xy[0][0], idn.tracklets[1].xy[0][0]
        assert abs(x0 - x1) > 2.0  # followed the person to the other court half


def test_teams_near_end_is_a_and_right_court_is_number_one() -> None:
    n = 60
    tracks = {
        "nl": _static(1.5, 2.0, n),
        "nr": _static(4.5, 2.0, n),
        "fl": _static(4.5, 11.0, n),  # far team's right court is at small X (they face -Y)
        "fr": _static(1.5, 11.0, n),
    }
    tls, prm = _run_builder(tracks, n)
    idents = link_identities(tls, prm)
    assign_teams(idents, 2, list(range(n)))
    names = {idn.player_id: idn.tracklets[0].xy[0] for idn in idents}
    assert names["A1"] == (4.5, 2.0) and names["A2"] == (1.5, 2.0)
    assert names["B1"] == (1.5, 11.0) and names["B2"] == (4.5, 11.0)


def test_identity_follows_players_through_an_end_change() -> None:
    """Teams walk round the post to the other end: ids follow the people (team A ends up on the far side)."""
    n = 360
    walk = 240
    tracks = {}
    starts = {"a1": (4.5, 2.0), "a2": (1.5, 2.0), "b1": (1.5, 11.0), "b2": (4.5, 11.0)}
    lanes = {"a1": -0.3, "a2": -0.75, "b1": -1.1, "b2": -1.45}  # inside the 1.8 m candidate margin
    for k, (x, y) in starts.items():
        y_end = 13.4112 - y
        stay = _static(x, y, 60)
        p1 = linear_path((x, y), (lanes[k], y), 60)
        p2 = linear_path((lanes[k], y), (lanes[k], y_end), walk - 120)
        p3 = linear_path((lanes[k], y_end), (6.1 - x, y_end), 60)
        tracks[k] = stay + p1 + p2 + p3 + _static(6.1 - x, y_end, n - 60 - walk)
    stream, _ = make_stream(tracks, n, FPS)
    pl = _analyze(stream).players
    assert set(pl["player_id"]) == {"A1", "A2", "B1", "B2"}
    last = pl[pl["frame"] == n - 1].set_index("player_id")
    assert (last.loc[["A1", "A2"], "y"] > NET_Y_M).all() and (last.loc[["B1", "B2"], "y"] < NET_Y_M).all()
    assert pl.groupby("player_id").size().min() >= 0.95 * n


def test_cap_per_side_drops_the_row_closest_to_the_net() -> None:
    df = pd.DataFrame(
        {
            "frame": [0, 0, 0, 0],
            "player_id": ["A1", "A2", "B1", "B2"],
            "y": [1.0, 3.0, 6.5, 12.0],
            "x": [1.0, 2.0, 3.0, 4.0],
        }
    )
    out = cap_per_side(df, 2)
    assert sorted(out["player_id"]) == ["A1", "A2", "B2"]


def test_singles_one_per_side() -> None:
    n = 60
    tracks = {"s1": _static(3.0, 1.0, n), "s2": _static(3.0, 12.0, n), "extra": _static(1.0, 3.0, n)}
    stream, _ = make_stream(tracks, n, FPS)
    from pickleball_analysis.types import MatchMeta

    pl = _analyze(stream, match_meta=MatchMeta(mode="singles")).players
    assert set(pl["player_id"]) == {"A1", "B1"}
    side = np.where(pl["y"] < NET_Y_M, 0, 1)
    assert pl.assign(side=side).groupby(["frame", "side"]).size().max() == 1


# ------------------------------------------------------------------ foot points, bridging, plausibility
class _Plane:
    """Toy ground mapper: 1 px = 1 cm, v grows towards the camera (y decreases)."""

    def image_to_ground(self, uv):
        uv = np.asarray(uv, float).reshape(-1, 2)
        return np.c_[uv[:, 0] / 100.0, (720.0 - uv[:, 1]) / 100.0]


def test_cut_box_becomes_pseudo_foot_towards_the_camera() -> None:
    from pickleball_analysis.track.players import foot_observations

    pc = load_config().players
    boxes = [Box(100, 300, 160, 719.5, 0.9), Box(300, 300, 360, 600, 0.9), Box(0, 300, 40, 600, 0.9)]
    fo = foot_observations(boxes, _Plane(), (1280, 720), pc)
    xy, cov, cut = fo.xy, fo.cov, fo.cut
    assert fo.can_start.tolist() == [False, True, True]  # no 3-D camera: a cut box may only continue a tracklet
    assert cut.tolist() == [True, False, False]
    assert xy[0][1] == pytest.approx(0.01 - pc.cut_offset_m)  # bottom edge moved towards the camera
    assert cov[0][1, 1] > pc.cut_sigma_m**2 and cov[0][0, 0] < 0.01  # vague in depth, sharp sideways
    assert xy[1].tolist() == pytest.approx([3.3, 1.2])
    assert cov[2][0, 0] > 10 * cov[1][0, 0]  # box touching the left edge: horizontal centre unreliable


def test_occlusion_bridge_only_when_hidden_behind_a_box() -> None:
    from pickleball_analysis.track.players import Observation, _occlusion_bridge

    a = Observation(0, 0.0, "B1", 0, 500.0, 400.0, 2.0, 10.0, 0.9)
    b = Observation(60, 2.0, "B1", 0, 520.0, 400.0, 2.2, 10.0, 0.9)
    hide = {f: np.array([[450.0, 200.0, 600.0, 700.0]]) for f in range(1, 60)}
    assert _occlusion_bridge(hide, 4.0, 0.5)(a, b)
    assert not _occlusion_bridge({}, 4.0, 0.5)(a, b)
    behind = {f: np.array([[450.0, 200.0, 600.0, 380.0]]) for f in range(1, 60)}  # box ends above the feet
    assert not _occlusion_bridge(behind, 4.0, 0.5)(a, b)
    assert not _occlusion_bridge(hide, 1.0, 0.5)(a, b)  # too long


def test_noisy_jump_never_reported_above_max_speed() -> None:
    from pickleball_analysis.track.players import Observation, build_players_table

    cfg = load_config()
    r = np.eye(2) * 0.3**2
    obs = [Observation(f, f / FPS, "A1", 0, 0, 0, 1.0, 2.0, 0.9, r) for f in range(30)]
    obs += [Observation(f, f / FPS, "A1", 0, 0, 0, 3.2, 2.0, 0.9, r) for f in range(33, 60)]
    pl = build_players_table(obs, list(range(60)), [f / FPS for f in range(60)], cfg)
    assert pl["speed"].max() <= cfg.players.max_speed_mps


def test_overlapping_continuation_trims_the_previous_tail() -> None:
    """A tracklet's tail overlaps the person's continuation (e.g. it drifted onto another box): link + trim."""
    n = 120
    true = _static(2.0, 2.0, n)
    first = true[:60] + [None] * 60
    second = [None] * 50 + true[50:]
    app = np.full(DIM, 1.0 / DIM)
    tls, prm = _run_builder({"first": first}, n, apps={"first": app})
    tls2, _ = _run_builder({"second": second}, n, apps={"second": app})
    for k, tr in enumerate(tls2):
        tr.tid = 1000 + k
    idents = link_identities(sorted(tls + tls2, key=lambda t: t.start_t), prm)
    assert len(idents) == 1 and len(idents[0].tracklets) == 2
    assert idents[0].tracklets[0].frames[-1] < 50  # tail trimmed where the continuation starts


def test_frame_stride_still_creates_identities() -> None:
    """Every 3rd frame processed (video.frame_stride 3): tentative tracklets must survive one missed step."""
    n = 30
    spots = {"a": (1.5, 2.0), "b": (4.5, 2.0), "c": (1.5, 11.0), "d": (4.5, 11.0)}
    stream, _ = make_stream({k: _static(x, y, n) for k, (x, y) in spots.items()}, n, FPS, shuffle_seed=None)
    for k, fd in enumerate(stream):
        fd.frame, fd.t = 3 * k, 3 * k / FPS
        if k % 2:
            fd.persons = fd.persons[:-1]  # every other processed frame one player is missed
    pl = _analyze(stream).players
    assert set(pl["player_id"]) == {"A1", "A2", "B1", "B2"}


def _colour(k: int) -> np.ndarray:
    a = np.zeros(DIM)
    a[k] = 1.0
    return a


def test_tracklet_split_where_appearance_changes() -> None:
    """Stage 1 swapped people (same place, different shirt from frame 60): the tracklet is cut there."""
    import itertools

    from pickleball_analysis.track.players import split_on_appearance_change

    n = 120
    tls, _ = _run_builder({"p": _static(2.0, 2.0, n)}, n, apps={"p": _colour(0)})
    tr = tls[0]
    tr.apps = [_colour(0) if k < 60 else _colour(10) for k in range(len(tr))]
    pieces = split_on_appearance_change(tr, 20, 0.45, itertools.count(100))
    assert [p.frames[0] for p in pieces] == [0, 60]
    assert pieces[0].appearance[0] == pytest.approx(1.0) and pieces[1].appearance[10] == pytest.approx(1.0)
    same, _ = _run_builder({"p": _static(2.0, 2.0, n)}, n, apps={"p": _colour(0)})
    assert len(split_on_appearance_change(same[0], 20, 0.45, itertools.count(100))) == 1


def test_no_net_crossing_link_without_a_break_and_a_close_match() -> None:
    """A far player vanishes and a similar-looking near tracklet appears 2 s later: not the same person."""
    n = 150
    look = _colour(3)
    far = _static(2.0, 11.0, 60) + [None] * 90
    near_new = [None] * 120 + _static(2.0, 4.0, 30)
    tracks = {"far": far, "near_new": near_new, "n1": _static(1.5, 2.0, n), "n2": _static(4.5, 2.0, n)}
    apps = {"far": look, "near_new": look, "n1": _colour(20), "n2": _colour(30)}
    tls, prm = _run_builder(tracks, n, apps=apps)
    idents = link_identities(tls, prm)
    far_id = [idn for idn in idents if idn.tracklets[0].xy[0][1] > NET_Y_M][0]
    assert len(far_id.tracklets) == 1  # gap 2 s < link_side_change_gap_s: never crosses the net


def test_long_continuation_preempts_a_short_fragment() -> None:
    """A 0.5-s fragment grabs the identity first; the long continuation starting during it (in a later assignment
    window) takes the identity over and the fragment is unlinked."""
    n = 150
    look = _colour(5)
    first = _static(3.0, 11.0, 30) + [None] * 120
    frag = [None] * 60 + [(3.0, 16.5)] * 15 + [None] * 75  # reachable from "first", not from "cont"
    cont = [None] * 72 + _static(3.1, 11.2, 78)
    tracks = {"first": first, "frag": frag, "cont": cont, "n1": _static(1.5, 2.0, n), "n2": _static(4.5, 2.0, n)}
    apps = {"first": look, "frag": None, "cont": look, "n1": _colour(20), "n2": _colour(30)}
    tls, prm = _run_builder(tracks, n, apps=apps)
    idents = link_identities(tls, prm)
    far_id = [idn for idn in idents if idn.tracklets[0].xy[0][1] > NET_Y_M][0]
    assert far_id.tracklets[-1].frames[-1] == n - 1  # the long continuation is the identity's
    assert all(t.frames[0] != 60 for t in far_id.tracklets)  # the fragment was unlinked
