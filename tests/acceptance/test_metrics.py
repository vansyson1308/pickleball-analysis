"""AC-5.1 / AC-5.2 — KPI definitions (SPEC §7) on a hand-built MatchData (no simulator).

Fixture (fps = 30, 18 s, two rallies, team A near end / team B far end, A serving both rallies):
  A1 at x = 4.5 and A2 at x = 1.5 move in lock-step (identical y) -> partner distance always 3.0 m.
  y_A(t): -0.3 until 3.0 s; linear to 4.3 at 4.5 s (3.0667 m/s); hold; back to -0.3 between 6.0-8.0 s;
          hold; linear to 4.3 between 12.0-13.5 s; hold.
  B1 (x = 1.5): y = 13.9 until 2.0 s; linear to 9.1 at 3.6 s (3.0 m/s); hold.
  B2 (x = 4.5): y = 9.1 until 6.0 s; to 13.9 at 8.0 s (2.4 m/s); hold; to 9.1 between 11.0-13.0 s (2.4 m/s); hold.
  Every direction change has a >= 1 s pause, so smoothing cannot shorten the paths.
"At the line" (SPEC §3) = distance from the net in (2.1336, 2.7336] -> near side y in [3.972, 4.572),
far side y in (8.8392, 9.4392].

Rally 0 (t 1.0-5.3, winner B): 1 serve A1 @1.0 (lands 1.0 m from the far baseline), 2 return B1 @2.0,
  3 drop A2 @3.0, 4 dink B2 @4.0, 5 A1 @5.0 into the net (error_net).
Rally 1 (t 10.0-14.3, winner B): 1 serve A2 @10.0 (lands 2.0 m from the far baseline), 2 return B2 @11.0,
  3 drive A1 @12.0, 4 drive volley B1 @13.0, 5 A2 @14.0 lands out (error_out).

QC readings where SPEC is not explicit (documented in qc/README.md):
- K3 "receiving player" = the returner (hitter of shot idx 2) only; arrival = first frame at the line.
- percentages may be reported as fractions (0..1) or percent (0..100); both are accepted.
M5 round 2 fixtures (QC 2026-11-26, SPEC v2.13 §3 / §4.2 / §7): B2's return lands at y 1.2 (was 1.5, a boundary value);
the shots carry `popup`, `popup_converted`, `receivers_at_line`, `attack_height` (hand-set, see POPUP below); transition
(K6, K11) = feet more than `kitchen.at_line_max_m` behind the NVZ line and within 5.0 m of the net: near side
y in [1.7056, 3.972), far side y in (9.4392, 11.7056]. Times in transition are checked to 0.05 s (frame counting).
"""

from __future__ import annotations

import inspect
import json

import numpy as np
import pandas as pd
import pytest

from qc.acc import require

FPS = 30.0
N = 541  # frames 0..540 (18 s)
NET_Y = 6.7056


def lin(t, pts):
    """Piecewise-linear interpolation through hand waypoints [(t, y), ...]."""
    ts = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    return np.interp(t, ts, ys)


def path(pts):
    t = np.arange(N) / FPS
    y = lin(t, pts)
    sp = np.zeros(N)
    for (t0, y0), (t1, y1) in zip(pts, pts[1:], strict=False):
        m = (t > t0) & (t < t1)
        sp[m] = abs(y1 - y0) / (t1 - t0)
    return t, y, sp


A_PTS = [(0, -0.3), (3.0, -0.3), (4.5, 4.3), (6.0, 4.3), (8.0, -0.3), (12.0, -0.3), (13.5, 4.3), (18.0, 4.3)]
B1_PTS = [(0, 13.9), (2.0, 13.9), (3.6, 9.1), (18.0, 9.1)]
B2_PTS = [(0, 9.1), (6.0, 9.1), (8.0, 13.9), (11.0, 13.9), (13.0, 9.1), (18.0, 9.1)]
X = {"A1": 4.5, "A2": 1.5, "B1": 1.5, "B2": 4.5}
PTS = {"A1": A_PTS, "A2": A_PTS, "B1": B1_PTS, "B2": B2_PTS}


def _players():
    rows = []
    for pid, pts in PTS.items():
        t, y, sp = path(pts)
        rows.append(
            pd.DataFrame(
                {
                    "frame": np.arange(N),
                    "t": t,
                    "player_id": pid,
                    "team": pid[0],
                    "u": 0.0,
                    "v": 0.0,
                    "x": X[pid],
                    "y": y,
                    "speed": sp,
                    "conf": 1.0,
                    "interpolated": False,
                }
            )
        )
    return pd.concat(rows, ignore_index=True)


SHOT_ROWS = [
    # rally, idx, player, t, contact (x, y, z), volley, type, landing (x, y), speed, apex, clearance, outcome
    (0, 1, "A1", 1.0, (4.9, -0.1, 0.7), False, "serve", (1.5, 12.4112), 13.0, 1.6, 0.6, "in_play"),
    (0, 2, "B1", 2.0, (1.5, 13.6, 0.6), False, "return", (3.0, 2.0), 11.0, 2.5, 1.2, "in_play"),
    (0, 3, "A2", 3.0, (1.5, -0.1, 0.7), False, "drop", (2.0, 8.0), 8.0, 2.0, 0.2, "in_play"),
    (0, 4, "B2", 4.0, (4.5, 8.9, 0.4), False, "dink", (4.0, 5.5), 4.0, 1.2, 0.2, "in_play"),
    (0, 5, "A1", 5.0, (4.5, 4.5, 0.4), False, "dink", (np.nan, np.nan), 4.0, 0.9, -0.1, "error_net"),
    (1, 1, "A2", 10.0, (1.1, -0.1, 0.7), False, "serve", (4.5, 11.4112), 13.0, 1.6, 0.6, "in_play"),
    (1, 2, "B2", 11.0, (4.5, 13.6, 0.6), False, "return", (2.0, 1.2), 11.0, 2.5, 1.2, "in_play"),
    (1, 3, "A1", 12.0, (4.5, 0.0, 0.8), False, "drive", (np.nan, np.nan), 15.0, 1.2, 0.3, "in_play"),
    (1, 4, "B1", 13.0, (1.8, 8.9, 1.0), True, "drive", (np.nan, np.nan), 13.0, 1.1, 0.2, "in_play"),
    (1, 5, "A2", 14.0, (1.5, 4.5, 0.9), True, "drive", (1.0, 14.2), 14.0, 1.4, 0.4, "error_out"),
]


# SPEC v2.13 shot columns (M5 round 2): set by hand here; K10 / K5 read them, they do not recompute them.
POPUP = {(0, 3): True, (0, 4): False, (0, 5): False}  # soft shots (speed_out < 10) only; A2's drop sits up (apex 2.0 m)
POPUP_CONVERTED = {(0, 3): False}  # B2 answers it with a dink
RECEIVERS_AT_LINE = {(0, 3): False, (1, 3): False}  # B1 at y 10.9 (3.0 s), B2 at y 11.5 (12.0 s): not both at the line


def _shots():
    rows = []
    for i, (r, idx, p, t, c, vol, ty, land, sp, apex, clr, oc) in enumerate(SHOT_ROWS):
        lz = "none" if not np.isfinite(land[0]) else ("out" if land[1] > 13.4112 else "in")
        rows.append(
            {
                "shot_id": i,
                "rally_id": r,
                "idx": idx,
                "player_id": p,
                "team": p[0],
                "frame": int(round(t * FPS)),
                "t": t,
                "contact_x": c[0],
                "contact_y": c[1],
                "contact_z": c[2],
                "is_volley": vol,
                "shot_type": ty,
                "landing_x": land[0],
                "landing_y": land[1],
                "landing_zone": lz,
                "speed_out": sp,
                "apex_z": apex,
                "net_clearance": clr,
                "outcome": oc,
                "confidence": 1.0,
                "attack_height": None,
                "popup": POPUP.get((r, idx)),
                "popup_converted": POPUP_CONVERTED.get((r, idx)),
                "receivers_at_line": RECEIVERS_AT_LINE.get((r, idx)),
            }
        )
    return pd.DataFrame(rows)


def _events(shots):
    ev = []
    for _, s in shots.iterrows():
        ev.append(
            dict(
                type="hit",
                frame=int(s["frame"]),
                t=s["t"],
                player_id=s["player_id"],
                x=s["contact_x"],
                y=s["contact_y"],
                z=s["contact_z"],
                conf=1.0,
                attrs=json.dumps({}),
            )
        )
        if s["idx"] == 1:
            ev.append(
                dict(
                    type="serve",
                    frame=int(s["frame"]),
                    t=s["t"],
                    player_id=s["player_id"],
                    x=s["contact_x"],
                    y=s["contact_y"],
                    z=s["contact_z"],
                    conf=1.0,
                    attrs=json.dumps({}),
                )
            )
        if np.isfinite(s["landing_x"]) and not s["is_volley"]:
            tb = s["t"] + 0.6
            ev.append(
                dict(
                    type="bounce",
                    frame=int(round(tb * FPS)),
                    t=tb,
                    player_id=None,
                    x=s["landing_x"],
                    y=s["landing_y"],
                    z=0.0,
                    conf=1.0,
                    attrs=json.dumps({}),
                )
            )
    for t in (5.3, 14.3):
        ev.append(
            dict(
                type="rally_end",
                frame=int(round(t * FPS)),
                t=t,
                player_id=None,
                x=np.nan,
                y=np.nan,
                z=np.nan,
                conf=1.0,
                attrs=json.dumps({}),
            )
        )
    df = pd.DataFrame(ev).sort_values("t").reset_index(drop=True)
    df.insert(0, "event_id", np.arange(len(df)))
    return df


def _rallies():
    return pd.DataFrame(
        [
            {
                "rally_id": 0,
                "t_start": 1.0,
                "t_end": 5.3,
                "server_id": "A1",
                "receiver_id": "B1",
                "n_shots": 5,
                "winner_team": "B",
                "end_reason": "net",
                "score_before": "3-5-1",
                "score_after": "3-5-2",
                "parity_ok": None,
            },
            {
                "rally_id": 1,
                "t_start": 10.0,
                "t_end": 14.3,
                "server_id": "A2",
                "receiver_id": "B2",
                "n_shots": 5,
                "winner_team": "B",
                "end_reason": "out",
                "score_before": "3-5-2",
                "score_after": "5-3-1",
                "parity_ok": None,
            },
        ]
    )


def _technique():
    """M6 (QC 2026-11-27, SPEC 5.8 / §7 K22, K23): technique rows on the fixture's shots; only K22 / K23 read them."""
    rows = [
        (0, "A1", "serve_legality", None, None, "ok"),
        (4, "A1", "ready_position", None, None, "ok"),
        (4, "A1", "knee_vs_waist_bend", None, None, "flag"),
        (7, "A1", "ready_position", None, None, "flag"),
        (7, "A1", "early_prep", 420.0, "ms", "ok"),
        (7, "A1", "contact_in_front", None, None, "uncertain"),
        (2, "A2", "ready_position", None, None, "ok"),
        (9, "A2", "ready_position", None, None, "uncertain"),
        (9, "A2", "early_prep", 180.0, "ms", "flag"),
    ]
    cols = ["shot_id", "player_id", "check", "value", "unit", "verdict"]
    t = pd.DataFrame(rows, columns=cols)
    t["keyframe_path"] = None
    return t


def make_matchdata():
    types = require("pickleball_analysis.types", "MatchData", "MatchMeta")
    shots = _shots()
    tables = dict(
        players=_players(),
        ball=pd.DataFrame(columns=["frame", "t", "u", "v", "conf", "source", "x", "y", "z", "segment_id"]),
        events=_events(shots),
        shots=shots,
        rallies=_rallies(),
        pose=pd.DataFrame(columns=["frame", "player_id", "kp", "source"]),
        technique=_technique(),
        camera=None,
        metrics={},
        meta=types.MatchMeta(mode="doubles", first_server_team="A", scoring="sideout", game_to=11),
    )
    sig = inspect.signature(types.MatchData)
    kw = {k: v for k, v in tables.items() if k in sig.parameters}
    md = types.MatchData(**kw)
    for k, v in tables.items():
        if k not in kw:
            setattr(md, k, v)
    return md


@pytest.fixture(scope="module")
def M():
    mod = require("pickleball_analysis.metrics", "compute_metrics")
    return mod.compute_metrics(make_matchdata(), None)


# ---------- helpers ------------------------------------------------------------------------------
def close(a, b, rel=0.01, abs_=1e-6):
    return a is not None and abs(float(a) - float(b)) <= max(abs_, rel * abs(float(b)))


def pct_ok(v, frac):
    """Accept a fraction 0..1 or a percentage 0..100."""
    return v is not None and (close(v, frac, abs_=1e-3) or close(v, 100.0 * frac, abs_=0.1))


def scalar(v):
    if isinstance(v, dict):
        for k in ("value", "total", "sum", "mean", "count"):
            if k in v:
                return v[k]
        raise AssertionError(f"no scalar in {v}")
    return v


def find_num(obj, token):
    """Number stored under a key containing `token` (case-insensitive) anywhere in a nested dict."""
    token = token.lower()
    if isinstance(obj, dict):
        for k, v in obj.items():
            if token in str(k).lower():
                if isinstance(v, (int, float)) and not isinstance(v, bool):
                    return v
                if isinstance(v, dict):
                    for kk in ("count", "value", "n"):
                        if kk in v and isinstance(v[kk], (int, float)):
                            return v[kk]
        for v in obj.values():
            r = find_num(v, token)
            if r is not None:
                return r
    return None


def extra_pct(d):
    ks = [k for k in d if "pct" in k.lower() or "%" in k or "frac" in k.lower()]
    assert ks, f"no percentage key in {d}"
    return d[ks[0]]


def walk(obj, path=""):
    if isinstance(obj, dict):
        yield path, obj
        for k, v in obj.items():
            yield from walk(v, f"{path}/{k}")
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            yield from walk(v, f"{path}[{i}]")


# ---------- layout & key presence (AC-5.1 / 5.2) --------------------------------------------------
PLAYER_KEYS = [
    "K1_serve_depth_m",
    "K2_return_depth_m",
    "K3_kitchen_arrival_s",
    "K6_transition_dwell_s",
    "K9_reset_success_rate",
    "K10_popup_rate",
    "K12_unforced_error_rate",
    "K14_net_clearance_m",
    "K15_distance_m",
    "K16_max_speed_mps",
    "K17_avg_speed_in_rally_mps",
    "K20_set_at_contact_rate",
    "K21_center_recovery_m",
    "K23_prep_lead_ms",
]
PLAYER_PREFIXES = ["K8_", "K11_", "K13_", "K22_"]
TEAM_KEYS = [
    "K4_line_first_rate",
    "K5_third_shot_mix",
    "K7_dinks_per_rally",
    "K18_partner_distance_m",
    "K19_split_rate",
]
TEAM_PREFIXES = ["K24_"]


def test_top_level_layout(M):
    for k in ("schema_version", "meta", "calibration", "match", "teams", "players", "score"):
        assert k in M, k
    assert set(M["teams"]) >= {"A", "B"}
    assert set(M["players"]) >= {"A1", "A2", "B1", "B2"}
    assert "K7_dinks_per_rally" in M["match"]
    for k in ("final", "games", "progression"):
        assert k in M["score"]


@pytest.mark.parametrize("pid", ["A1", "A2", "B1", "B2"])
def test_player_keys_present(M, pid):
    P = M["players"][pid]
    for k in PLAYER_KEYS:
        assert k in P, (pid, k)
    for pre in PLAYER_PREFIXES:
        assert any(k.startswith(pre) for k in P), (pid, pre)


@pytest.mark.parametrize("team", ["A", "B"])
def test_team_keys_present(M, team):
    T = M["teams"][team]
    for k in TEAM_KEYS:
        assert k in T, (team, k)
    for pre in TEAM_PREFIXES:
        assert any(k.startswith(pre) for k in T), (team, pre)


def test_every_K_key_is_well_formed(M):
    names = set()
    for _p, d in walk(M):
        for k in d:
            if isinstance(k, str) and k.startswith("K") and "_" in k and k[1 : k.index("_")].isdigit():
                names.add(int(k[1 : k.index("_")]))
    assert set(range(1, 25)) <= names, sorted(set(range(1, 25)) - names)


def test_rates_have_num_den_and_null_when_den_zero(M):
    n_rates = 0
    for p, d in walk(M):
        if "value" in d and ("den" in d or "num" in d):
            n_rates += 1
            assert "num" in d and "den" in d, p
            if d["den"] in (0, None):
                assert d["value"] is None, p
            else:
                assert close(d["value"], d["num"] / d["den"], abs_=1e-6) or close(
                    d["value"], 100 * d["num"] / d["den"], abs_=1e-4
                ), p
    assert n_rates >= 6
    for p in ("A1", "A2", "B1", "B2"):
        K9 = M["players"][p]["K9_reset_success_rate"]
        assert K9["den"] == 0 and K9["value"] is None  # no resets in the fixture
    for t in ("A", "B"):
        for k in ("K4_line_first_rate", "K19_split_rate"):
            assert {"value", "num", "den"} <= set(M["teams"][t][k]), (t, k)
    for p in ("A1", "B1"):
        assert {"value", "num", "den"} <= set(M["players"][p]["K20_set_at_contact_rate"])


# ---------- numeric KPIs (tolerance 1 %, AC-5.1) -------------------------------------------------
def test_K1_serve_depth(M):
    # A1: one serve landing at y = 12.4112 -> 13.4112 - 12.4112 = 1.0 m (within 1.5 m -> 100 %)
    # A2: one serve landing at y = 11.4112 -> 2.0 m (0 % within 1.5 m)
    a1 = M["players"]["A1"]["K1_serve_depth_m"]
    a2 = M["players"]["A2"]["K1_serve_depth_m"]
    assert close(a1["mean"], 1.0) and close(a1["median"], 1.0) and a1["n"] == 1
    assert close(a2["mean"], 2.0) and close(a2["median"], 2.0) and a2["n"] == 1
    assert pct_ok(extra_pct({k: v for k, v in a1.items() if k not in ("mean", "median", "n")}), 1.0)
    assert pct_ok(extra_pct({k: v for k, v in a2.items() if k not in ("mean", "median", "n")}), 0.0)
    assert M["players"]["B1"]["K1_serve_depth_m"]["n"] == 0  # B never served


def test_K3_kitchen_arrival(M):
    # A (serving): third-shot contacts at 3.0 s and 12.0 s; y_A >= 3.972 first at frame 132 (t 4.4 s, y 3.9933;
    #   frame 131: y 3.8911 still outside) and frame 402 (t 13.4) -> 1.4 s and 1.4 s for A1 and A2.
    # B1 (returner, rally 0): return 2.0 s; y <= 9.4392 first at frame 105 (t 3.5, y 9.40) -> 1.5 s.
    # B2 (returner, rally 1): return 11.0 s; first at frame 386 (t 12.8667, y 9.42) -> 1.8667 s.
    for p in ("A1", "A2"):
        k = M["players"][p]["K3_kitchen_arrival_s"]
        assert close(k["mean"], 1.4) and close(k["median"], 1.4) and k["n"] == 2, (p, k)
    k = M["players"]["B1"]["K3_kitchen_arrival_s"]
    assert close(k["mean"], 1.5) and k["n"] == 1, k
    k = M["players"]["B2"]["K3_kitchen_arrival_s"]
    assert close(k["mean"], 1.8667) and close(k["median"], 1.8667) and k["n"] == 1, k


def test_K4_line_first_rate(M):
    # Rally 0: B both at the line at 3.5 s (B2 there from the start), A at 4.4 s -> B first.
    # Rally 1: B both at 12.8667 s, A at 13.4 s -> B first.   A: 0/2, B: 2/2.
    a, b = M["teams"]["A"]["K4_line_first_rate"], M["teams"]["B"]["K4_line_first_rate"]
    assert a["num"] == 0 and a["den"] == 2 and pct_ok(a["value"], 0.0)
    assert b["num"] == 2 and b["den"] == 2 and pct_ok(b["value"], 1.0)


def test_K5_third_shot_mix(M):
    # Team A third shots: drop (rally 0), drive (rally 1); A lost both rallies.
    k = M["teams"]["A"]["K5_third_shot_mix"]
    c = k["counts"]
    assert c.get("drop", 0) == 1 and c.get("drive", 0) == 1 and c.get("lob", 0) == 0
    assert pct_ok(k["pct"]["drop"], 0.5) and pct_ok(k["pct"]["drive"], 0.5)
    wr_key = [x for x in k if "win" in x.lower()]
    assert wr_key, k
    wr = k[wr_key[0]]
    for ty in ("drop", "drive"):
        w = wr[ty]
        if isinstance(w, dict):
            assert w["num"] == 0 and w["den"] == 1 and pct_ok(w["value"], 0.0)
        else:
            assert pct_ok(w, 0.0)
    assert sum(M["teams"]["B"]["K5_third_shot_mix"]["counts"].values()) == 0


def test_K11_error_counts(M):
    # A1: one net error (rally 0); A2: one out error (rally 1); B: none.
    k = {p: {kk: vv for kk, vv in M["players"][p].items() if kk.startswith("K11_")} for p in ("A1", "A2", "B1")}
    assert find_num(k["A1"], "net") == 1 and (find_num(k["A1"], "out") or 0) == 0
    assert find_num(k["A2"], "out") == 1 and (find_num(k["A2"], "net") or 0) == 0
    for tok in ("net", "out", "two", "nvz"):
        assert (find_num(k["B1"], tok) or 0) == 0
        assert find_num(k["A1"], tok) is not None, f"K11 has no '{tok}' count"


def test_K15_distance(M):
    # A1/A2: 4.6 (advance) + 4.6 (walk back) + 4.6 (advance) = 13.8 m; B1: 4.8 m; B2: 4.8 + 4.8 = 9.6 m.
    for p, d in (("A1", 13.8), ("A2", 13.8), ("B1", 4.8), ("B2", 9.6)):
        assert close(scalar(M["players"][p]["K15_distance_m"]), d), (p, M["players"][p]["K15_distance_m"])


def test_K18_partner_distance(M):
    # A1 and A2 always 3.0 m apart (same y, x 4.5 vs 1.5) -> mean 3.0, 100 % of time within 2-4 m.
    k = M["teams"]["A"]["K18_partner_distance_m"]
    assert close(k["mean"], 3.0)
    assert pct_ok(extra_pct({kk: v for kk, v in k.items() if kk not in ("mean", "median", "n")}), 1.0)


def test_K19_split_rate(M):
    # Team A at B contacts (2.0, 4.0, 11.0, 13.0 s): |dY| = 0 -> 0/4.
    # Team B at A contacts: 1.0 (|dY| 4.8 split), 3.0 (B1 at 10.9 -> 1.8), 5.0 (0), 10.0 (4.8 split),
    #   12.0 (B2 at 11.5 -> 2.4), 14.0 (0) -> 2/6.
    a, b = M["teams"]["A"]["K19_split_rate"], M["teams"]["B"]["K19_split_rate"]
    assert a["num"] == 0 and a["den"] == 4
    assert b["num"] == 2 and b["den"] == 6 and pct_ok(b["value"], 2 / 6)


def test_K20_set_at_contact(M):
    # A1/A2 at B contacts: 2.0 still, 4.0 moving 3.07 m/s, 11.0 still, 13.0 moving -> 2/4.
    # B1 at A contacts: 1.0 still, 3.0 moving 3.0, 5.0/10.0/12.0/14.0 still -> 5/6.
    # B2 at A contacts: 1.0/3.0/5.0/10.0 still, 12.0 moving 2.4, 14.0 still -> 5/6.
    for p, (n, d) in (("A1", (2, 4)), ("A2", (2, 4)), ("B1", (5, 6)), ("B2", (5, 6))):
        k = M["players"][p]["K20_set_at_contact_rate"]
        assert k["num"] == n and k["den"] == d and pct_ok(k["value"], n / d), (p, k)


# ---------- M5 round 2 (QC 2026-11-26): the rest of the MVP eight, SPEC v2.13 §7 ----------------------
def rate_is(k, num, den):
    assert k["num"] == num and k["den"] == den, k
    if den:
        assert pct_ok(k["value"], num / den), k
    else:
        assert k["value"] is None, k


def test_K2_return_depth(M):
    # Returns land on A's half: B1 at y 2.0 -> 2.0 m from A's baseline (y 0); B2 at y 1.2 -> 1.2 m (within 1.5 m).
    b1, b2 = M["players"]["B1"]["K2_return_depth_m"], M["players"]["B2"]["K2_return_depth_m"]
    assert (
        close(b1["mean"], 2.0) and b1["n"] == 1 and close(b2["mean"], 1.2) and close(b2["median"], 1.2) and b2["n"] == 1
    )
    assert pct_ok(extra_pct({k: v for k, v in b1.items() if k not in ("mean", "median", "n")}), 0.0)
    assert pct_ok(extra_pct({k: v for k, v in b2.items() if k not in ("mean", "median", "n")}), 1.0)
    assert M["players"]["A1"]["K2_return_depth_m"]["n"] == 0


def test_serve_in_rate_and_server_back_at_return(M):
    # K1_serve_in_rate: serves whose outcome is in play / serves (A1 1/1, A2 1/1; B never served -> null).
    # K1_server_back_at_return_rate: the server's feet behind his baseline at the return contact (y_A = -0.3 at 2.0 s
    # and 11.0 s) -> A1 1/1, A2 1/1.
    for p in ("A1", "A2"):
        rate_is(M["players"][p]["K1_serve_in_rate"], 1, 1)
        rate_is(M["players"][p]["K1_server_back_at_return_rate"], 1, 1)
    for p in ("B1", "B2"):
        rate_is(M["players"][p]["K1_serve_in_rate"], 0, 0)
        rate_is(M["players"][p]["K1_server_back_at_return_rate"], 0, 0)


def test_K6_transition(M):
    # SPEC v2.21 (Answer 77, QC updated 2026-11-29 per Answer 78 (a)): transition = 3.23-4.50 m from the net (the 0.5 m
    # margin on both edges), for the dwell and the share at opponent contacts alike. Dwell per rally (zeros included):
    #   A1 / A2 (y 2.206 -> 3.476, 3.067 m/s): 3.817 -> 4.231 s and 12.817 -> 13.231 s = 0.414 s each rally -> mean 0.414;
    #   B1 (y 11.206 -> 9.936, 3.0 m/s): 2.898 -> 3.321 s in rally 0 (0.423 s), 0 in rally 1 -> mean 0.212;
    #   B2 (2.4 m/s): 0 in rally 0, 12.123 -> 12.652 s in rally 1 (0.529 s) -> mean 0.265.
    # At opponent contacts: A at B's 4.0 (y 2.767) and 13.0 in transition -> 2/4; B1 at A's 3.0 (y 10.9) -> 1/6;
    #   B2 at 12.0 stands at y 11.5, 4.79 m from the net: inside the 5.0 m edge's margin, not transition -> 0/6.
    for p, mean, n_at, d_at in (("A1", 0.414, 2, 4), ("A2", 0.414, 2, 4), ("B1", 0.212, 1, 6), ("B2", 0.265, 0, 6)):
        k = M["players"][p]["K6_transition_dwell_s"]
        assert k["n"] == 2 and abs(k["mean"] - mean) <= 0.05, (p, k)
        assert pct_ok(k["pct_at_opp_contact"], n_at / d_at), (p, k)


def test_K8_speedups_none(M):
    # No shot follows two dinks with speed_out >= 10 m/s, so no shot is typed speedup: counts 0, win rate null.
    for p in ("A1", "A2", "B1", "B2"):
        assert M["players"][p]["K8_speedup_count"]["count"] == 0
        rate_is(M["players"][p]["K8_speedup_win_rate"], 0, 0)
        by = M["players"][p]["K8_speedup_by_height"]["counts"]
        assert by.get("above", 0) == 0 and by.get("below", 0) == 0


def test_K10_popups(M):
    # Soft shots (speed_out < 10): A2's drop (pop-up), B2's dink, A1's dink -> A2 1/1, A1 0/1, B2 0/1, B1 0/0.
    # Converted: B2 answers A2's pop-up with a dink -> A2 0/1.
    for p, num, den in (("A1", 0, 1), ("A2", 1, 1), ("B1", 0, 0), ("B2", 0, 1)):
        rate_is(M["players"][p]["K10_popup_rate"], num, den)
    rate_is(M["players"]["A2"]["K10_popup_converted_rate"], 0, 1)
    rate_is(M["players"]["A1"]["K10_popup_converted_rate"], 0, 0)


def test_K11_by_zone_and_shot_type(M):
    # A1's net error: a dink hit from y 4.5 (2.21 m from the net: line zone); A2's out error: a drive from y 4.5 (line).
    z1 = M["players"]["A1"]["K11_error_by_zone"]["counts"]
    z2 = M["players"]["A2"]["K11_error_by_zone"]["counts"]
    assert z1.get("line", 0) == 1 and z1.get("transition", 0) == 0 and z1.get("baseline", 0) == 0, z1
    assert z2.get("line", 0) == 1 and z2.get("transition", 0) == 0 and z2.get("baseline", 0) == 0, z2
    t1 = M["players"]["A1"]["K11_error_by_shot_type"]["counts"]
    t2 = M["players"]["A2"]["K11_error_by_shot_type"]["counts"]
    assert t1.get("dink", 0) == 1 and sum(t1.values()) == 1, t1
    assert t2.get("drive", 0) == 1 and sum(t2.values()) == 1, t2
    assert sum(M["players"]["B1"]["K11_error_by_zone"]["counts"].values()) == 0


def test_K12_unforced(M):
    # Unforced = an error on a ball whose incoming shot was a dink, a drop or a return (not a drive / speedup / overhead /
    # lob); rate over the player's shots after the serve (idx >= 2).
    # A1: dink into the net after B2's dink -> 1 of his 2 shots (rally 0 shot 5, rally 1 shot 3);
    # A2: out after B1's drive volley -> forced, 0/2; B1, B2: no error, 0/2.
    for p, num, den in (("A1", 1, 2), ("A2", 0, 2), ("B1", 0, 2), ("B2", 0, 2)):
        rate_is(M["players"][p]["K12_unforced_error_rate"], num, den)


def test_K5_by_receivers_at_line(M):
    # Both of A's third shots (drop, drive) were hit with the receivers not both at the line.
    k = M["teams"]["A"]["K5_third_shot_mix"]["by_receivers_at_line"]
    off = k["false"]["counts"]
    assert off.get("drop", 0) == 1 and off.get("drive", 0) == 1, k
    assert sum(k["true"]["counts"].values()) == 0, k


# ---------- M5 round 3 (QC 2026-11-26): the non-technique KPIs left, SPEC v2.14 §7 ------------------
# K22 / K23 (technique, pose) belong to M6: their fixtures are at the end of this file.
def test_K7_dinks_per_rally(M):
    # Dinks: rally 0 B2 (idx 4) and A1 (idx 5) -> 2; rally 1 none -> match mean 1.0 over 2 rallies; each team 0.5.
    m = M["match"]["K7_dinks_per_rally"]
    assert close(m["mean"], 1.0) and m["n"] == 2, m
    for tm in ("A", "B"):
        k = M["teams"][tm]["K7_dinks_per_rally"]
        assert close(k["mean"], 0.5) and k["n"] == 2, (tm, k)


def test_K9_K13_none(M):
    # No shot is typed reset and no shot is a winner (both rallies end in an error): rates 0/0 -> null, counts 0.
    for p in ("A1", "A2", "B1", "B2"):
        rate_is(M["players"][p]["K9_reset_success_rate"], 0, 0)
        assert M["players"][p]["K13_winners"]["count"] == 0, (p, M["players"][p]["K13_winners"])


def test_K14_net_clearance(M):
    # Soft = speed_out < 10 m/s from the third shot on; drive = shot type drive / speedup; net errors included (the
    # "too low" ones). A1: soft -0.1 (dink into the net), drive 0.3; A2: soft 0.2 (drop), drive 0.4; B1: drive 0.2;
    # B2: soft 0.2 (dink). The serve and the return are neither.
    want = {"A1": (-0.1, 0.3), "A2": (0.2, 0.4), "B1": (None, 0.2), "B2": (0.2, None)}
    for p, (soft, drive) in want.items():
        k = M["players"][p]["K14_net_clearance_m"]
        for band, v in (("soft", soft), ("drive", drive)):
            if v is None:
                assert k[band]["n"] == 0, (p, band, k)
            else:
                assert k[band]["n"] == 1 and close(k[band]["mean"], v), (p, band, k)


def test_K16_K17_speeds(M):
    # Max speed = the fixture's segment speeds; mean speed over in-rally frames (t_start <= t <= t_end, 260 frames):
    # A: 88 moving frames at 3.0667 -> 1.0379; B1: 47 at 3.0 -> 0.5423; B2: 59 at 2.4 -> 0.5446.
    for p, mx, avg in (("A1", 3.0667, 1.0379), ("A2", 3.0667, 1.0379), ("B1", 3.0, 0.5423), ("B2", 2.4, 0.5446)):
        assert close(scalar(M["players"][p]["K16_max_speed_mps"]), mx), p
        assert close(scalar(M["players"][p]["K17_avg_speed_in_rally_mps"]), avg, rel=0.02), p


def test_K21_center_recovery(M):
    # SPEC v2: the pair midpoint's distance from the centre of its half (x 3.048, y 3.3528 / 10.0584) at the opponents'
    # contacts, the same for both partners, plus the pair's mean spacing. A at B's 4 contacts: mean 2.1206, spacing 3.0;
    # B at A's 6 contacts: mean 0.8543, median 0.9596, spacing 4.1102.
    for p, mean, n, sp in (
        ("A1", 2.1206, 4, 3.0),
        ("A2", 2.1206, 4, 3.0),
        ("B1", 0.8543, 6, 4.1102),
        ("B2", 0.8543, 6, 4.1102),
    ):
        k = M["players"][p]["K21_center_recovery_m"]
        assert close(k["mean"], mean) and k["n"] == n and close(k["spacing_mean"], sp), (p, k)


def test_K24_serve_and_return(M):
    # A served both rallies and lost both (side-out scoring): won on serve 0/2, on return 0/0; B won on return 2/2.
    # Side-outs: rally 0 passes A's serve to the second server, rally 1 to B -> B took the serve once.
    a, b = M["teams"]["A"], M["teams"]["B"]
    rate_is(a["K24_points_won_on_serve"], 0, 2)
    rate_is(a["K24_points_won_on_return"], 0, 0)
    rate_is(b["K24_points_won_on_serve"], 0, 0)
    rate_is(b["K24_points_won_on_return"], 2, 2)
    assert b["K24_side_outs"]["count"] == 1 and a["K24_side_outs"]["count"] == 0, (
        a["K24_side_outs"],
        b["K24_side_outs"],
    )


# ---------- M6 (QC 2026-11-27, DECISIONS D28): K22 / K23 from the technique table, SPEC 5.8 / §7 ----------------
def test_K22_technique_mix(M):
    # Per player and check: counts of ok / flag / uncertain and their shares of that check's rows (uncertain included).
    want = {
        "A1": {"ready_position": (1, 1, 0), "knee_vs_waist_bend": (0, 1, 0), "serve_legality": (1, 0, 0),
               "early_prep": (1, 0, 0), "contact_in_front": (0, 0, 1)},
        "A2": {"ready_position": (1, 0, 1), "early_prep": (0, 1, 0)},
    }  # fmt: skip
    for p in ("A1", "A2", "B1", "B2"):
        k = M["players"][p]["K22_technique"]
        for check, (ok, flag, unc) in want.get(p, {}).items():
            c, n = k[check]["counts"], ok + flag + unc
            assert (c["ok"], c["flag"], c["uncertain"]) == (ok, flag, unc), (p, check, k[check])
            for v, x in (("ok", ok), ("flag", flag), ("uncertain", unc)):
                assert pct_ok(k[check]["pct"][v], x / n), (p, check, v, k[check])
        for check, mix in k.items():  # every other check of the player has no row: counts 0, shares null
            if check not in want.get(p, {}):
                assert all(not x for x in mix["counts"].values()), (p, check, mix)
                assert all(x is None for x in mix["pct"].values()), (p, check, mix)


def test_K23_prep_lead(M):
    # early_prep's value (ms) whatever its verdict: A1 420 (ok), A2 180 (flag); B has none.
    for p, v in (("A1", 420.0), ("A2", 180.0)):
        k = M["players"][p]["K23_prep_lead_ms"]
        assert k["n"] == 1 and close(k["median"], v) and close(k["mean"], v), (p, k)
    for p in ("B1", "B2"):
        assert M["players"][p]["K23_prep_lead_ms"]["n"] == 0, (p, M["players"][p]["K23_prep_lead_ms"])
