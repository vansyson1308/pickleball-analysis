"""Ground-truth tables with the SPEC §4.2 column names (plus QC-only extra columns)."""

from __future__ import annotations

import json
from dataclasses import dataclass

import numpy as np
import pandas as pd

from .court import NET_Y, landing_zone
from .detections import ball_truth, player_truth

PLAYERS_COLS = ["frame", "t", "player_id", "team", "u", "v", "x", "y", "speed", "conf", "interpolated"]
BALL_COLS = ["frame", "t", "u", "v", "conf", "source", "x", "y", "z", "segment_id"]
EVENTS_COLS = ["event_id", "type", "frame", "t", "player_id", "x", "y", "z", "conf", "attrs"]
SHOTS_COLS = [
    "shot_id",
    "rally_id",
    "idx",
    "player_id",
    "team",
    "frame",
    "t",
    "contact_x",
    "contact_y",
    "contact_z",
    "is_volley",
    "shot_type",
    "landing_x",
    "landing_y",
    "landing_zone",
    "speed_out",
    "apex_z",
    "net_clearance",
    "outcome",
    "confidence",
]
RALLIES_COLS = [
    "rally_id",
    "t_start",
    "t_end",
    "server_id",
    "receiver_id",
    "n_shots",
    "winner_team",
    "end_reason",
    "score_before",
    "score_after",
    "parity_ok",
]
POSE_COLS = ["frame", "player_id", "kp", "source"]
TECHNIQUE_COLS = ["shot_id", "player_id", "check", "value", "unit", "verdict", "keyframe_path"]


@dataclass
class GroundTruth:
    players: pd.DataFrame
    ball: pd.DataFrame
    events: pd.DataFrame
    shots: pd.DataFrame
    rallies: pd.DataFrame
    camera: object
    games: list
    technique: pd.DataFrame | None = None
    fps: float = 30.0

    @property
    def hits(self) -> pd.DataFrame:
        return self.events[self.events["type"] == "hit"].reset_index(drop=True)

    @property
    def bounces(self) -> pd.DataFrame:
        return self.events[self.events["type"] == "bounce"].reset_index(drop=True)


def build(match, raw) -> GroundTruth:
    cam = raw["camera"]
    fps = match.fps
    n = match.n_frames
    times = np.arange(n) / fps
    # players
    rows = []
    pt = player_truth(match, [p for p, i in match.persons.items() if i["kind"] == "player"])
    for pid, (pos, vel) in pt.items():
        uv = cam.project(np.c_[pos, np.zeros(n)])
        rows.append(
            pd.DataFrame(
                {
                    "frame": np.arange(n),
                    "t": times,
                    "player_id": pid,
                    "team": match.persons[pid]["team"],
                    "u": uv[:, 0],
                    "v": uv[:, 1],
                    "x": pos[:, 0],
                    "y": pos[:, 1],
                    "speed": np.linalg.norm(vel, axis=1),
                    "conf": 1.0,
                    "interpolated": False,
                    "vx": vel[:, 0],
                    "vy": vel[:, 1],
                }
            )
        )
    players = pd.concat(rows, ignore_index=True)
    # events: hits / bounces / net crossings / serves / rally ends
    ev = []
    for s in match.shots:
        c = s["contact"]
        ev.append(
            dict(
                type="hit",
                frame=s["frame"],
                t=s["t"],
                player_id=s["player_id"],
                x=c[0],
                y=c[1],
                z=c[2],
                conf=1.0,
                attrs=json.dumps({"shot_uid": s["uid"], "rally_id": s["rally_id"]}),
            )
        )
        if s["idx"] == 1:
            ev.append(
                dict(
                    type="serve",
                    frame=s["frame"],
                    t=s["t"],
                    player_id=s["player_id"],
                    x=c[0],
                    y=c[1],
                    z=c[2],
                    conf=1.0,
                    attrs=json.dumps({"rally_id": s["rally_id"]}),
                )
            )
        fl = s["flight"]
        t_lim = s.get("t_next", fl.t[-1])
        m = fl.t <= t_lim
        y = fl.p[m, 1] - NET_Y
        idx = np.nonzero(np.sign(y[:-1]) * np.sign(y[1:]) < 0)[0]
        for i in idx:
            tt = fl.t[m][i]
            ev.append(
                dict(
                    type="net_cross",
                    frame=int(round(tt * fps)),
                    t=float(tt),
                    player_id=None,
                    x=float(fl.p[m][i, 0]),
                    y=NET_Y,
                    z=float(fl.p[m][i, 2]),
                    conf=1.0,
                    attrs=json.dumps({"shot_uid": s["uid"]}),
                )
            )
    for b in match.bounces:
        ev.append(
            dict(
                type="bounce",
                frame=int(round(b["t"] * fps)),
                t=b["t"],
                player_id=None,
                x=b["x"],
                y=b["y"],
                z=0.0,
                conf=1.0,
                attrs=json.dumps({"rally_id": b["rally_id"], "in": b["in"], "shot_uid": b["shot_uid"]}),
            )
        )
    for r in match.rallies:
        ev.append(
            dict(
                type="rally_end",
                frame=int(round(r["t_end"] * fps)),
                t=r["t_end"],
                player_id=None,
                x=np.nan,
                y=np.nan,
                z=np.nan,
                conf=1.0,
                attrs=json.dumps({"rally_id": r["rally_id"], "reason": r["end_reason"]}),
            )
        )
    events = pd.DataFrame(ev).sort_values(["t", "type"]).reset_index(drop=True)
    events.insert(0, "event_id", np.arange(len(events)))
    # ball
    xyz = ball_truth(match)
    have = np.isfinite(xyz).all(axis=1)
    fr = np.nonzero(have)[0]
    uv = cam.project(xyz[fr])
    seg_t = np.sort(events.loc[events["type"].isin(["hit", "bounce"]), "t"].to_numpy())
    seg = np.searchsorted(seg_t, times[fr] + 1e-9)
    ball = pd.DataFrame(
        {
            "frame": fr,
            "t": times[fr],
            "u": uv[:, 0],
            "v": uv[:, 1],
            "conf": 1.0,
            "source": "det",
            "x": xyz[fr, 0],
            "y": xyz[fr, 1],
            "z": xyz[fr, 2],
            "segment_id": seg,
        }
    )
    # shots
    srows = []
    for i, s in enumerate(match.shots):
        lx, ly = s["landing"]
        plx, ply = s["proj_landing"]
        srows.append(
            {
                "shot_id": i,
                "rally_id": s["rally_id"],
                "idx": s["idx"],
                "player_id": s["player_id"],
                "team": s["team"],
                "frame": s["frame"],
                "t": s["t"],
                "contact_x": s["contact"][0],
                "contact_y": s["contact"][1],
                "contact_z": s["contact"][2],
                "is_volley": s["is_volley"],
                "shot_type": s["shot_type"],
                "landing_x": lx,
                "landing_y": ly,
                "landing_zone": landing_zone(lx, ly, s["side"]),
                "speed_out": s["speed_out"],
                "apex_z": s["apex_z"],
                "net_clearance": s["net_clearance"],
                "outcome": s["outcome"] if s["outcome"] is not None else "in_play",
                "confidence": 1.0,
                # QC extras
                "uid": s["uid"],
                "side": s["side"],
                "feet_x": s["feet"][0],
                "feet_y": s["feet"][1],
                "proj_landing_x": plx,
                "proj_landing_y": ply,
                "incoming_speed": s["incoming_speed"],
                "t_bounce_in": s.get("t_bounce_in"),
                "vz0": s["vz0"],
            }
        )
    shots = pd.DataFrame(srows)
    rallies = pd.DataFrame(match.rallies)
    tech = None
    if match.technique_gt:
        tech = pd.DataFrame(match.technique_gt)
    return GroundTruth(
        players=players,
        ball=ball,
        events=events,
        shots=shots,
        rallies=rallies,
        camera=cam,
        games=match.games,
        technique=tech,
        fps=fps,
    )
