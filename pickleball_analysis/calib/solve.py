"""Robust multi-frame calibration from the 14 court keypoints (SPEC §5.3).

1. Per frame: label symmetry check (AC-1.2) — of the four labellings (none / lr / tb / both) keep the one whose
   PnP camera is above the ground (a mirrored labelling of a planar court fits perfectly but puts the camera below
   z = 0) and at the near end (SPEC §3: camera end = near end).
2. Focal initialisation from each frame's planar homography (Zhang single-view closed form, principal point at the
   image centre, square pixels); median over frames.
3. Joint Levenberg–Marquardt over all confident keypoints of all frames (static camera: one shared f, R, t, optional
   k1) with Huber weights, analytic Jacobian from `cv2.projectPoints`; frames that disagree with the joint fit are
   dropped and the fit is repeated.
"""

from __future__ import annotations

import logging
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

import numpy as np

from ..config import Config, ensure_config
from ..geometry import COURT_KEYPOINTS_WORLD, NET_Y_M
from .camera import Camera
from .labels import LABEL_PERMS, relabel

log = logging.getLogger(__name__)


class CalibrationError(RuntimeError):
    """Calibration impossible or implausible (too few keypoints, degenerate geometry, focal out of range)."""


@dataclass(frozen=True)
class CalibParams:
    kp_conf: float = 0.5
    min_kps: int = 6
    refine_k1: bool = False
    max_iter: int = 100
    huber_px: float = 2.0
    frame_outlier_px: float = 3.0
    frame_outlier_factor: float = 3.0
    min_focal_frac: float = 0.2
    max_focal_frac: float = 10.0
    max_abs_k1: float = 0.5

    @classmethod
    def from_config(cls, config: Config | Mapping[str, Any] | None = None) -> CalibParams:
        cfg = ensure_config(config)
        c = cfg.calib
        return cls(
            kp_conf=float(cfg.court.kp_conf),
            min_kps=int(cfg.court.min_kps),
            refine_k1=bool(c.refine_k1),
            max_iter=int(c.max_iter),
            huber_px=float(c.huber_px),
            frame_outlier_px=float(c.frame_outlier_px),
            frame_outlier_factor=float(c.frame_outlier_factor),
            min_focal_frac=float(c.min_focal_frac),
            max_focal_frac=float(c.max_focal_frac),
            max_abs_k1=float(c.max_abs_k1),
        )


# ---------------------------------------------------------------------------------------------- helpers
def kp_mask(kps: np.ndarray, kp_conf: float) -> np.ndarray:
    kps = np.asarray(kps, dtype=np.float64)
    return (kps[:, 2] >= kp_conf) & np.isfinite(kps[:, :2]).all(axis=1)


def intrinsics(focal: float, image_size: tuple[int, int]) -> np.ndarray:
    w, h = image_size
    return np.array([[focal, 0.0, w / 2.0], [0.0, focal, h / 2.0], [0.0, 0.0, 1.0]])


def homography(kps: np.ndarray, mask: np.ndarray) -> np.ndarray | None:
    """World XY (m) -> image homography by least squares over the masked keypoints."""
    import cv2

    if int(mask.sum()) < 4:
        return None
    H, _ = cv2.findHomography(COURT_KEYPOINTS_WORLD[mask, :2], np.asarray(kps)[mask, :2].astype(np.float64), 0)
    if H is None or not np.isfinite(H).all():
        return None
    return H


def focal_from_homography(H: np.ndarray, image_size: tuple[int, int]) -> float | None:
    """Zhang closed form for one view with known principal point and square pixels: h1 ⟂ h2 and |h1| = |h2|
    under ω = K^-T K^-1 = diag(1/f², 1/f², 1). Least squares in w = 1/f²; None if w <= 0."""
    w_img, h_img = image_size
    T = np.array([[1.0, 0.0, -w_img / 2.0], [0.0, 1.0, -h_img / 2.0], [0.0, 0.0, 1.0]])
    Hc = T @ H
    Hc = Hc / np.linalg.norm(Hc[:, :2])
    h1, h2 = Hc[:, 0], Hc[:, 1]
    a = np.array([h1[0] * h2[0] + h1[1] * h2[1], h1[0] ** 2 + h1[1] ** 2 - h2[0] ** 2 - h2[1] ** 2])
    b = np.array([h1[2] * h2[2], h1[2] ** 2 - h2[2] ** 2])
    den = float(a @ a)
    if den <= 1e-18:
        return None
    w = -float(a @ b) / den
    if not np.isfinite(w) or w <= 0:
        return None
    return float(1.0 / np.sqrt(w))


def pnp(kps: np.ndarray, mask: np.ndarray, K: np.ndarray, k1: float = 0.0) -> tuple[np.ndarray, np.ndarray] | None:
    """Planar PnP (IPPE) on the masked keypoints -> (rvec, tvec) or None."""
    import cv2

    if int(mask.sum()) < 4:
        return None
    obj = COURT_KEYPOINTS_WORLD[mask].astype(np.float64)
    img = np.asarray(kps)[mask, :2].astype(np.float64)
    dist = np.array([k1, 0.0, 0.0, 0.0])
    try:
        ok, rvec, tvec = cv2.solvePnP(obj, img, K, dist, flags=cv2.SOLVEPNP_IPPE)
    except cv2.error:
        ok = False
    if not ok:
        return None
    return rvec.reshape(3), tvec.reshape(3)


def camera_center(rvec: np.ndarray, tvec: np.ndarray) -> np.ndarray:
    import cv2

    R = cv2.Rodrigues(np.asarray(rvec, dtype=np.float64))[0]
    return -R.T @ np.asarray(tvec, dtype=np.float64).reshape(3)


def detect_label_mode(
    kps: np.ndarray, image_size: tuple[int, int], kp_conf: float = 0.5, focal: float | None = None
) -> tuple[str, float | None]:
    """Which label symmetry makes the camera physically valid (above ground, near end)?

    Returns (mode, zhang focal of this frame or None). Mode "none" when undecidable (too few keypoints)."""
    kps = np.asarray(kps, dtype=np.float64)
    mask = kp_mask(kps, kp_conf)
    H = homography(kps, mask)
    if H is None:
        return "none", None
    f_zhang = focal_from_homography(H, image_size)
    f = focal or f_zhang or float(max(image_size))
    K = intrinsics(f, image_size)
    scored: list[tuple[int, float, str]] = []
    for mode in LABEL_PERMS:
        k2 = relabel(kps, mode)
        pose = pnp(k2, kp_mask(k2, kp_conf), K)
        if pose is None:
            continue
        c = camera_center(*pose)
        # rank: above ground first, then near end; among equals prefer the camera nearest the near side
        rank = (0 if c[2] > 0 else 2) + (0 if c[1] < NET_Y_M else 1)
        scored.append((rank, float(c[1]), mode))
    if not scored:
        return "none", f_zhang
    scored.sort()
    return scored[0][2], f_zhang


# ---------------------------------------------------------------------------------------------- refinement
@dataclass
class _Fit:
    f: float
    rvec: np.ndarray
    tvec: np.ndarray
    k1: float
    cost: float
    errors: np.ndarray  # per-observation px error
    pp: tuple[float, float] | None = None  # principal point (None = image centre)


def _project(
    obj: np.ndarray,
    f: float,
    rvec: np.ndarray,
    tvec: np.ndarray,
    k1: float,
    size: tuple[int, int],
    pp: tuple[float, float] | None = None,
):
    import cv2

    K = intrinsics(f, size)
    if pp is not None:
        K[0, 2], K[1, 2] = pp
    uv, J = cv2.projectPoints(obj, rvec, tvec, K, np.array([k1, 0.0, 0.0, 0.0]))
    return uv.reshape(-1, 2), J


def refine(
    obj: np.ndarray,
    img: np.ndarray,
    f0: float,
    rvec0: np.ndarray,
    tvec0: np.ndarray,
    image_size: tuple[int, int],
    refine_k1: bool = False,
    k10: float = 0.0,
    max_iter: int = 100,
    huber_px: float = 2.0,
    pp_sigma_px: float | None = None,
) -> _Fit:
    """Huber-weighted Levenberg–Marquardt over (f, rvec, tvec[, k1][, cx, cy]).

    The principal point stays at the image centre unless `pp_sigma_px` is given; then it is refined under a
    Gaussian prior (sigma px) centred on the image centre."""
    centre = np.array([image_size[0] / 2.0, image_size[1] / 2.0])
    refine_pp = pp_sigma_px is not None and pp_sigma_px > 0
    p = np.r_[f0, np.asarray(rvec0, float).reshape(3), np.asarray(tvec0, float).reshape(3)]
    if refine_k1:
        p = np.r_[p, k10]
    if refine_pp:
        p = np.r_[p, centre]
    i_k1 = 7 if refine_k1 else None
    i_pp = 7 + int(refine_k1) if refine_pp else None

    def unpack(q: np.ndarray):
        k1 = float(q[i_k1]) if i_k1 is not None else k10
        pp = (float(q[i_pp]), float(q[i_pp + 1])) if i_pp is not None else None
        return float(q[0]), q[1:4], q[4:7], k1, pp

    def evaluate(q: np.ndarray) -> tuple[float, np.ndarray, np.ndarray, np.ndarray]:
        f, r, t, k1, pp = unpack(q)
        uv, J = _project(obj, f, r, t, k1, image_size, pp)
        res = uv - img
        e = np.linalg.norm(res, axis=1)
        w = np.where(e <= huber_px, 1.0, huber_px / np.maximum(e, 1e-12))
        cost = float(np.sum(np.where(e <= huber_px, 0.5 * e * e, huber_px * (e - 0.5 * huber_px))))
        cols = [J[:, 6] + J[:, 7], J[:, 0:3], J[:, 3:6]]
        if refine_k1:
            cols.append(J[:, 10:11])
        if refine_pp:
            cols.append(J[:, 8:10])
        Jp = np.column_stack(cols)
        sw = np.repeat(np.sqrt(w), 2)
        rv, Jv = res.ravel() * sw, Jp * sw[:, None]
        if refine_pp:
            d = (np.asarray(pp) - centre) / float(pp_sigma_px)
            cost += 0.5 * float(d @ d)
            Jprior = np.zeros((2, Jv.shape[1]))
            Jprior[0, i_pp] = Jprior[1, i_pp + 1] = 1.0 / float(pp_sigma_px)
            rv, Jv = np.r_[rv, d], np.vstack([Jv, Jprior])
        return cost, rv, Jv, e

    cost, r, J, e = evaluate(p)
    lam = 1e-3
    for _ in range(int(max_iter)):
        if cost <= 0 or not np.isfinite(cost):
            break
        A = J.T @ J
        g = J.T @ r
        improved, rel = False, 0.0
        for _ in range(10):
            try:
                step = np.linalg.solve(A + lam * np.diag(np.diag(A) + 1e-12), -g)
            except np.linalg.LinAlgError:
                step = None
            if step is None or not np.isfinite(step).all():
                break
            q = p + step
            if q[0] <= 1.0:
                lam *= 4.0
                continue
            c2, r2, J2, e2 = evaluate(q)
            if np.isfinite(c2) and c2 < cost:
                rel = (cost - c2) / max(cost, 1e-12)
                p, cost, r, J, e = q, c2, r2, J2, e2
                lam = max(lam / 3.0, 1e-9)
                improved = True
                break
            lam *= 4.0
        if not improved or rel < 1e-10:
            break
    f, rv, tv, k1, pp = unpack(p)
    return _Fit(f, np.array(rv), np.array(tv), k1, cost, e, pp)


# ---------------------------------------------------------------------------------------------- calibrate
@dataclass
class _Frame:
    idx: int
    kps: np.ndarray
    mask: np.ndarray
    mode: str
    f_zhang: float | None


def _prepare(kps_seq: Sequence[np.ndarray | None], image_size: tuple[int, int], p: CalibParams) -> list[_Frame]:
    out: list[_Frame] = []
    for i, k in enumerate(kps_seq):
        if k is None:
            continue
        k = np.asarray(k, dtype=np.float64)
        if k.shape != (14, 3) or int(kp_mask(k, p.kp_conf).sum()) < max(4, p.min_kps):
            continue
        mode, f_z = detect_label_mode(k, image_size, p.kp_conf)
        k = relabel(k, mode)
        out.append(_Frame(i, k, kp_mask(k, p.kp_conf), mode, f_z))
    return out


def _stack(frames: list[_Frame]) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    obj = np.vstack([COURT_KEYPOINTS_WORLD[fr.mask] for fr in frames]).astype(np.float64)
    img = np.vstack([fr.kps[fr.mask, :2] for fr in frames]).astype(np.float64)
    owner = np.concatenate([np.full(int(fr.mask.sum()), j) for j, fr in enumerate(frames)])
    return obj, img, owner


def _fit_frames(frames: list[_Frame], image_size: tuple[int, int], p: CalibParams, f_init: list[float]) -> _Fit:
    obj, img, _ = _stack(frames)
    ref = frames[0]
    best: _Fit | None = None
    for f0 in f_init:
        pose = pnp(ref.kps, ref.mask, intrinsics(f0, image_size))
        if pose is None:
            continue
        fit = refine(obj, img, f0, pose[0], pose[1], image_size, p.refine_k1, 0.0, p.max_iter, p.huber_px)
        if best is None or fit.cost < best.cost:
            best = fit
    if best is None:
        raise CalibrationError("PnP failed for every focal initialisation")
    return best


def _focal_candidates(frames: list[_Frame], image_size: tuple[int, int], p: CalibParams) -> list[float]:
    span = float(max(image_size))
    lo, hi = p.min_focal_frac * span, p.max_focal_frac * span
    fz = [fr.f_zhang for fr in frames if fr.f_zhang is not None and lo <= fr.f_zhang <= hi]
    if fz:
        f0 = float(np.median(fz))
        return [f0, 0.8 * f0, 1.25 * f0]
    return [float(f) for f in np.geomspace(max(lo, 0.3 * span), min(hi, 4.0 * span), 9)]


def calibrate(
    kps_seq: Sequence[np.ndarray | None],
    image_size: tuple[int, int],
    config: Config | Mapping[str, Any] | None = None,
) -> Camera:
    """Calibrate one static camera from a sequence of (14, 3) court keypoint arrays (u, v, conf).

    Frames with fewer than `court.min_kps` confident keypoints are ignored. Raises `CalibrationError` if nothing
    usable remains or the result is implausible."""
    p = CalibParams.from_config(config)
    size = (int(image_size[0]), int(image_size[1]))
    if isinstance(kps_seq, np.ndarray) and kps_seq.ndim == 2:
        kps_seq = [kps_seq]
    frames = _prepare(list(kps_seq), size, p)
    if not frames:
        raise CalibrationError("no frame with enough confident court keypoints")
    f_init = _focal_candidates(frames, size, p)
    fit = _fit_frames(frames, size, p, f_init)
    used = frames
    # drop frames that disagree with the joint fit (moved camera, bad detection) and refit
    for _ in range(2):
        if len(used) < 2:
            break
        _, _, owner = _stack(used)
        per_frame = np.array([float(np.mean(fit.errors[owner == j])) for j in range(len(used))])
        thr = max(p.frame_outlier_px, p.frame_outlier_factor * float(np.median(per_frame)))
        keep = per_frame <= thr
        if keep.all() or not keep.any():
            break
        used = [fr for fr, k in zip(used, keep, strict=True) if k]
        fit = _fit_frames(used, size, p, [fit.f] + f_init)
    return _make_camera(fit, frames, used, size, p, f_init)


def _make_camera(
    fit: _Fit, frames: list[_Frame], used: list[_Frame], size: tuple[int, int], p: CalibParams, f_init: list[float]
) -> Camera:
    import cv2

    span = float(max(size))
    if not (np.isfinite(fit.f) and p.min_focal_frac * span <= fit.f <= p.max_focal_frac * span):
        raise CalibrationError(f"focal {fit.f:.1f} px outside the plausible range")
    if abs(fit.k1) > p.max_abs_k1:
        raise CalibrationError(f"k1 {fit.k1:.3f} implausible")
    R = cv2.Rodrigues(fit.rvec)[0]
    modes = Counter(fr.mode for fr in frames)
    cam = Camera(
        K=intrinsics(fit.f, size),
        R=R,
        t=fit.tvec,
        image_size=size,
        k1=fit.k1,
        kp_conf=p.kp_conf,
        label_mode=modes.most_common(1)[0][0],
        info={
            "n_frames": len(frames),
            "n_frames_used": len(used),
            "n_obs": int(len(fit.errors)),
            "mean_err_px": float(np.mean(fit.errors)) if len(fit.errors) else None,
            "rms_px": float(np.sqrt(np.mean(fit.errors**2))) if len(fit.errors) else None,
            "focal_init_px": float(f_init[0]),
            "label_modes": dict(modes),
        },
    )
    if not cam.center[2] > 0:
        raise CalibrationError("camera below the ground plane")
    if any(fr.mode != "none" for fr in frames):
        log.info("court keypoint labels corrected: %s", dict(modes))
    return cam
