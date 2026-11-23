"""M3 — Ball, 3-D, hits, bounces (AC-3.1 .. AC-3.5) on D-SYN via analyze_detections.

QC readings:
- GT bounces include every ball-ground contact while the ball is visible, also the ones that end a
  rally (double bounce / out); the ball disappears <= 0.4 s after the rally-ending event.
- Shot-level 3-D quantities (AC-3.2) are compared on shots matched by hit frame (+-3), excluding
  shots that hit the net; launch speed = |v| at contact, apex = max ball-centre z before the first
  bounce / next contact, net clearance = ball-centre z at the net plane minus net height there.
- Correct hitter: auto mode through the IDF1 identity mapping (builder ids may be permuted); roster mode (v2.3, the
  product's normal mode) literally - the hit carries the tagged id.
- The 2-D track itself is gated first, in tests/acceptance/test_m3_ball.py (AC-3.0).
- AC-3.1b (added 2026-11-16, round 4b): hit recall AND precision on `end_change_match` (293 hits), clean and with the
  `weak_detector` stream of test_m3_ball.py - the simulator's view of what round 4 did to real footage (QC, L):
  4e4f85c clean .925 / .922, weak .819 / .842; e278744 clean .857 / .977, weak .700 / .976.
- Rounds: AC-3.1 is the gate of M3 round 3 (it needs no 3-D: a bounce's x, y is the ground projection of the contact
  pixel); AC-3.2 / AC-3.3 are the gate of round 4 (2026-11-13: they fail, no longer skip, while `shots` is empty or the
  ball has no x, y, z).
"""

from __future__ import annotations

import subprocess
import sys

import numpy as np
import pytest

from qc.acc import ROOT, analyzed, id_mapping, require
from qc.sim import metrics_eval as me
from qc.sim import scenarios as S

TOL = 3


MODES = [
    "auto",
    "roster",
]  # roster = the product's normal mode (DECISIONS D2): the hitter must carry the tagged id itself


@pytest.fixture(scope="module", params=[f"{s}-{m}" for s in ["end_change_match", "high_fps"] for m in MODES])
def run(request):
    require("pickleball_analysis", "analyze_detections")
    name, mode = request.param.rsplit("-", 1)
    sc = S.ALL[name]()
    md = analyzed(sc, roster=(mode == "roster"))
    return sc, md, mode


def _events(md, kind):
    """M3 round 3 is the current round: a build without events fails AC-3.1, it does not skip it."""
    assert md.events is not None and (md.events["type"] == kind).any(), f"no `{kind}` events in the events table"
    return md.events[md.events["type"] == kind].reset_index(drop=True)


def _tol(sc):
    return TOL  # AC-3.1: +-3 frames, literally (also at 60 fps)


# end_change_match bounce F1 0.89 from 2026-11-19 (round 5): it passed 0.90 only while the fitted depth retyped 2-D hits as
# floor, which D-PUB refutes (F-v2-36). Back to 0.90 with the depth fix (ACCEPTANCE M3 round 6, part B).
BOUNCE_F1 = {"end_change_match": 0.89}


def test_ac_3_1_bounce_f1_and_landing(run):
    sc, md, _ = run
    gb = sc.gt.bounces
    pb = _events(md, "bounce")
    r = me.match_events(gb["frame"], pb["frame"], tol=_tol(sc))
    assert r["f1"] >= BOUNCE_F1.get(sc.name.split("[")[0], 0.90), r
    err = [np.hypot(gb.loc[g, "x"] - pb.loc[p, "x"], gb.loc[g, "y"] - pb.loc[p, "y"]) for g, p in r["pairs"]]
    assert np.nanmedian(err) <= 0.25, np.nanmedian(err)


def test_ac_3_1_hit_f1_and_player(run):
    sc, md, mode = run
    gh = sc.gt.hits
    ph = _events(md, "hit")
    r = me.match_events(gh["frame"], ph["frame"], tol=_tol(sc))
    assert r["f1"] >= 0.90, r
    if mode == "roster":
        mp = {p: p for p in sc.player_ids()}  # tagged ids are the truth's ids: no mapping
    else:
        mp = id_mapping(md, sc)["mapping"]
    ok = [mp.get(ph.loc[p, "player_id"]) == gh.loc[g, "player_id"] for g, p in r["pairs"]]
    assert np.mean(ok) >= 0.95, np.mean(ok)


def _matched_shots(sc, md):
    gs = sc.gt.shots
    ps = md.shots.reset_index(drop=True)
    r = me.match_events(gs["frame"], ps["frame"], tol=_tol(sc))
    return [(gs.iloc[g], ps.iloc[p]) for g, p in r["pairs"]]


def test_ac_3_2_speed_apex_clearance(run):
    sc, md, _ = run
    assert md.shots is not None and len(md.shots) > 0, (
        "shots table empty (M3 round 4: one row per hit, from the 3-D fit)"
    )
    pairs = [(g, p) for g, p in _matched_shots(sc, md) if g["outcome"] != "error_net"]
    sp = [abs(p["speed_out"] - g["speed_out"]) / g["speed_out"] for g, p in pairs if np.isfinite(p["speed_out"])]
    ap = [abs(p["apex_z"] - g["apex_z"]) for g, p in pairs if np.isfinite(p["apex_z"])]
    nc = [
        abs(p["net_clearance"] - g["net_clearance"])
        for g, p in pairs
        if np.isfinite(p["net_clearance"]) and np.isfinite(g["net_clearance"])
    ]
    assert len(sp) >= 0.8 * len(pairs) and len(nc) >= 0.7 * len(pairs)
    assert np.median(sp) <= 0.10, np.median(sp)
    assert np.median(ap) <= 0.25, np.median(ap)
    assert np.median(nc) <= 0.10, np.median(nc)


def test_ac_3_3_airborne_ball_not_ground_projected(run):
    """3-D ball positions of airborne frames must come from the physics fit: wherever the builder reports
    x, y, z for a ball higher than 0.5 m, its height and ground position must be close to the truth (a
    ground-homography projection of an airborne ball is metres off and has z = 0)."""
    sc, md, _ = run
    b = md.ball.dropna(subset=["x", "y", "z"])
    assert len(b) > 0, "no ball row has x, y, z (M3 round 4: the 3-D fit)"
    g = sc.gt.ball.set_index("frame")
    b = b[b["frame"].isin(g.index)]
    gz = g.loc[b["frame"], "z"].to_numpy()
    air = gz > 0.5
    assert air.sum() > 100
    bz = b["z"].to_numpy()[air]
    dxy = np.hypot(
        b["x"].to_numpy()[air] - g.loc[b["frame"], "x"].to_numpy()[air],
        b["y"].to_numpy()[air] - g.loc[b["frame"], "y"].to_numpy()[air],
    )
    assert np.median(np.abs(bz - gz[air])) <= 0.3
    assert np.median(dxy) <= 0.5
    assert np.nanmax(md.shots["speed_out"].to_numpy(dtype=float), initial=0.0) <= 35.0


def test_ac_3_4_label_and_train_smoke():
    require("pickleball_analysis.cli", "main")
    code = "import sys; from pickleball_analysis.cli import main; sys.argv=['pba']+sys.argv[1:]; sys.exit(main())"
    r = subprocess.run(
        [sys.executable, "-c", code, "label", "--help"], cwd=ROOT, capture_output=True, text=True, timeout=120
    )
    assert r.returncode == 0, r.stderr[-2000:]
    script = ROOT / "scripts" / "train_ball.py"
    if not script.exists():
        pytest.skip("scripts/train_ball.py not present yet (M3b)")
    r = subprocess.run([sys.executable, str(script), "--help"], cwd=ROOT, capture_output=True, text=True, timeout=300)
    assert r.returncode == 0, r.stderr[-2000:]


@pytest.mark.own
def test_ac_3_5_own_footage():
    pytest.skip("AC-3.5 is evaluated by QC against D-OWN-GT labels")


# ------------------------------------------------------------------ AC-3.1b (round 4b): depth must not cost hits
# weak_detector precision 0.90 until 2026-11-19: reached only by a depth veto that refutes true contacts on D-PUB (QC audit
# m3_round5_wip, F-v2-36); back to 0.90 when the fitted depth is consistent on real footage (ACCEPTANCE M3 round 5).
# From 2026-11-21 (M3 closed, DECISIONS D23): the recall floors are the round-10 values (.901 / .765, never worse); the
# gate values .92 / .80 are M4 exit gates (AC-4.6, tests/acceptance/test_m4.py::test_ac_4_6_sim_hit_recall).
# Re-based once on 2026-11-23 (ACCEPTANCE M4 › Answer 34): heads retrained on QC's corrected corpus labels (Question 30) give
# .894 / .761; the clean floor follows QC's own label fix to 0.89. Never worse than that from M4 round 2 on.
RECALL_PRECISION = {"clean": (0.89, 0.92), "weak_detector": (0.76, 0.85)}
AC46_RECALL = {"clean": 0.92, "weak_detector": 0.80}
_B: dict = {}


def _end_change_run(kind):
    pa = require("pickleball_analysis", "analyze_detections")
    if kind not in _B:
        sc = S.end_change_match()
        if kind == "clean":
            md = analyzed(sc)
        else:
            sys.path.insert(0, str(ROOT / "tests" / "acceptance"))
            from test_m3_ball import _hazard_stream

            md = pa.analyze_detections(_hazard_stream(sc, kind), sc.fps, sc.image_size, None, sc.match_meta())
        _B[kind] = (sc, md)
    return _B[kind]


@pytest.mark.parametrize("kind", list(RECALL_PRECISION))
def test_ac_3_1b_hit_recall_and_precision(kind):
    """A contact the 2-D path shows is not withheld because its flight cannot be fitted (SPEC 5.6 v2.8)."""
    sc, md = _end_change_run(kind)
    r = me.match_events(sc.gt.hits["frame"], _events(md, "hit")["frame"], tol=TOL)
    r_min, p_min = RECALL_PRECISION[kind]
    assert r["recall"] >= r_min and r["precision"] >= p_min, (kind, {k: v for k, v in r.items() if k != "pairs"})
