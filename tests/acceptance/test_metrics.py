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
    (1, 2, "B2", 11.0, (4.5, 13.6, 0.6), False, "return", (2.0, 1.5), 11.0, 2.5, 1.2, "in_play"),
    (1, 3, "A1", 12.0, (4.5, 0.0, 0.8), False, "drive", (np.nan, np.nan), 15.0, 1.2, 0.3, "in_play"),
    (1, 4, "B1", 13.0, (1.8, 8.9, 1.0), True, "drive", (np.nan, np.nan), 13.0, 1.1, 0.2, "in_play"),
    (1, 5, "A2", 14.0, (1.5, 4.5, 0.9), True, "drive", (1.0, 14.2), 14.0, 1.4, 0.4, "error_out"),
]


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
        technique=pd.DataFrame(columns=["shot_id", "player_id", "check", "value", "unit", "verdict", "keyframe_path"]),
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
