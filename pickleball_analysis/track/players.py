"""M2 doubles player tracking with persistent identity (SPEC §5.4) — orchestration and the `players` table.

Pipeline (offline, the whole stream is known):
1. Candidates (`track.candidates`): foot points inside the court + margins (never clipped), ground covariance from
   the camera Jacobian, appearance descriptor from video, bottom-cut boxes checked against a plausible person height.
2. L1 tracklets (`track.tracklets`): CV Kalman in metres + Hungarian for every candidate; pure, short.
3. L2 persons (`track.persons`): one global min-cost path cover with hard physical constraints - everyone is somebody.
4. L3 roles (`track.roles`): per person and 1 s bin, player or not (Viterbi + side cap).
5. L4 ids (`track.ids`): A1/A2/B1/B2 = main players, substitutes A3/B3...; one person, one id.
6. Output (`build_players_table`): rows only in player bins; per id and stint, segments split at long un-bridged gaps
   or after `jump_frames`
   consecutive observations fail the Kalman innovation gate (isolated failures are dropped as outliers); every frame
   of a segment is RTS-smoothed; `speed` = |v| of the smoothed state and is never above `max_speed_mps` (metrics
   compute distance from the smoothed position steps); `interpolated` = no detection that frame; rows observed only
   through a bottom-cut box (feet below the image) carry `conf` x `cut_conf_scale`; the side cap is part of the L3 solution
   (nothing is cut after it). `invariant_counts` = I1-I3 self-check (must be 0).
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field, replace

import numpy as np
import pandas as pd

from ..config import Config
from ..geometry import NET_Y_M
from ..io.tables import conform
from . import kalman as kf
from .candidates import (
    Candidate,
    filter_candidates,
    foot_observations,
    ground_covariances,
    in_play_area,
)
from .ids import L4Session, assign_ids, chain_persons, detach_overlap_fragments
from .interp import interpolate_gaps
from .persons import L2Params, Person, associate, calibrate_appearance, insert_loose
from .roles import BIN_S, L3Params, Roles, assign_roles
from .tracklets import Tracklet, TrackletBuilder, foot_noise_px, split_on_appearance_change

I1_NOISE_M = 0.5  # I1 allowance on top of max_speed * dt between consecutive rows of an id

__all__ = [
    "Candidate",
    "Observation",
    "Person",
    "PlayerTracker",
    "Tracklet",
    "TrackletBuilder",
    "build_players_table",
    "filter_candidates",
    "foot_observations",
    "ground_covariances",
    "in_play_area",
    "invariant_counts",
    "link_identities",
    "split_on_appearance_change",
]


def link_identities(
    tracklets, cfg: Config, per_side: int, rallies=(), step: float = 1 / 30, session_s=None, loose=(), report=None
):
    """L2 + L3 + L4: (persons, roles, {pid: player_id}, {pid: player bins}, warnings). Pure. `report` (a dict)
    receives L2's "end_changes"."""
    report = {} if report is None else report
    prm = replace(L2Params.from_config(cfg), per_side=per_side)
    persons = associate(tracklets, prm, list(loose), rallies, report)  # positions are final
    prm_s, model_s, ctx_s, stray = report.pop("_session", (None, None, None, None))
    pc = cfg.players
    persons, report["overlap_detached"] = detach_overlap_fragments(
        persons, model_s, int(pc.l2_head_descriptors), int(pc.l2_app_min_n), float(pc.l4_detach_max_s)
    )
    session = None
    if prm_s is not None:
        session = L4Session(
            prm_s,
            model_s,
            ctx_s,
            float(pc.l4_join_lr),
            float(pc.l4_motion_gap_s),
            cut_blind=bool(pc.l3_chain_cut_blind),
        )
    chains = session is not None and bool(pc.l3_chains)
    if chains:  # F-M2-57: slot chains before L3; loose pieces in the chains' new gaps (F-M2-56)
        hn, mn, cut = int(pc.l2_head_descriptors), int(pc.l2_app_min_n), float(pc.l3_chain_split_s)
        ses_c = replace(session, join_lr=float(np.exp(pc.l3_chain_log_odds)))
        persons, report["chains"] = chain_persons(persons, ses_c, hn, mn, cut)
        used = {id(tr) for p in persons for tr in p.tracklets}
        rest = [tr for tr in loose if id(tr) not in used]
        report.setdefault("loose", {})["inserted_chains"] = insert_loose(persons, rest, prm_s, model_s, ctx_s, stray)
    if not bool(pc.l4_path_cover):
        session = None  # greedy slot join (config comment)
    if session_s is None:
        ts = [t for tr in tracklets for t in (tr.start_t, tr.end_t)]
        session_s = max(ts) - min(ts) + step if ts else 0.0
    roles = assign_roles(persons, rallies, step, L3Params.from_config(cfg, per_side, session_s))
    starts = [float(t0) for t0, _ in rallies]
    prm2 = L2Params.from_config(cfg)
    model = model_s if prm_s is not None else calibrate_appearance(list(tracklets), prm2)  # L2's (same samples)
    app_lr = None if model is None else (lambda h: float(np.exp(-model.cost(h))))
    ids, bins, warnings = assign_ids(
        persons,
        roles,
        per_side,
        starts,
        float(cfg.players.l2_blind_gap_s),
        app_lr,
        prm2.head_n,
        prm2.app_min_n,
        (prm2.max_speed, prm2.noise, prm2.sigma_k, prm2.long_gap),
        session,
        chains and bool(pc.l4_chain_names_only),
    )
    return persons, roles, ids, bins, warnings


@dataclass
class Observation:
    frame: int
    t: float
    player_id: str
    segment: int
    u: float
    v: float
    x: float
    y: float
    conf: float
    cov: np.ndarray | None = None


@dataclass
class PlayerTracker:
    cfg: Config
    mode: str = "doubles"
    frames: list[int] = field(default_factory=list)
    times: list[float] = field(default_factory=list)
    persons: list[Person] = field(default_factory=list)
    roles: Roles | None = None
    ids: dict[int, str] = field(default_factory=dict)
    player_bins: dict[int, set[int]] = field(default_factory=dict)
    _warnings: list[dict] = field(default_factory=list)
    l2_report: dict = field(default_factory=dict)
    tracklets: list[Tracklet] = field(default_factory=list)
    loose: list[Tracklet] = field(default_factory=list)
    boxes: dict[int, np.ndarray] = field(default_factory=dict)  # frame -> (n, 4) person boxes (occluders)
    inputs: list[tuple[int, float, list[Candidate]]] = field(default_factory=list)
    noise_scale: float = 1.0  # variance scale applied to the candidates' ground covariances (adaptive noise)
    _finished: bool = False

    def __post_init__(self) -> None:
        self.builder = TrackletBuilder(self.cfg)

    @property
    def per_side(self) -> int:
        pc = self.cfg.players
        return int(pc.per_side_singles if self.mode == "singles" else pc.per_side_doubles)

    def update(self, frame: int, t: float, candidates: list[Candidate], persons: Sequence | None = None) -> None:
        self.frames.append(int(frame))
        self.times.append(float(t))
        self.inputs.append((int(frame), float(t), candidates))
        self.builder.update(frame, t, candidates)
        if persons:
            self.boxes[int(frame)] = np.array([[b.x1, b.y1, b.x2, b.y2] for b in persons], dtype=float)

    def finish(self, ref_frames: Sequence[int] = (), rallies: Sequence[tuple[float, float]] = ()) -> None:
        """L2-L4 over the finished tracklets; `rallies` = (t_start, t_end) intervals. `ref_frames` is unused (the
        team reference is the first rally start where the main players all play, SPEC §5.4). Idempotent."""
        if self._finished:
            return
        self._finished = True
        self._adapt_noise()
        self.inputs = []  # the candidates are no longer needed (the tracklets keep what they use)
        self.tracklets, self.loose = self.builder.finish()
        step = self.builder._step if self.builder._step > 0 else 1 / 30
        self.persons, self.roles, self.ids, self.player_bins, self._warnings = link_identities(
            self.tracklets,
            self.cfg,
            self.per_side,
            rallies,
            step,
            (self.times[-1] - self.times[0] + step) if self.times else 0.0,
            self.loose,
            self.l2_report,
        )

    def _adapt_noise(self) -> None:
        """If the foot points are noisier than `meas_sigma_px` (`tracklets.foot_noise_px` larger by more than
        `noise_adapt_ratio`), the pixel-noise part of every candidate covariance is rebuilt for the measured sigma
        (variance ratio <= `noise_adapt_max`; floor and cut-ray terms unchanged) and stage 1 re-runs once: a noisier
        detector / footage keeps its tracklets and gets correspondingly smoother output instead of breaking up.
        Never scaled down (the configured noise is a floor)."""
        pc = self.cfg.players
        t0 = self.times[0] if self.times else 0.0
        sigma = foot_noise_px(
            self.builder.current(),
            int(pc.noise_adapt_min_samples),
            t0 + float(pc.l2_window_s),
            float(pc.noise_min_track_s),
        )
        if sigma is None or sigma <= float(pc.noise_adapt_ratio) * float(pc.meas_sigma_px):
            return
        ratio = min((sigma / float(pc.meas_sigma_px)) ** 2, float(pc.noise_adapt_max))
        # quarter-octave steps: a few more or fewer samples (a stray box, a split) never rescale every covariance (I5)
        self.noise_scale = float(2.0 ** (np.round(4.0 * np.log2(ratio)) / 4.0))
        self.builder = TrackletBuilder(self.cfg, self.noise_scale)
        for frame, t, cands in self.inputs:
            for c in cands:
                if c.cov is not None and c.cov_px is not None:
                    c.cov = c.cov + (self.noise_scale - 1.0) * c.cov_px
                    c.cov_px = self.noise_scale * c.cov_px
                elif c.cov is not None:
                    c.cov = c.cov * self.noise_scale
            self.builder.update(frame, t, cands)

    def sample_invariants(self) -> dict[str, int]:
        """I1 on what L2 linked (F-M2-44): consecutive samples of an id never move faster than max_speed * dt +
        k sqrt(sigma_a^2 + sigma_b^2) (+ the gate noise); I3 counted on the L3 solution."""
        pc = self.cfg.players
        vmax, k, noise = float(pc.max_speed_mps), float(pc.i1_sigma_k), float(pc.gate_noise_m)
        n = 0
        by: dict[str, list] = {}
        for o in self.observations():
            by.setdefault(o.player_id, []).append(o)
        for obs in by.values():
            obs.sort(key=lambda o: o.frame)
            for a, b in zip(obs, obs[1:], strict=False):
                sa = float(np.sqrt(np.max(np.linalg.eigvalsh(a.cov)))) if a.cov is not None else 0.05
                sb = float(np.sqrt(np.max(np.linalg.eigvalsh(b.cov)))) if b.cov is not None else 0.05
                if np.hypot(b.x - a.x, b.y - a.y) > vmax * (b.t - a.t) + noise + k * np.hypot(sa, sb):
                    n += 1
        return {
            "I1_speed": n,
            "I3_roles": int(self.roles.over_cap) if self.roles else 0,
            "overlap_detached": int(self.l2_report.get("overlap_detached", 0)),  # S6: fragments detached (repairs)
        }

    def end_changes(self) -> list[dict]:
        """End changes L2 took (S4): [{"t_start", "t_end"}]."""
        return list(self.l2_report.get("end_changes", []))

    def warnings(self) -> list[dict]:
        """L2 links made without appearance after a long gap, and possible returning players (new ids)."""
        return list(self._warnings)

    def role_margins(self) -> dict[str, dict[str, float]]:
        """Per player id: mean emission of his weakest stint and its standard error (how far above the threshold he
        plays; R8 margin report)."""
        out = {}
        for pid, pl in self.ids.items():
            if not self.roles or pid not in self.roles.bins:
                continue
            bins = self.roles.bins[pid]
            play = self.player_bins.get(pid, set())
            runs, cur = [], []
            for b, e in zip(bins.b.tolist(), bins.e.tolist(), strict=True):
                if b in play:
                    cur.append(e)
                elif cur:
                    runs.append(cur)
                    cur = []
            if cur:
                runs.append(cur)
            if runs:
                worst = min(runs, key=lambda r: float(np.mean(r)))
                se = float(np.std(worst) / np.sqrt(len(worst))) if len(worst) > 1 else 0.0
                out[pl] = {"stint_emission": float(np.mean(worst)), "stderr": se, "bins": len(worst)}
        return out

    def observations(self) -> list[Observation]:
        """Samples of every player person in his player bins; `segment` numbers his stints (never interpolated
        across a stretch where he is not a player)."""
        cut_scale = float(self.cfg.players.cut_conf_scale)
        out = []
        for p in self.persons:
            pid = self.ids.get(p.pid)
            if pid is None:
                continue
            play = self.player_bins.get(p.pid, set())
            present = self.roles.bins[p.pid].b.tolist() if self.roles and p.pid in self.roles.bins else []
            stint, seg, was = {}, 0, False
            for b in present:
                now = b in play
                seg += int(now and not was)
                stint[b] = seg
                was = now
            info = {}
            for tr in p.tracklets:
                for k, fr in enumerate(tr.frames):
                    info.setdefault(fr, (tr, k))
            for fr in sorted(info):
                tr, k = info[fr]
                b = int(np.floor(tr.times[k] / BIN_S))
                if b not in play:
                    continue
                u, v = tr.uv[k]
                x, y = tr.xy[k]
                conf = tr.conf[k] * (cut_scale if tr.cuts[k] else 1.0)
                out.append(Observation(fr, tr.times[k], pid, stint[b], u, v, x, y, conf, tr.cov[k]))
        return out

    def to_frame(self, ref_frames: Sequence[int] = ()) -> pd.DataFrame:
        if not self._finished and self.frames:
            self.finish(ref_frames)
        df = build_players_table(self.observations(), self.frames, self.times, self.cfg, self.boxes)
        return df.reset_index(drop=True) if len(df) else df


def invariant_counts(df: pd.DataFrame, max_speed: float, per_side: int) -> dict[str, int]:
    """I1-I3 on a players table (SPEC §5.4): implied speed between consecutive rows of an id above max_speed * dt +
    `I1_NOISE_M`; an id twice in one frame; more than `per_side` ids per side or per team in a frame."""
    out = {"I1_speed": 0, "I2_two_places": 0, "I3_per_side": 0, "I3_per_team": 0}
    if df is None or not len(df):
        return out
    pl = df.dropna(subset=["x", "y"])
    out["I2_two_places"] = int(pl.duplicated(["frame", "player_id"]).sum())
    for _, g in pl.sort_values("frame", kind="stable").groupby("player_id"):
        t = g["t"].to_numpy(float)
        xy = g[["x", "y"]].to_numpy(float)
        if len(t) > 1:
            d = np.hypot(*np.diff(xy, axis=0).T)
            out["I1_speed"] += int((d > max_speed * np.diff(t) + I1_NOISE_M).sum())
    side = (pl["y"].to_numpy(float) >= NET_Y_M).astype(int)
    out["I3_per_side"] = int((pl.assign(_s=side).groupby(["frame", "_s"]).size() > per_side).sum())
    team = pl["player_id"].astype(str).str[0]
    out["I3_per_team"] = int((pl.assign(_t=team).groupby(["frame", "_t"]).size() > per_side).sum())
    return out


# ------------------------------------------------------------------------------------------------- output table
@dataclass
class _SmoothParams:
    q_track: float
    q_smooth: float
    speed_sigma: float
    gate_chi2: float
    jump_frames: int
    max_gap: int
    max_speed: float
    default_r: np.ndarray

    @classmethod
    def from_config(cls, cfg: Config) -> _SmoothParams:
        pc = cfg.players
        return cls(
            q_track=float(pc.kalman_q),
            q_smooth=float(pc.smooth_q),
            speed_sigma=float(pc.init_speed_sigma_mps),
            gate_chi2=float(pc.gate_chi2),
            jump_frames=int(pc.jump_frames),
            max_gap=int(pc.max_gap_frames),
            max_speed=float(pc.max_speed_mps),
            default_r=np.eye(2) * float(pc.default_meas_sigma_m) ** 2,
        )


def build_players_table(
    observations: list[Observation],
    frames: Sequence[int],
    times: Sequence[float],
    cfg: Config,
    boxes: dict[int, np.ndarray] | None = None,
) -> pd.DataFrame:
    """Per player: segments (innovation-gated), RTS-smooth every frame of each segment, speed = |v| (never > max)."""
    pc = cfg.players
    sp = _SmoothParams.from_config(cfg)
    all_frames = np.asarray(frames, dtype=np.int64)
    all_times = np.asarray(times, dtype=np.float64)
    order = np.argsort(all_frames, kind="stable")
    all_frames, all_times = all_frames[order], all_times[order]
    bridge = (
        _occlusion_bridge(boxes, float(pc.max_occluded_gap_s), float(pc.occluded_frac), float(pc.occluded_margin_px))
        if boxes
        else None
    )
    by_pid: dict[tuple[str, int], list[Observation]] = {}
    for o in observations:
        by_pid.setdefault((o.player_id, o.segment), []).append(o)
    parts: list[pd.DataFrame] = []  # column arrays per segment (no per-row Python objects: long sessions)
    for (pid, _), obs in sorted(by_pid.items()):
        obs.sort(key=lambda o: o.frame)
        for piece in plan_segments(obs, sp, bridge):
            parts.append(_plausible_rows(pid, piece, all_frames, all_times, sp))
    df = pd.concat(parts, ignore_index=True) if parts else pd.DataFrame()
    if len(df):
        df = df.sort_values(["frame", "player_id"], kind="stable")
    return conform(df, "players")


def _r(o: Observation, sp: _SmoothParams) -> np.ndarray:
    return sp.default_r if o.cov is None else o.cov


def plan_segments(obs: list[Observation], sp: _SmoothParams, bridge=None) -> list[list[Observation]]:
    """Split a frame-sorted track into segments to smooth independently.

    A forward Kalman (`kalman_q`) runs through the observations. A gap of more than `max_gap_frames` missing frames
    ends a segment unless `bridge(prev, cur)` says the player was hidden behind a nearer person. An observation whose
    innovation fails the chi² gate is held back: if `jump_frames` consecutive ones fail, the person really moved
    (or the track jumped) -> a new segment starts at the first of them; if a later observation passes again, the held
    ones were isolated outliers (merged / partial boxes) and are dropped. Single noisy steps never split a segment."""
    if not obs:
        return []
    segments: list[list[Observation]] = []
    cur: list[Observation] = []
    pending: list[Observation] = []
    s = p = None

    def start(o: Observation):
        return kf.initial_state(np.array([o.x, o.y]), _r(o, sp), sp.speed_sigma)

    for o in obs:
        last = cur[-1] if cur else None
        if last is None:
            cur, pending = [o], []
            s, p = start(o)
            continue
        ref = pending[-1] if pending else last
        if o.frame - ref.frame - 1 > sp.max_gap and not (bridge is not None and bridge(ref, o)):
            segments.append(cur)
            for q in pending:  # held-back observations before a long gap: their own short segment
                segments.append([q])
            cur, pending = [o], []
            s, p = start(o)
            continue
        if o.t <= last.t:
            continue
        sp_, pp_ = kf.predict(s, p, o.t - last.t, sp.q_track)
        d2 = kf.mahalanobis2(sp_, pp_, np.array([o.x, o.y]), _r(o, sp))
        if d2 <= sp.gate_chi2:
            s, p = kf.update(sp_, pp_, np.array([o.x, o.y]), _r(o, sp))
            cur.append(o)
            pending = []  # isolated outliers: dropped
            continue
        pending.append(o)
        if len(pending) >= sp.jump_frames:
            segments.append(cur)
            cur = [pending[0]]
            s, p = start(pending[0])
            for q in pending[1:]:
                sq, pq = kf.predict(s, p, q.t - cur[-1].t, sp.q_track)
                s, p = kf.update(sq, pq, np.array([q.x, q.y]), _r(q, sp))
                cur.append(q)
            pending = []
    segments.append(cur)
    return [seg for seg in segments if seg]


def _occlusion_bridge(boxes: dict[int, np.ndarray], max_gap_s: float, min_frac: float, margin_px: float = 2.0):
    """Gap test: the player was hidden behind someone nearer the camera. True when, on >= `min_frac` of the gap's
    frames, the linearly interpolated foot pixel lies inside a person box, at least `margin_px` above its bottom."""

    def bridge(prev: Observation, cur: Observation) -> bool:
        if cur.t - prev.t > max_gap_s:
            return False
        fr = np.arange(prev.frame + 1, cur.frame)
        if not len(fr):
            return True
        w = (fr - prev.frame) / float(cur.frame - prev.frame)
        u = prev.u + w * (cur.u - prev.u)
        v = prev.v + w * (cur.v - prev.v)
        hidden = 0
        for f, uu, vv in zip(fr, u, v, strict=True):
            b = boxes.get(int(f))
            if b is not None and len(b):
                inside = (b[:, 0] <= uu) & (uu <= b[:, 2]) & (b[:, 1] <= vv) & (vv < b[:, 3] - margin_px)
                hidden += bool(inside.any())
        return hidden >= min_frac * len(fr)

    return bridge


def _plausible_rows(
    pid: str, obs: list[Observation], all_frames: np.ndarray, all_times: np.ndarray, sp: _SmoothParams
) -> pd.DataFrame:
    """Smoothed rows of one segment. Where the smoothed speed exceeds `max_speed_mps`, the segment is split at the
    observation gap containing the peak and each part is smoothed on its own (iteratively, parts always shrink).
    Speed is never clipped; a row that would still exceed the limit gets NaN speed (absolute guarantee)."""
    out: list[dict[str, np.ndarray]] = []
    stack = [obs]
    while stack:
        part = stack.pop()
        cols = _segment_rows(pid, part, all_frames, all_times, sp)
        i = int(np.nanargmax(cols["speed"])) if np.isfinite(cols["speed"]).any() else 0
        if not cols["speed"][i] > sp.max_speed or len(part) < 2:
            out.append(cols)
            continue
        frames = np.array([o.frame for o in part])
        k = int(np.searchsorted(frames, cols["frame"][i], side="right"))
        k = min(max(k, 1), len(part) - 1)
        stack.extend([part[k:], part[:k]])
    df = pd.DataFrame({key: np.concatenate([c[key] for c in out]) for key in out[0]})
    speed = df["speed"].to_numpy(dtype=float)
    df["speed"] = np.where(speed <= sp.max_speed, speed, np.nan)
    return df


def _segment_rows(
    pid: str, obs: list[Observation], all_frames: np.ndarray, all_times: np.ndarray, sp: _SmoothParams
) -> dict[str, np.ndarray]:
    f = np.array([o.frame for o in obs], dtype=np.int64)
    sel = (all_frames >= f[0]) & (all_frames <= f[-1])
    qf, qt = all_frames[sel], all_times[sel]
    idx = np.searchsorted(qf, f)
    z = np.full((len(qf), 2), np.nan)
    r = np.repeat(sp.default_r[None], len(qf), axis=0)
    z[idx] = [[o.x, o.y] for o in obs]
    r[idx] = [_r(o, sp) for o in obs]
    s, _ = kf.rts_smooth(qt, z, r, sp.q_smooth, sp.speed_sigma)
    uvc = np.array([[o.u, o.v, o.conf] for o in obs], dtype=float)
    filled, interp = interpolate_gaps(f, uvc, qf, len(qf))
    speed = np.hypot(s[:, 2], s[:, 3])  # |v| of the smoothed state; distance = sum(speed) * dt
    n = len(qf)
    interp = np.asarray(interp, dtype=bool)
    return {
        "frame": qf.astype(np.int64),
        "t": qt.astype(float),
        "player_id": np.full(n, pid, dtype=object),
        "team": np.full(n, pid[0], dtype=object),
        "u": filled[:, 0].astype(float),
        "v": filled[:, 1].astype(float),
        "x": s[:, 0].astype(float),
        "y": s[:, 1].astype(float),
        "speed": speed.astype(float),
        "conf": np.where(interp, np.nan, filled[:, 2]).astype(float),
        "interpolated": interp,
    }


def split_implausible(obs: list[Observation], max_speed_mps: float) -> list[list[Observation]]:
    """Split a frame-sorted track wherever consecutive samples imply a speed above `max_speed_mps` (no noise slack)."""
    if not obs:
        return []
    pieces: list[list[Observation]] = [[obs[0]]]
    for prev, cur in zip(obs[:-1], obs[1:], strict=True):
        dt = cur.t - prev.t
        dist = float(np.hypot(cur.x - prev.x, cur.y - prev.y))
        if dt <= 0 or dist > max_speed_mps * dt:
            pieces.append([cur])
        else:
            pieces[-1].append(cur)
    return pieces


def moving_average(values: np.ndarray, window: int) -> np.ndarray:
    """Centred moving average along axis 0 with truncated windows at the edges."""
    values = np.asarray(values, dtype=float)
    n = len(values)
    k = window // 2
    out = np.empty_like(values)
    for i in range(n):
        out[i] = values[max(0, i - k) : min(n, i + k + 1)].mean(axis=0)
    return out


def smoothed_speed(t: np.ndarray, xy: np.ndarray, window: int) -> np.ndarray:
    """|centred mean of step velocities| — never exceeds the largest raw step speed in the window."""
    n = len(t)
    speed = np.full(n, np.nan)
    if n < 2:
        return speed
    dt = np.diff(t)
    vel = np.diff(xy, axis=0) / np.where(dt > 0, dt, np.nan)[:, None]
    k = window // 2
    for i in range(n):
        lo, hi = max(0, i - k), min(n - 1, i + k)
        if hi <= lo:
            lo = max(0, i - 1)
            hi = lo + 1
        chunk = vel[lo:hi]
        chunk = chunk[np.isfinite(chunk).all(axis=1)]
        if len(chunk):
            speed[i] = float(np.linalg.norm(chunk.mean(axis=0)))
    return speed
