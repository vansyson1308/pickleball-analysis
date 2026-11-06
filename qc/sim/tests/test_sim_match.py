"""Self-consistency of simulated matches (ground truth must be physically and rule consistent)."""

import json

import numpy as np
import pytest

from qc.sim import physics as ph
from qc.sim import scenarios as S
from qc.sim.court import (
    COURT_L,
    COURT_W,
    NET_Y,
    NVZ_DEPTH,
    dist_from_net,
    in_court,
    net_height,
)
from qc.sim.detections import ball_truth, person_boxes_true
from qc.sim.score_ref import RefScore
from qc.sim.shot_ref import classify

SCEN = ["basic_game", "crossings", "two_bounce_faults", "nvz_faults", "parity_errors", "end_change_match"]


@pytest.fixture(scope="module", params=SCEN)
def sc(request):
    return S.ALL[request.param]()


def _in_play(s):
    return s["outcome"] in (None, "winner")


def test_deterministic():
    a = S.make("x", S.SimConfig(seed=77, max_rallies=3))
    b = S.make("x", S.SimConfig(seed=77, max_rallies=3))
    assert len(a.match.shots) == len(b.match.shots)
    assert np.allclose(a.gt.ball[["x", "y", "z"]].to_numpy(), b.gt.ball[["x", "y", "z"]].to_numpy())
    assert a.raw["frames"][50]["persons"] == b.raw["frames"][50]["persons"]


def test_in_play_shots_clear_net_and_land_in(sc):
    for s in sc.match.shots:
        fl = s["flight"]
        if _in_play(s):
            assert fl.net_hit is None
            assert s["net_clearance"] >= 0.05 - 1e-9
            nc = ph.net_crossing(fl)
            assert nc is not None and nc[2] > float(net_height(nc[1]))
            lx, ly = s["proj_landing"]
            assert in_court(lx, ly, margin=0.1)
        elif s["outcome"] == "error_net":
            assert fl.net_hit is not None
            assert s["net_clearance"] < 0
        elif s["outcome"] == "error_out":
            lx, ly = s["proj_landing"]
            assert not in_court(lx, ly, margin=-0.2)


def test_landing_in_opponent_half(sc):
    for s in sc.match.shots:
        if not _in_play(s):
            continue
        ly = s["proj_landing"][1]
        assert (ly > NET_Y) == (s["side"] == "near")


def test_serves_diagonal_and_from_behind_baseline(sc):
    for s in sc.match.shots:
        if s["idx"] != 1:
            continue
        fy = s["feet"][1]
        assert fy < 0 if s["side"] == "near" else fy > COURT_L
        if _in_play(s):
            lx, ly = s["proj_landing"]
            # diagonal: landing on the other half laterally (X mirrored about the centre line)
            assert (s["feet"][0] - COURT_W / 2) * (lx - COURT_W / 2) < 0
            assert dist_from_net(ly) > NVZ_DEPTH  # clears the NVZ (line included)


def test_bounces_on_ground_in_gt(sc):
    xyz = ball_truth(sc.match)
    for _, b in sc.gt.bounces.iterrows():
        # ball centre at the bounce time is on the ground; near the bounce frame it is low
        f = int(b["frame"])
        if 0 <= f < len(xyz) and np.isfinite(xyz[f]).all():
            assert xyz[f, 2] < 0.35
    for s in sc.match.shots:
        for tb, _x, _y in s["flight"].bounces:
            assert abs(np.interp(tb, s["flight"].t, s["flight"].p[:, 2])) < 1e-9


def test_two_bounce_rule_and_nvz(sc):
    for s in sc.match.shots:
        if s["idx"] in (2, 3):
            assert s["is_volley"] == (s["outcome"] == "fault_two_bounce")
        if s["outcome"] == "fault_two_bounce":
            assert s["idx"] in (2, 3) and s["is_volley"]
        fd = float(dist_from_net(s["feet"][1]))
        if s["outcome"] == "fault_nvz":
            assert s["is_volley"] and fd <= NVZ_DEPTH - 0.35
        elif s["is_volley"] and s["outcome"] != "fault_two_bounce" and s["shot_type"] != "overhead":
            assert fd > NVZ_DEPTH + 0.05


def test_shot_labels_match_reference_reading(sc):
    by_rally = {}
    for s in sc.match.shots:
        by_rally.setdefault(s["rally_id"], []).append(s)
    n = 0
    for shots in by_rally.values():
        shots.sort(key=lambda s: s["idx"])
        for i, s in enumerate(shots):
            if s["outcome"] in ("error_net", "error_out"):
                continue
            lab = classify(
                s["idx"],
                s["side"],
                s["contact"],
                float(dist_from_net(s["feet"][1])),
                s["speed_out"],
                s["apex_proj"],
                s["vz0"],
                s["proj_landing"],
                s["incoming_speed"],
                [x["shot_type"] for x in shots[:i]],
            )
            assert lab == s["shot_type"], (s["uid"], lab, s["shot_type"])
            n += 1
    assert n > 0


def test_hitter_is_nearest_player_and_close_to_ball(sc):
    times = np.array([s["t"] for s in sc.match.shots])
    pos = {p: sc.match.tracks[p].eval(times)[0] for p, i in sc.match.persons.items() if i["kind"] == "player"}
    for k, s in enumerate(sc.match.shots):
        c = s["contact"][:2]
        dh = np.linalg.norm(pos[s["player_id"]][k] - c)
        assert dh <= 1.0
        for p, P in pos.items():
            if p != s["player_id"]:
                assert np.linalg.norm(P[k] - c) > dh + 0.3, (s["uid"], p)


def test_player_motion_plausible(sc):
    gp = sc.gt.players
    assert gp["speed"].max() <= 7.0
    for _pid, g in gp.groupby("player_id"):
        step = np.hypot(np.diff(g["x"]), np.diff(g["y"]))
        assert step.max() <= 7.0 / sc.fps + 1e-6


def test_at_most_two_players_per_side_during_rallies(sc):
    gp = sc.gt.players
    fps = sc.fps
    for _, r in sc.gt.rallies.iterrows():
        f0, f1 = int(round(r["t_start"] * fps)), int(round(r["t_end"] * fps))
        seg = gp[(gp["frame"] >= f0) & (gp["frame"] <= f1)]
        near = seg[seg["y"] < NET_Y].groupby("frame").size()
        far = seg[seg["y"] >= NET_Y].groupby("frame").size()
        assert near.max() <= 2 and far.max() <= 2
        # teams on their own sides during a rally
        for _team, grp in seg.groupby("team"):
            sides = np.sign(grp["y"] - NET_Y)
            assert len(np.unique(sides)) == 1


def test_bystanders_stay_off_court(sc):
    times = np.arange(0, sc.match.duration, 0.5)
    for pid, info in sc.match.persons.items():
        if info["kind"] == "player":
            continue
        P = sc.match.tracks[pid].eval(times)[0]
        for x, y in P:
            assert not in_court(x, y, margin=-0.8)
        if info["kind"] == "spectator":
            # outside the SPEC candidate area (3.5 m behind baselines, 1.8 m beyond sidelines)
            assert ((P[:, 0] < -1.8) | (P[:, 0] > COURT_W + 1.8) | (P[:, 1] < -3.5) | (P[:, 1] > COURT_L + 3.5)).all()


def test_rally_timing_and_dead_ball(sc):
    R = sc.gt.rallies
    assert (R["t_end"] > R["t_start"]).all()
    gaps = R["t_start"].to_numpy()[1:] - R["t_end"].to_numpy()[:-1]
    assert (gaps >= 2.5).all()
    # ball absent for most of each dead-ball gap
    have = set(sc.gt.ball["frame"].tolist())
    fps = sc.fps
    for a, b in zip(R["t_end"].to_numpy()[:-1] + 2.5, R["t_start"].to_numpy()[1:] - 1.0, strict=False):
        fr = range(int(a * fps), int(b * fps))
        assert sum(f in have for f in fr) == 0


def test_score_and_parity_consistent(sc):
    m = sc.match
    cfg = m.cfg
    times = np.array([r["t_start"] for r in m.rallies])
    pos = {p: m.tracks[p].eval(times)[0] for p, i in m.persons.items() if i["kind"] == "player"}
    for g in m.games:
        eng = RefScore(
            mode=cfg.mode,
            scoring=cfg.scoring,
            game_to=cfg.game_to,
            first_server_team=g["first_server_team"],
            players={"A": ["A1", "A2"], "B": ["B1", "B2"]},
            starting=g["starting"],
        )
        for rid in g["rally_ids"]:
            r = m.rallies[rid]
            k = rid
            assert r["score_before"] == eng.call()
            assert r["server_id"] == eng.server
            # actual positions at serve vs parity rule 5.B.3
            for team in ("A", "B"):
                st = g["starting"][team]
                side = "near" if team == r["near_team"] else "far"
                x = pos[st][k][0]
                right = (x > COURT_W / 2) if side == "near" else (x < COURT_W / 2)
                ok = right == (eng.expected_side(team, "starting") == "right")
                if r["parity_error_team"] == team:
                    assert not ok
                else:
                    assert ok
            assert r["parity_ok"] == (r["parity_error_team"] is None)
            eng.rally(r["winner_team"])
            assert r["score_after"] == eng.call()
        if g["complete"]:
            assert eng.game_over and eng.winner == g["winner"]
            a, b = g["final"]["A"], g["final"]["B"]
            assert max(a, b) >= cfg.game_to and abs(a - b) >= 2


def test_rally_winner_consistent_with_last_shot(sc):
    shots = sc.gt.shots
    for _, r in sc.gt.rallies.iterrows():
        last = shots[shots["rally_id"] == r["rally_id"]].sort_values("idx").iloc[-1]
        assert last["outcome"] != "in_play"
        if last["outcome"] == "winner":
            assert r["winner_team"] == last["team"]
        else:
            assert r["winner_team"] != last["team"]
        assert r["n_shots"] == len(shots[shots["rally_id"] == r["rally_id"]])


def test_gt_tables_have_spec_columns(sc):
    from qc.sim.gt import BALL_COLS, EVENTS_COLS, PLAYERS_COLS, RALLIES_COLS, SHOTS_COLS

    for df, cols in (
        (sc.gt.players, PLAYERS_COLS),
        (sc.gt.ball, BALL_COLS),
        (sc.gt.events, EVENTS_COLS),
        (sc.gt.shots, SHOTS_COLS),
        (sc.gt.rallies, RALLIES_COLS),
    ):
        assert set(cols) <= set(df.columns)
    ev = sc.gt.events
    assert set(ev["type"]) >= {"hit", "bounce", "net_cross", "serve", "rally_end"}
    json.loads(ev["attrs"].iloc[0])


def test_ball_box_bottom_center_and_person_boxes(sc):
    cam = sc.raw["camera"]
    pos = np.array([[1.0, 2.0], [5.0, 12.0], [3.0, -1.0]])
    b = person_boxes_true(cam, pos)
    foot = cam.project(np.c_[pos, np.zeros(3)])
    assert np.allclose((b[:, 0] + b[:, 2]) / 2, foot[:, 0])
    assert np.allclose(b[:, 3], foot[:, 1])
    assert (b[:, 1] < b[:, 3]).all()
    for fr in sc.raw["frames"][::97]:
        for x1, _y1, x2, _y2, _c in fr["balls"]:
            assert x2 - x1 >= 3.0 - 1e-9
        assert fr["court_kps"].shape == (14, 3)


def test_end_change_swaps_ends():
    sc = S.end_change_match()
    g1, g2 = sc.match.games[:2]
    assert g1["complete"] and g1["near_team"] == "A" and g2["near_team"] == "B"
    assert g2["first_server_team"] != g1["first_server_team"]
    assert len(sc.match.rallies) >= 30
    gp = sc.gt.players
    fps = sc.fps
    f2 = int(round(sc.match.rallies[g2["rally_ids"][0]]["t_start"] * fps))
    near_now = gp[(gp["frame"] == f2) & (gp["y"] < NET_Y)]["team"].unique().tolist()
    assert near_now == ["B"]


def test_scenario_coverage():
    sc = S.end_change_match()
    types = set(sc.gt.shots["shot_type"])
    assert {"serve", "return", "drop", "drive", "dink", "lob", "overhead", "reset"} <= types
    assert S.two_bounce_faults().gt.shots["outcome"].eq("fault_two_bounce").sum() >= 8
    assert S.nvz_faults().gt.shots["outcome"].eq("fault_nvz").sum() >= 3
    assert (~S.parity_errors().gt.rallies["parity_ok"].astype(bool)).sum() >= 3
    cr = S.crossings().match.rallies
    assert any(r["stack"] for r in cr) and any(r["split_player"] for r in cr)


def test_singles_runs():
    sc = S.singles_game()
    assert set(sc.gt.players["player_id"]) == {"A1", "B1"}
    assert len(sc.gt.rallies) == 10
