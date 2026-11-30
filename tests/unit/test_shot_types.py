"""Shot types from the physics fit (SPEC 5.7, ACCEPTANCE M4 round 3 A)."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from pickleball_analysis.config import load_config
from pickleball_analysis.events import shot_types as T
from pickleball_analysis.geometry import NET_Y_M, NVZ_DEPTH_M
from pickleball_analysis.physics.flights import Arc
from pickleball_analysis.physics.integrate import trajectory

CFG = load_config()
NEAR_LINE = NET_Y_M - NVZ_DEPTH_M  # the near NVZ line
FAR_NVZ = NET_Y_M + 1.0  # a landing inside the far NVZ


def shot(idx=3, cy=NEAR_LINE + 0.3, cz=0.4, speed=5.5):
    return pd.Series(dict(idx=idx, contact_y=cy, contact_z=cz, speed_out=speed))


def fl(vz0=2.0, apex=1.1, land=(3.0, FAR_NVZ), speed_in=4.0):
    return dict(vz0=vz0, apex=apex, land=land, speed_in=speed_in)


def test_each_spec_type_from_its_flight():
    feet = NEAR_LINE + 0.2  # at the line
    assert T.classify(shot(idx=1), fl(), feet, [], CFG) == "serve"
    assert T.classify(shot(idx=2), fl(), feet, [], CFG) == "return"
    assert T.classify(shot(), fl(), feet, [], CFG) == "dink"
    assert T.classify(shot(cz=2.3, speed=15), fl(vz0=-3.0, apex=2.3), feet, [], CFG) == "overhead"
    assert T.classify(shot(cy=2.0, speed=9), fl(apex=4.2, land=(3, 12)), 2.0, [], CFG) == "lob"
    assert T.classify(shot(speed=11), fl(apex=1.4, land=(3, 11)), feet, ["dink", "dink"], CFG) == "speedup"
    assert T.classify(shot(cy=3.5, speed=5), fl(apex=1.2, speed_in=13), 3.5, [], CFG) == "reset"  # under attack
    assert T.classify(shot(cy=1.0, speed=9.5), fl(apex=2.0), 1.0, [], CFG) == "drop"
    assert T.classify(shot(cy=1.0, speed=16), fl(apex=1.5, land=(3, 12)), 1.0, [], CFG) == "drive"


def test_a_rule_the_evidence_cannot_tell_makes_the_shot_unknown():
    feet = NEAR_LINE + 0.2
    none = dict(vz0=None, apex=None, land=None, speed_in=None)
    assert T.classify(shot(speed=np.nan), none, feet, [], CFG) == "unknown"  # no fitted flight at all
    assert T.classify(shot(cz=2.3, speed=15), fl(vz0=None), feet, [], CFG) == "unknown"  # may be an overhead
    # 12 m/s after a dink and an unknown shot: a speedup cannot be told, so the drive after it cannot either
    assert T.classify(shot(cy=1.0, speed=12.5), fl(apex=1.5, land=(3, 12)), 1.0, ["dink", "unknown"], CFG) == "unknown"
    assert T.classify(shot(cy=1.0, speed=12.5), fl(apex=1.5, land=(3, 12)), 1.0, ["drop", "unknown"], CFG) == "drive"


def test_three_valued_logic_reads_numpy_booleans():
    assert T._and(np.bool_(False), True) is False and T._and(np.bool_(True), None) is None
    assert T._or(np.bool_(True), None) is True and T._or(np.bool_(False), None) is None


class _Fit:
    """A physics fit stand-in: the drag-free / dragged ballistic state from t0 (physics.integrate)."""

    def __init__(self, state, t0=10.0, drag=0.0):
        self.state, self.t0, self.drag = np.asarray(state, float), t0, drag

    def at(self, times):
        return trajectory(self.state, np.asarray(times) - self.t0, self.drag)


def test_the_outgoing_fit_is_carried_to_its_apex_and_the_floor():
    out = T.carried(_Fit([3.0, 5.0, 0.5, 0.0, 6.0, 3.0]), 10.0)
    tau = (3.0 + np.sqrt(9.0 + 2 * T.G * 0.5)) / T.G  # the drag-free floor time
    assert abs(out["vz0"] - 3.0) < 1e-9 and abs(out["apex"] - (0.5 + 9.0 / (2 * T.G))) < 0.01
    assert abs(out["land"][1] - (5.0 + 6.0 * tau)) < 0.05 and abs(out["land"][0] - 3.0) < 1e-6
    dragged = T.carried(_Fit([3.0, 5.0, 0.5, 0.0, 6.0, 3.0], drag=CFG.ball.drag_k), 10.0)
    assert dragged["land"][1] < out["land"][1]  # drag shortens the flight
    down = T.carried(_Fit([3.0, 3.0, 2.4, 0.0, 15.0, -2.0]), 10.0)  # a smash: descending from contact
    assert down["vz0"] < 0 and abs(down["apex"] - 2.4) < 1e-6 and down["land"] is not None


def test_shot_types_runs_a_rally_in_order_and_keeps_shots_outside_rallies():
    players = pd.DataFrame(dict(frame=[30, 60, 90, 120], player_id=["A1", "B1", "A2", "B2"], x=3.0,
                                y=[0.5, 13.0, NEAR_LINE + 0.2, NET_Y_M + NVZ_DEPTH_M - 0.2]))  # fmt: skip
    shots = pd.DataFrame([
        dict(rally_id=1, idx=1, t=1.0, frame=30, player_id="A1", contact_y=0.5, contact_z=1.0, speed_out=12),
        dict(rally_id=1, idx=2, t=2.0, frame=60, player_id="B1", contact_y=13.0, contact_z=0.8, speed_out=7),
        dict(rally_id=1, idx=3, t=3.0, frame=90, player_id="A2", contact_y=NEAR_LINE + 0.3, contact_z=0.4, speed_out=5),
        dict(rally_id=0, idx=0, t=4.0, frame=120, player_id="B2", contact_y=9.0, contact_z=0.4, speed_out=5,
             shot_type="kept"),
    ])  # fmt: skip
    flown = {90: fl(apex=1.1, speed_in=3.0)}
    assert T.shot_types(shots, players, flown, CFG).tolist() == ["serve", "return", "dink", "kept"]


def test_the_incoming_speed_is_capped_by_physics_and_a_bound_alone_only_rules_a_fast_ball_out():
    before = pd.Series(dict(speed_out=6.0, contact_z=0.5))
    bound = T.energy_bound(before, fl(apex=1.2))
    assert abs(bound - np.sqrt(36.0 + 2 * T.G * 1.2)) < 1e-9
    assert T.fast_in(fl(speed_in=11.0), bound, 10.0) is False  # a fit across an unseen bounce: capped
    assert T.fast_in(fl(speed_in=None), bound, 10.0) is False  # the bound rules it out
    assert T.fast_in(fl(speed_in=None), 12.0, 10.0) is None  # an upper limit above 10 proves nothing
    assert T.fast_in(dict(fl(speed_in=None), speed_in_max=7.0), 12.0, 10.0) is False  # slower at the bounce before
    assert T.fast_in(fl(speed_in=13.0), None, 10.0) is True


class Ballistic:
    """A drag-free flight from (x, y, z) at t0 with velocity v: the fit's `at` interface."""

    def __init__(self, t0, start, velocity):
        self.t0, self.p, self.v = t0, np.asarray(start, float), np.asarray(velocity, float)

    def at(self, times):
        dt = np.asarray(times, float)[:, None] - self.t0
        g = np.array([0.0, 0.0, -T.G])
        return np.hstack([self.p + self.v * dt + 0.5 * g * dt**2, self.v + g * dt])


def test_flights_reads_the_kept_arcs_of_the_hit_and_caps_after_a_decoded_bounce():
    cands = pd.DataFrame(dict(t=[0.0, 0.5, 1.5]))  # a bounce, then the hit, then the next contact
    before = Ballistic(-0.6, (3.0, 9.0, 1.8), (0.0, -6.0, 0.0))  # into the bounce at t = 0
    incoming = Ballistic(0.0, (3.0, 5.4, 0.0), (0.0, -4.0, 3.0))  # bounce -> hit
    outgoing = Ballistic(0.5, (3.0, 3.4, 0.6), (0.0, 7.0, 3.0))  # hit -> over the net
    arcs = [
        Arc(None, 0, -0.6, 0.0, before, valid=True),
        Arc(0, 1, 0.0, 0.5, incoming, valid=True),
        Arc(1, 2, 0.5, 1.5, outgoing, valid=True),
        Arc(2, None, 1.5, 2.0, None),  # no fit: not read
    ]
    events = pd.DataFrame(dict(type=["bounce", "hit"], frame=[0, 15], t=[0.0, 0.5],
                               attrs=['{"contact_id": 1}', '{"contact_id": 2}']))  # fmt: skip
    got = T.flights(events, cands, arcs)[15]
    assert got["vz0"] == pytest.approx(3.0) and got["apex"] > 0.6 and got["land"][1] > NET_Y_M
    assert got["speed_in"] == pytest.approx(np.linalg.norm(incoming.at([0.5])[0, 3:]))
    assert got["speed_in_max"] == pytest.approx(np.linalg.norm(before.at([0.0])[0, 3:]))  # the speed into the bounce
    outside = [*arcs[:2], Arc(1, 2, 0.5, 1.5, outgoing, valid=True, outside=True), arcs[3]]
    assert T.flights(events, cands, outside)[15]["vz0"] is None  # reconstruct's filter: no off-court flight


def test_a_shot_without_a_fitted_flight_is_typed_from_ground_evidence_and_flagged():
    # M5 round 3 b2: A2 at the NVZ line dinks (no fitted flight) and the ball lands in B's NVZ 1.0 s later; a 2-D flight
    # from 1 m: slow, low -> a dink (the incoming 2-D speed of B1's return is slow too: no reset). B2 at the far line
    # volleys it hard to A1 at the near line 0.37 s later: fast and low between two feet -> a drive (a slow volley's
    # landing is unknown: dink, drop and reset cannot be told).
    near = NET_Y_M - NVZ_DEPTH_M - 0.2
    players = pd.DataFrame(dict(frame=[30, 60, 90, 114, 125], player_id=["A1", "B1", "A2", "B2", "A1"], x=3.0,
                                y=[0.5, 13.0, near, NET_Y_M + NVZ_DEPTH_M + 0.2, near]))  # fmt: skip
    base = dict(rally_id=1, contact_y=np.nan, contact_z=np.nan, speed_out=np.nan, bounce_x=np.nan, bounce_y=np.nan,
                bounce_t=np.nan, shot_type=None)  # fmt: skip
    shots = pd.DataFrame([
        dict(base, idx=1, t=1.0, frame=30, player_id="A1", speed_out=12.0),
        dict(base, idx=2, t=2.0, frame=60, player_id="B1", bounce_x=3.0, bounce_y=5.5, bounce_t=2.95),
        dict(base, idx=3, t=3.0, frame=90, player_id="A2", bounce_x=3.0, bounce_y=NET_Y_M + 1.0, bounce_t=4.0),
        dict(base, idx=4, t=3.8, frame=114, player_id="B2"),
        dict(base, idx=5, t=125 / 30, frame=125, player_id="A1"),
    ])  # fmt: skip
    shots = shots.assign(team=shots.player_id.str[0])
    types, flat = T.shot_types(shots, players, {}, CFG, flags=True)
    assert types.tolist() == ["serve", "return", "dink", "drive", "unknown"]  # the last: no landing, no next hitter
    # the volley path only for the opponent's next shot in order, not known to have bounced before it
    missed = shots.assign(idx=[1, 2, 3, 4, 6])  # a contact missed between B2's shot and the next
    assert T.shot_types(missed, players, {}, CFG).tolist()[3] == "unknown"
    bounced = shots.assign(is_volley=pd.array([None, None, None, None, False], dtype="boolean"))
    assert T.shot_types(bounced, players, {}, CFG).tolist()[3] == "unknown"
    assert flat.tolist() == [False, False, True, True, False]
    fitted = shots.assign(speed_out=[12.0, 8.0, 15.0, np.nan, np.nan])  # A2's shot fitted (15 m/s, no apex)
    assert not T.shot_types(fitted, players, {}, CFG, flags=True)[1][2]  # a fitted shot keeps its own typing
    held = type(CFG)(CFG | {"shots": CFG.shots | {"withhold_fits": True}})  # test-only: ground evidence for every shot
    assert T.shot_types(fitted, players, {}, held, flags=True)[1][2]
