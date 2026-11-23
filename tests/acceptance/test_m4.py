"""M4 — Rallies, shots, rules, score (AC-4.2 .. AC-4.4; AC-4.1 is test_score.py).

QC readings:
- Rallies are matched to GT by serve time (|t_start difference| <= 1.0 s); team labels are mapped
  through the IDF1 player mapping (builder may call the near team B).
- Shot idx / type are compared on shots matched by hit frame (+-3). Type accuracy = macro average over
  GT types present of per-type recall, over in-play / winner / fault shots (shots ending in the net or
  out are excluded: their intended type is not observable). SPEC §5.7 overlaps are resolved with the
  precedence in qc/sim/shot_ref.py (overhead > lob > speedup > reset > dink > drop > drive); "incoming
  shot fast" = ball speed just before the contact; reset's low-contact clause applies when the hitter's
  feet are not "at the line".
- AC-4.3 final score: metrics["score"]["final"] = [score of team A, score of team B] of the last game,
  in the builder's team naming (mapped to GT). Each of 3 full games must be exact (>= 90 % of 3).
- Parity: every rally with an injected position error must get parity_ok == False; QC additionally
  requires <= 10 % false alarms on correct rallies (QC-chosen bound, not in ACCEPTANCE.md).
"""

from __future__ import annotations

import numpy as np
import pytest

from qc.acc import analyzed, require, team_map
from qc.sim import metrics_eval as me
from qc.sim import scenarios as S

FULL_GAME_SEEDS = (201, 202, 203)


def _need_rallies(md):
    if md.rallies is None or len(md.rallies) == 0:
        pytest.skip("rallies table empty (M4 not built yet)")


@pytest.fixture(scope="module")
def main_run():
    require("pickleball_analysis", "analyze_detections")
    sc = S.end_change_match()
    md = analyzed(sc)
    _need_rallies(md)
    return sc, md


def _rally_pairs(sc, md):
    return me.match_by_time(sc.gt.rallies["t_start"], md.rallies["t_start"], tol_s=1.0)["pairs"]


def test_ac_4_2_rally_count_exact(main_run):
    sc, md = main_run
    assert len(md.rallies) == len(sc.gt.rallies)


def test_ac_4_2_rally_winner(main_run):
    sc, md = main_run
    tm = team_map(md, sc)
    pairs = _rally_pairs(sc, md)
    gr, pr = sc.gt.rallies, md.rallies.reset_index(drop=True)
    ok = [tm.get(pr.loc[p, "winner_team"]) == gr.loc[g, "winner_team"] for g, p in pairs]
    assert len(pairs) == len(gr)
    assert np.mean(ok) >= 0.95, np.mean(ok)


def _shot_pairs(sc, md):
    gs, ps = sc.gt.shots, md.shots.reset_index(drop=True)
    r = me.match_events(gs["frame"], ps["frame"], tol=3)
    return gs, ps, r["pairs"]


def test_ac_4_2_shot_idx(main_run):
    sc, md = main_run
    gs, ps, pairs = _shot_pairs(sc, md)
    ok = [int(ps.loc[p, "idx"]) == int(gs.loc[g, "idx"]) for g, p in pairs]
    assert len(pairs) >= 0.9 * len(gs)
    assert np.mean(ok) >= 0.95, np.mean(ok)


def test_ac_4_2_shot_type_macro(main_run):
    sc, md = main_run
    gs, ps, pairs = _shot_pairs(sc, md)
    keep = [(g, p) for g, p in pairs if gs.loc[g, "outcome"] not in ("error_net", "error_out")]
    per = {}
    for g, p in keep:
        t = gs.loc[g, "shot_type"]
        per.setdefault(t, []).append(str(ps.loc[p, "shot_type"]).lower() == t)
    macro = np.mean([np.mean(v) for v in per.values()])
    detail = {k: round(float(np.mean(v)), 2) for k, v in per.items()}
    assert macro >= 0.85, detail


def test_ac_4_2_two_bounce_faults():
    require("pickleball_analysis", "analyze_detections")
    sc = S.two_bounce_faults()
    md = analyzed(sc)
    _need_rallies(md)
    gs, ps, pairs = _shot_pairs(sc, md)
    pm = dict(pairs)
    faults = gs.index[gs["outcome"] == "fault_two_bounce"].tolist()
    assert len(faults) >= 8
    hit = [g in pm and ps.loc[pm[g], "outcome"] == "fault_two_bounce" for g in faults]
    assert np.mean(hit) >= 0.90, np.mean(hit)


def _final(md, sc):
    fin = md.metrics["score"]["final"]
    tm = team_map(md, sc)
    if isinstance(fin, dict):
        return {tm.get(k, k): v for k, v in fin.items()}
    a, b = fin
    # list in builder team order [A, B]
    return {tm.get("A", "A"): a, tm.get("B", "B"): b}


def test_ac_4_3_final_score_full_games():
    require("pickleball_analysis", "analyze_detections")
    exact = []
    for seed in FULL_GAME_SEEDS:
        sc = S.full_game(seed)
        md = analyzed(sc)
        _need_rallies(md)
        gt = sc.match.games[-1]["final"]
        exact.append(_final(md, sc) == gt)
    assert np.mean(exact) >= 0.90, exact


def test_ac_4_3_parity_flags_injected_errors():
    require("pickleball_analysis", "analyze_detections")
    sc = S.parity_errors()
    md = analyzed(sc)
    _need_rallies(md)
    pairs = _rally_pairs(sc, md)
    gr, pr = sc.gt.rallies, md.rallies.reset_index(drop=True)
    inj = [p for g, p in pairs if not gr.loc[g, "parity_ok"]]
    good = [p for g, p in pairs if gr.loc[g, "parity_ok"]]
    assert len(inj) >= 3
    assert all(pr.loc[p, "parity_ok"] is False or pr.loc[p, "parity_ok"] == False for p in inj)  # noqa: E712
    false_alarm = [pr.loc[p, "parity_ok"] == False for p in good]  # noqa: E712
    assert np.mean(false_alarm) <= 0.10


def test_nvz_faults_reported():
    """Gross NVZ volley faults (feet >= 0.4 m inside): reported as fault_nvz or left uncertain, never as a
    clean in-play shot (RULES_DIGEST §5: report what cannot be judged as UNCERTAIN, never FAULT)."""
    require("pickleball_analysis", "analyze_detections")
    sc = S.nvz_faults()
    md = analyzed(sc)
    _need_rallies(md)
    gs, ps, pairs = _shot_pairs(sc, md)
    pm = dict(pairs)
    faults = gs.index[gs["outcome"] == "fault_nvz"].tolist()
    got = [g in pm and ps.loc[pm[g], "outcome"] in ("fault_nvz", "unknown") for g in faults]
    assert np.mean(got) >= 0.90, got


def test_nvz_faults_called_with_pose():
    """With the hitter's ankles in the stream (QC 2026-11-24, ACCEPTANCE M4 round 3), gross NVZ volley faults are called
    fault_nvz (>= 0.85) and clean shots are not (false fault_nvz <= 0.05). Control: every true fault's feet stand >= 0.4 m
    inside the NVZ (the scene's own truth, asserted first)."""
    require("pickleball_analysis", "analyze_detections")
    from qc.sim.court import NET_Y, NVZ_DEPTH

    sc = S.nvz_faults_pose()
    gs = sc.gt.shots
    tf = gs[gs["outcome"] == "fault_nvz"]
    assert len(tf) >= 10 and (NVZ_DEPTH - (tf["feet_y"] - NET_Y).abs() >= 0.4).all(), "control: scene faults"
    md = analyzed(sc)
    _need_rallies(md)
    gs, ps, pairs = _shot_pairs(sc, md)
    pm = dict(pairs)
    faults = gs.index[gs["outcome"] == "fault_nvz"].tolist()
    called = [g in pm and ps.loc[pm[g], "outcome"] == "fault_nvz" for g in faults]
    clean = [g for g in gs.index if gs.loc[g, "outcome"] != "fault_nvz" and g in pm]
    false = [ps.loc[pm[g], "outcome"] == "fault_nvz" for g in clean]
    assert np.mean(called) >= 0.85 and np.mean(false) <= 0.05, (
        np.mean(called),
        len(faults),
        np.mean(false),
        len(clean),
    )


@pytest.mark.own
def test_ac_4_4_own_footage():
    pytest.skip("AC-4.4 is evaluated by QC against D-OWN-GT labels")


# ------------------------------------------------------------------ AC-4.6 (DECISIONS D23): M3's shortfalls, M4 exit gates
@pytest.mark.parametrize("kind", ["clean", "weak_detector"])
def test_ac_4_6_sim_hit_recall(kind):
    """AC-3.1b's hit recall at its M3 value (.92 clean, .80 weak_detector); M3 closed at .901 / .765 (round 10); floor
    re-based to .894 / .761 by QC's corpus fix (M4 round 1, Answer 34; test_m3.py keeps the floor)."""
    from test_m3 import AC46_RECALL, TOL, _end_change_run, _events, me  # noqa: PLC0415

    sc, md = _end_change_run(kind)
    r = me.match_events(sc.gt.hits["frame"], _events(md, "hit")["frame"], tol=TOL)
    assert r["recall"] >= AC46_RECALL[kind], (kind, {k: v for k, v in r.items() if k != "pairs"})
