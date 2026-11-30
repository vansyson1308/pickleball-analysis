"""M2 — Players, doubles (AC-2.1 .. AC-2.4) on D-SYN via analyze_detections.

Scenarios: end_change_match (full game + 10 rallies after an end change: >= 30 rallies, crossings,
stacking, poaches, splits, 2 spectators + 1 referee standing 1.5 m outside the sideline at the net) and
crossings (frequent stacking / poach / one-up-one-back).

Two modes (docs/DECISIONS.md D2, ACCEPTANCE v2):
- `auto`:   no roster given — the product proposes who the four players are (SPEC §5.4 persons/players, team convention);
- `roster`: the coach tagged each player once (`Scenario.roster()`): the output must carry exactly those ids.

QC readings: IDF1 and ID switches use ground-plane distance <= 0.5 m (motmetrics definition). Distance
error is per player: integral of the builder's smoothed `speed` column vs the true path length.
"""

from __future__ import annotations

import numpy as np
import pytest

from qc.acc import analyzed, id_mapping, require
from qc.sim import metrics_eval as me
from qc.sim import scenarios as S

SCENARIOS = ["end_change_match", "crossings"]
MODES = ["auto", "roster"]


@pytest.fixture(scope="module", params=[f"{s}-{m}" for s in SCENARIOS for m in MODES])
def run(request):
    require("pickleball_analysis", "analyze_detections")
    name, mode = request.param.rsplit("-", 1)
    sc = S.ALL[name]()
    md = analyzed(sc, roster=(mode == "roster"))
    if md.players is None or len(md.players) == 0:
        pytest.skip("players table empty (M2 not built yet)")
    return sc, md, mode


def test_ac_2_1_idf1(run):
    sc, md, _ = run
    r = id_mapping(md, sc)
    assert r["idf1"] >= 0.95, r["idf1"]


def test_ac_2_1_id_switches(run):
    sc, md, _ = run
    sw = me.id_switches(sc.gt.players[["frame", "player_id", "x", "y"]], md.players[["frame", "player_id", "x", "y"]])
    n_r = len(sc.gt.rallies)
    assert sw <= n_r / 10.0, (sw, n_r)


def test_ac_2_1_bystanders_never_players(run):
    sc, md, _ = run
    m = sc.match
    by = [p for p, i in m.persons.items() if i["kind"] != "player"]
    times = np.arange(m.n_frames) / m.fps
    bpos = {p: m.tracks[p].eval(times)[0] for p in by}
    ppos = {p: m.tracks[p].eval(times)[0] for p, i in m.persons.items() if i["kind"] == "player"}
    pl = md.players.dropna(subset=["x", "y"])
    f = pl["frame"].to_numpy().astype(int)
    xy = pl[["x", "y"]].to_numpy(dtype=float)
    dmin_b = np.min([np.linalg.norm(xy - bpos[p][f], axis=1) for p in by], axis=0)
    dmin_p = np.min([np.linalg.norm(xy - ppos[p][f], axis=1) for p in ppos], axis=0)
    on_bystander = (dmin_b < 0.6) & (dmin_p > 1.0)
    assert on_bystander.sum() == 0, int(on_bystander.sum())


def test_ac_2_1_ids_and_teams(run):
    sc, md, _ = run
    assert set(md.players["player_id"].dropna().unique()) <= {"A1", "A2", "B1", "B2"}
    assert set(md.players["team"].dropna().unique()) <= {"A", "B"}
    ids_per_team = md.players.groupby("team")["player_id"].nunique()
    assert (ids_per_team <= 2).all()


def test_ac_2_1_roster_ids_are_kept_verbatim(run):
    """Roster mode: the coach's ids are the output ids — no re-lettering by the team convention, in both games."""
    sc, md, mode = run
    if mode != "roster":
        pytest.skip("auto mode: ids follow the team convention, checked by IDF1")
    mp = id_mapping(md, sc)["mapping"]
    wrong = {pid: gid for pid, gid in mp.items() if pid != gid}
    assert not wrong, f"builder ids mapped to other GT players: {wrong}"
    assert set(md.players["player_id"].dropna().unique()) == set(sc.player_ids())


def test_ac_2_2_position_error(run):
    sc, md, _ = run
    mp = id_mapping(md, sc)["mapping"]
    m = me.position_errors(sc.gt.players, md.players, mp)
    assert len(m) >= 0.8 * len(sc.gt.players)  # coverage: most GT player-frames are reported
    assert m["err"].median() <= 0.15, m["err"].median()


def test_ac_2_2_speed_rmse(run):
    sc, md, _ = run
    mp = id_mapping(md, sc)["mapping"]
    m = me.position_errors(sc.gt.players, md.players, mp)
    d = (m["speed_p"] - m["speed_g"]).dropna()
    rmse = float(np.sqrt(np.mean(d.to_numpy() ** 2)))
    assert rmse <= 0.4, rmse


def test_ac_2_2_distance(run):
    sc, md, _ = run
    mp = id_mapping(md, sc)["mapping"]
    fps = sc.fps
    for pid, gid in mp.items():
        pr = md.players[md.players["player_id"] == pid].sort_values("frame")
        dist_p = float(np.nansum(pr["speed"].to_numpy(dtype=float)) / fps)
        g = sc.gt.players[sc.gt.players["player_id"] == gid].sort_values("frame")
        dist_g = me.path_length(g[["x", "y"]].to_numpy())
        assert abs(dist_p - dist_g) <= 0.05 * dist_g, (pid, gid, dist_p, dist_g)


def test_ac_2_3_two_per_side_and_speed_on_sim(run):
    sc, md, _ = run
    pl = md.players.dropna(subset=["y"])
    side = np.where(pl["y"] < 6.7056, "near", "far")
    assert pl.assign(side=side).groupby(["frame", "side"]).size().max() <= 2
    assert np.nanmax(md.players["speed"].to_numpy(dtype=float)) <= 8.0


def test_singles_mode_does_not_crash():
    require("pickleball_analysis", "analyze_detections")
    sc = S.singles_game()
    md = analyzed(sc)
    if md.players is not None and len(md.players):
        pl = md.players.dropna(subset=["y"])
        side = np.where(pl["y"] < 6.7056, "near", "far")
        assert pl.assign(side=side).groupby(["frame", "side"]).size().max() <= 1


@pytest.mark.own
def test_ac_2_4_own_footage():
    pytest.skip("AC-2.4 is a QC review on D-OWN footage (docs/QC_PROTOCOL.md §3)")
