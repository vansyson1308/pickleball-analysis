"""Named deterministic scenarios used by the acceptance tests.

Each scenario = SimConfig (match) + DetConfig (detector noise) -> Scenario with the raw detection
stream, ground truth tables and the MatchMeta arguments. Results are cached per process.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from functools import cache

from . import technique_gt
from .camera import random_cameras
from .detections import DetConfig, render, to_stream
from .gt import GroundTruth, build
from .rally import MatchSim, SimConfig, generate


@dataclass
class Scenario:
    name: str
    sim: SimConfig
    det: DetConfig
    match: MatchSim
    raw: dict
    gt: GroundTruth

    @property
    def fps(self) -> float:
        return self.sim.fps

    @property
    def image_size(self) -> tuple:
        return tuple(self.raw["image_size"])

    @property
    def meta_kwargs(self) -> dict:
        return {
            "mode": self.sim.mode,
            "first_server_team": self.sim.first_server_team,
            "scoring": self.sim.scoring,
            "game_to": self.sim.game_to,
        }

    def stream(self):
        return to_stream(self.raw)

    def player_ids(self) -> list[str]:
        """GT player ids (A1, A2, B1, B2 / A1, B1), from the simulated persons of kind "player"."""
        return sorted(p for p, i in self.match.persons.items() if i["kind"] == "player")

    def roster(self):
        """The owner's workflow (DECISIONS.md D2): each player is tagged once, on a frame where his detection box is
        visible, with the id the coach chose. Here: the first frame in which the player's (noisy) box exists.
        Returns `pickleball_analysis.types.Roster` (API_CONTRACT); skips are the caller's business."""
        from pickleball_analysis.types import Box, Roster, RosterEntry

        ids = self.player_ids()
        seen: dict = {}
        for fr in self.raw["frames"]:
            for b, pid in zip(fr["persons"], fr["person_ids"], strict=True):
                if pid in ids and pid not in seen:
                    seen[pid] = RosterEntry(player_id=pid, frame=int(fr["frame"]), box=Box(*b))
            if len(seen) == len(ids):
                break
        return Roster(entries=[seen[p] for p in ids if p in seen])

    def match_meta(self, roster: bool = False):
        """MatchMeta for analyze_detections. roster=True adds the tagged roster (semi-automatic mode, DECISIONS D2);
        roster=False is the fully automatic mode (the product proposes the roster itself)."""
        from pickleball_analysis.types import MatchMeta

        kw = dict(self.meta_kwargs)
        if roster:
            kw["roster"] = self.roster()
        return MatchMeta(**kw)


def make(name: str, sim: SimConfig, det: DetConfig | None = None) -> Scenario:
    det = det or DetConfig(seed=sim.seed)
    m = generate(sim)
    tech = None
    if sim.technique:
        tech, rows = technique_gt.assign(m, seed=sim.seed)
        m.technique_gt = rows
        m.posture_events = tech["posture"]
    raw = render(m, det, technique=tech)
    gt = build(m, raw)
    return Scenario(name=name, sim=sim, det=det, match=m, raw=raw, gt=gt)


# ----------------------------------------------------------------------------------------------
@cache
def basic_game(seed: int = 1, n_rallies: int = 12, fps: float = 30.0) -> Scenario:
    """Plain doubles, side-out scoring, default noise, 2 spectators + referee."""
    return make(f"basic_game[{seed}]", SimConfig(seed=seed, fps=fps, max_rallies=n_rallies))


@cache
def crossings(seed: int = 2, n_rallies: int = 14) -> Scenario:
    """Many partner crossings: stacking switches, poaches across the centre, one-up-one-back splits."""
    return make(
        f"crossings[{seed}]", SimConfig(seed=seed, max_rallies=n_rallies, p_stack=0.5, p_poach=0.5, p_split=0.3)
    )


@cache
def end_change_match(seed: int = 3, game2_rallies: int = 10) -> Scenario:
    """Full game 1 to 11 + first rallies of game 2 after an end change (>= 30 rallies total).
    Includes crossings (stacking/poach/split) and bystanders: used for AC-2.1/2.2, M3, M4, M5."""
    sim = SimConfig(seed=seed, n_games=2, rally_caps=(None, game2_rallies), p_stack=0.15, p_poach=0.25, p_split=0.12)
    return make(f"end_change_match[{seed}]", sim)


@cache
def full_game(seed: int) -> Scenario:
    """One complete side-out game to 11 (AC-4.3 score reconstruction)."""
    return make(f"full_game[{seed}]", SimConfig(seed=seed, n_games=1))


@cache
def parity_errors(seed: int = 5, n_rallies: int = 18) -> Scenario:
    """Injected position-parity errors (one team stands in swapped courts at serve) — AC-4.3."""
    return make(f"parity_errors[{seed}]", SimConfig(seed=seed, max_rallies=n_rallies, p_parity_error=0.3))


@cache
def two_bounce_faults(seed: int = 6, n_rallies: int = 24) -> Scenario:
    """Frequent two-bounce-rule faults (receiver volleys the serve / server volleys the return) — AC-4.2."""
    return make(f"two_bounce_faults[{seed}]", SimConfig(seed=seed, max_rallies=n_rallies, p_two_bounce_fault=0.35))


@cache
def nvz_faults(seed: int = 7, n_rallies: int = 20) -> Scenario:
    """Frequent NVZ volley faults (feet 0.4-0.6 m inside the kitchen at a volley)."""
    return make(f"nvz_faults[{seed}]", SimConfig(seed=seed, max_rallies=n_rallies, p_nvz_fault=0.5))


@cache
def nvz_faults_pose(seed: int = 17, n_rallies: int = 30) -> Scenario:
    """NVZ volley faults with pose keypoints in the stream (QC 2026-11-24, M4 round 2 verdict): the kitchen rule reads
    the hitter's ankles (SPEC 5.7), so this scene gives it ankles (pose sigma 1.5 px, conf 0.85)."""
    return make(
        f"nvz_faults_pose[{seed}]",
        SimConfig(seed=seed, max_rallies=n_rallies, p_nvz_fault=0.5),
        DetConfig(seed=seed, pose=True),
    )


@cache
def rally_scoring_game(seed: int = 8) -> Scenario:
    return make(f"rally_scoring_game[{seed}]", SimConfig(seed=seed, scoring="rally", n_games=1))


@cache
def singles_game(seed: int = 9, n_rallies: int = 10) -> Scenario:
    """Singles (2 players) — must not crash."""
    return make(f"singles_game[{seed}]", SimConfig(seed=seed, mode="singles", max_rallies=n_rallies))


@cache
def high_fps(seed: int = 10, n_rallies: int = 8) -> Scenario:
    return make(f"high_fps[{seed}]", SimConfig(seed=seed, fps=60.0, max_rallies=n_rallies))


@cache
def clean(seed: int = 11, n_rallies: int = 8) -> Scenario:
    """Low-noise detections (no dropouts / false positives): isolates algorithm error from detector noise."""
    det = DetConfig(
        seed=seed,
        person_sigma_px=0.5,
        person_drop_p=0.0,
        person_fp_rate=0.0,
        ball_sigma_px=0.3,
        ball_drop_p=0.0,
        ball_drop_far_p=0.0,
        ball_drop_near_player_p=0.0,
        ball_fp_rate=0.0,
        spare_ball_xy=None,
    )
    return make(f"clean[{seed}]", SimConfig(seed=seed, max_rallies=n_rallies), det)


@cache
def technique_cases(seed: int = 12, n_rallies: int = 20) -> Scenario:
    """Pose-enabled doubles with clear-cut near-side technique cases and GT verdicts (AC-6.2)."""
    sim = SimConfig(seed=seed, max_rallies=n_rallies, technique=True)
    return make(f"technique_cases[{seed}]", sim, DetConfig(seed=seed, pose=True))


@cache
def technique_cases_low(seed: int = 13, n_rallies: int = 20) -> Scenario:
    """AC-6.2 on a D-PUB-like camera (QC 2026-11-27, M6 round 2): low (1.9 m), close behind the near baseline (2.7 m)
    and beside the court (2.2 m off its centre line), as the public clips' cameras are; same posture cases as
    `technique_cases`. The default technique scene looks down at ~45 deg; the public cameras at ~15-25 deg."""
    from .court import CENTER_X

    cam = {"height": 1.9, "back": 2.7, "lateral": 2.2, "hfov": 90.0, "target": (CENTER_X, 5.0, 0.0)}
    sim = SimConfig(seed=seed, max_rallies=n_rallies, technique=True, camera=cam)
    return make(f"technique_cases_low[{seed}]", sim, DetConfig(seed=seed, pose=True))


def camera_poses(n: int = 60, seed: int = 0):
    """Random fixed cameras over the AC-1.1 ranges (all 14 court kps visible)."""
    return random_cameras(n, seed)


ALL = {
    "basic_game": basic_game,
    "crossings": crossings,
    "end_change_match": end_change_match,
    "full_game": full_game,
    "parity_errors": parity_errors,
    "two_bounce_faults": two_bounce_faults,
    "nvz_faults": nvz_faults,
    "rally_scoring_game": rally_scoring_game,
    "singles_game": singles_game,
    "high_fps": high_fps,
    "clean": clean,
    "technique_cases": technique_cases,
    "technique_cases_low": technique_cases_low,
}


def with_noise(sc: Scenario, **det_changes) -> Scenario:
    tag = ",".join(f"{k}={v}" for k, v in sorted(det_changes.items()))
    return make(f"{sc.name}+noise({tag})", sc.sim, replace(sc.det, **det_changes))
