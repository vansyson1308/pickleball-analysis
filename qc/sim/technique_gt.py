"""Clear-cut technique cases (M6) for near-side players, with ground-truth verdicts.

Only cases far from any plausible threshold get a GT verdict; ambiguous situations get none.
Checks (SPEC §5.8 names): ready_position, set_at_opponent_contact, early_prep, contact_in_front,
knee_vs_waist_bend, stationary_at_contact, backpedal, serve_legality.
"""

from __future__ import annotations

import numpy as np

from .court import facing

# M6 Answer 56: the paddle criterion (7.C.2) from one camera. A point displaced a distance d away from the camera at a
# fixed height reads d * tan(depression) higher on the vertical plane through the server's foot point, so a LEGAL
# paddle (head no higher than the wrist) pointing at the net can rise up to PADDLE_LEN * tan(depression) in plane
# heights. The scene's illegal paddle (`pose.build_hand_models`: direction (0.3 forward, 0.95 up)) rises
# PADDLE_LEN * (0.95 + 0.3 tan) / |dir|. Its excess over the legal envelope decides: >= SEEN_M a FAULT the camera shows,
# <= HIDDEN_M UNCERTAIN (no camera-honest reader can call it), in between no truth row (ambiguous, not scored).
SEEN_M, HIDDEN_M = 0.20, 0.10
DEPTH_TAN_MIN = 0.4  # M6 Answers 62-64: the depression (tan) below which depth from height is unseen (SPEC v2.18)


def _paddle_up_truth(match, s):
    from .court import CENTER_X
    from .pose import PADDLE_LEN

    cam = match.cfg.camera
    c = np.array([CENTER_X + cam.get("lateral", 0.0), -cam["back"], cam["height"]])
    w = np.asarray(s["contact"], dtype=float)
    tan = (c[2] - w[2]) / max(float(np.hypot(*(w[:2] - c[:2]))), 1e-6)
    excess = PADDLE_LEN * ((0.95 + 0.3 * tan) / np.hypot(0.3, 0.95) - tan)
    if excess >= SEEN_M:
        return "FAULT"
    if excess <= HIDDEN_M:
        return "UNCERTAIN"
    return None


def assign(match, seed: int = 0):
    """Returns (technique dict for detections.render, list of GT rows)."""
    rng = np.random.default_rng(seed + 4242)
    rng_level = np.random.default_rng(seed + 5656)  # M6 Answer 56: own stream, so every other case is drawn as before
    posture = []
    prep = {}
    serve = {}
    gt = []
    near_of_game = {g["game"]: g["near_team"] for g in match.games}
    rally_game = {r["rally_id"]: r["game"] for r in match.rallies}
    windows = {}
    for c in match.contacts:
        windows.setdefault(c["player_id"], []).append((c["t"] - 0.8, c["t"] + 0.75))

    def busy(pid, t):
        return any(a <= t <= b for a, b in windows.get(pid, ()))

    def speed_vel(pid, t):
        p, v = match.tracks[pid].eval(np.array([t]))
        return float(np.linalg.norm(v[0])), v[0]

    cam = match.cfg.camera
    from .court import CENTER_X

    cam_c = np.array([CENTER_X + cam.get("lateral", 0.0), -cam["back"], cam["height"]])

    def depth_tan(pid, t, z):
        p, _ = match.tracks[pid].eval(np.array([t]))
        return (cam_c[2] - z) / max(float(np.hypot(*(np.asarray(p[0][:2]) - cam_c[:2]))), 1e-6)

    def row(check, pid, s, verdict, value=None, tan=None):
        # M6 Answers 62-64 (QC 2026-11-28, SPEC v2.18): depth read from height (a bent knee, a contact ahead of the body) is
        # seen only where the camera looks down at that point at tan >= DEPTH_TAN_MIN; below it a camera-honest reader
        # cannot call it (the knee forward and the hips back read alike), so the truth is `uncertain`. A straight leg is
        # unambiguous at any depression.
        if tan is not None and tan < DEPTH_TAN_MIN:
            verdict = "uncertain"
        gt.append(
            {
                "check": check,
                "player_id": pid,
                "frame": int(s["frame"]),
                "t": float(s["t"]),
                "shot_uid": s["uid"],
                "verdict": verdict,
                "value": value,
            }
        )

    shots = [s for s in match.shots]
    for s in shots:
        g = rally_game.get(s["rally_id"], 0)
        near = near_of_game.get(g, "A")
        pid = s["player_id"]
        t = s["t"]
        team = s["team"]
        if team == near:
            # ---- hitter checks
            if s["idx"] == 1:
                case = ["legal", "paddle_up", "lowconf"][int(rng.integers(0, 3))]
                if case == "legal" and rng_level.random() < 1.0:
                    case = "legal_level"  # legal; a camera behind and above sees its head rise like an illegal one's
                serve[s["uid"]] = "legal" if case == "lowconf" else case
                if case == "lowconf":
                    posture.append({"pid": pid, "t0": t - 0.4, "t1": t + 0.3, "conf": np.full(17, 0.15)})
                verdict = {"legal": "OK", "legal_level": "OK", "paddle_up": "FAULT", "lowconf": "UNCERTAIN"}[case]
                if case == "paddle_up":  # M6 Answer 56 (QC 2026-11-27): 7.C.2 seen from this camera, or not
                    verdict = _paddle_up_truth(match, s)
                if verdict is not None:
                    row("serve_legality", pid, s, verdict)
                continue
            sp, v = speed_vel(pid, t)
            if sp < 0.4:
                row("stationary_at_contact", pid, s, "ok", sp)
            elif sp > 1.8:
                row("stationary_at_contact", pid, s, "flag", sp)
            back = float(np.dot(v, -facing(s["side"])))
            if back > 2.0:
                row("backpedal", pid, s, "flag", back)
            elif back < 0.3:
                row("backpedal", pid, s, "ok", back)
            if s["shot_type"] != "overhead":
                d = np.asarray(s["v0"][:2], dtype=float)
                d = d / (np.linalg.norm(d) + 1e-9)
                rel = s["contact"][:2] - s["feet"]
                relu = rel / (np.linalg.norm(rel) + 1e-9)
                wrist = s["contact"][:2] - 0.22 * relu
                ahead = float(np.dot(wrist - s["feet"], d))
                tw = depth_tan(pid, t, float(s["contact"][2]))
                if ahead >= 0.25:
                    row("contact_in_front", pid, s, "ok", ahead, tan=tw)
                elif ahead <= -0.05:
                    row("contact_in_front", pid, s, "flag", ahead, tan=tw)
            if s["contact"][2] < 0.6:
                ok = rng.random() < 0.5
                posture.append(
                    {
                        "pid": pid,
                        "t0": t - 0.25,
                        "t1": t + 0.15,
                        "knee": 115.0 if ok else 172.0,
                        "lean": 15.0 if ok else 50.0,
                    }
                )
                row("knee_vs_waist_bend", pid, s, "ok" if ok else "flag", tan=depth_tan(pid, t, 0.5) if ok else None)
            tb = s.get("t_bounce_in")
            if tb is not None and not s["is_volley"] and t - tb >= 0.3:
                ok = rng.random() < 0.5
                lead = 0.35 if ok else -0.15
                prep[s["uid"]] = lead
                row("early_prep", pid, s, "ok" if ok else "flag", lead * 1000.0)
        else:
            # ---- opponent contact: near players' readiness
            for q in [p for p, i in match.persons.items() if i["kind"] == "player" and i["team"] == near]:
                sp, _ = speed_vel(q, t)
                if sp < 0.25:
                    row("set_at_opponent_contact", q, s, "ok", sp)
                elif sp > 1.2:
                    row("set_at_opponent_contact", q, s, "flag", sp)
                if busy(q, t):
                    continue
                ok = rng.random() < 0.5
                posture.append({"pid": q, "t0": t - 0.3, "t1": t + 0.3, "knee": 155.0 if ok else 178.0})
                row("ready_position", q, s, "ok" if ok else "flag", tan=depth_tan(q, t, 0.5) if ok else None)
    return {"posture": posture, "prep_cases": prep, "serve_cases": serve}, gt
