"""Calibration audit from a metric depth model (MoGe-2 ViT-S read through MAGE; docs/METRIC3D.md §5).

The court calibration solves focal, pose and the camera's height from one plane (the court). A single plane leaves
focal and tilt weakly separated, and the ball's 3-D physics fit rests on that camera. MoGe-2 reconstructs the same
frame in 3-D on its own: its focal, the court plane's tilt and the camera's height above it are independent readings.

1. Run MoGe-2 on one frame the main camera covers.
2. Rulers: every court line (keypoint pair) the camera sees, pixel ends from the calibrated projection, length from
   the court geometry; its 3-D length in the reconstruction is a MAGE measurement x_i = s·y_i (Eqs. 1–3, noise 0.08 +
   endpoint term, App. A.1). The posterior gives the depth model's metric correction s.
3. Court plane: least-squares plane through the reconstruction at a grid of court points (worst 20 % residuals
   dropped once). Camera height = s × the plane's distance to the camera centre; pitch = angle between the optical
   axis and the court; focal from MoGe-2's own intrinsics.
4. Compare with the calibrated camera; `consistent = false` when one reading is off by more than its config tolerance.

Opt-in (config `depth_check.enabled`, default off): needs onnxruntime and MoGe-2's weights. Diagnostic only: no table,
KPI or flag changes; any failure gives `{"ok": false, "reason": ...}`.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np

from ..config import Config
from ..geometry import COURT_KEYPOINTS_WORLD, COURT_LENGTH_M, COURT_LINES, COURT_WIDTH_M
from ..metric3d import Ruler, estimate_scale
from .camera import Camera

DEPTH_CACHE = Path.home() / ".cache" / "pickleball_analysis" / "moge-2-vits"
MODEL = "MoGe-2 ViT-S (microsoft/moge-2-vits-normal-onnx)"


def court_rulers(cam: Camera) -> list[tuple[str, np.ndarray, float]]:
    """(name, pixel ends (2, 2), metres) for every court line whose both ends project inside the image."""
    uv = cam.project(COURT_KEYPOINTS_WORLD)
    w, h = cam.image_size
    out = []
    for a, b in COURT_LINES:
        seg = uv[[a, b]]
        if not np.isfinite(seg).all() or (seg < 0).any() or (seg[:, 0] >= w).any() or (seg[:, 1] >= h).any():
            continue
        out.append((f"line_{a}_{b}", seg, float(np.linalg.norm(COURT_KEYPOINTS_WORLD[a] - COURT_KEYPOINTS_WORLD[b]))))
    return out


def court_grid(cam: Camera, nx: int = 7, ny: int = 13) -> np.ndarray:
    """Pixels of a grid over the court surface that fall inside the image."""
    gx, gy = np.meshgrid(np.linspace(0.3, COURT_WIDTH_M - 0.3, nx), np.linspace(0.3, COURT_LENGTH_M - 0.3, ny))
    uv = cam.ground_to_image(np.c_[gx.ravel(), gy.ravel()])
    w, h = cam.image_size
    ok = np.isfinite(uv).all(axis=1) & (uv[:, 0] >= 0) & (uv[:, 0] < w) & (uv[:, 1] >= 0) & (uv[:, 1] < h)
    return uv[ok]


def fit_plane(p: np.ndarray, drop: float = 0.2) -> tuple[np.ndarray, float] | None:
    """Unit normal n and offset d of n·x = d through points (n, 3); refit once without the worst `drop` share."""
    p = p[np.isfinite(p).all(axis=1)]
    for _ in range(2):
        if len(p) < 4:
            return None
        c = p.mean(axis=0)
        n = np.linalg.svd(p - c)[2][-1]
        r = np.abs((p - c) @ n)
        p = p[r <= np.quantile(r, 1.0 - drop)] if drop else p
    return n, float(n @ c)


def calibrated_pitch_deg(cam: Camera) -> float:
    """Angle between the optical axis and the court plane (degrees, positive looking down)."""
    axis = cam.R[2]  # camera z axis in world coordinates
    return float(np.degrees(np.arcsin(-axis[2] / np.linalg.norm(axis))))


def measure(rgb: np.ndarray, cam: Camera, model, cfg: Config) -> dict[str, Any]:
    from ..metric3d.depth import ruler_lengths

    dc = cfg.depth_check
    h, w = rgb.shape[:2]
    res = model(rgb)
    rulers = court_rulers(cam)
    if len(rulers) < 2:
        return {"ok": False, "reason": "fewer than 2 court lines in view"}
    y = ruler_lengths(res, np.array([s for _, s, _ in rulers]), (w, h))
    rs = [
        Ruler(n, float(v), "known", (L,), segment_px=float(np.linalg.norm(s[1] - s[0])))
        for (n, s, L), v in zip(rulers, y, strict=True)
        if np.isfinite(v) and v > 0
    ]
    if len(rs) < 2:
        return {"ok": False, "reason": "no valid depth on the court lines"}
    est = estimate_scale(rs)
    grid = res.point_at(court_grid(cam), (w, h))
    plane = fit_plane(grid)
    if plane is None:
        return {"ok": False, "reason": "no valid depth on the court surface"}
    n, d = plane
    height = float(est.scale * abs(d))  # camera centre is the origin of MoGe's camera frame
    pitch = float(np.degrees(np.arcsin(min(1.0, abs(n[2])))))  # optical axis (0, 0, 1) vs the plane
    focal = float(res.K[0, 0] * w / res.size[0])
    cal = {"camera_height_m": float(cam.center[2]), "focal_px": cam.focal, "pitch_deg": calibrated_pitch_deg(cam)}
    dep = {"camera_height_m": height, "focal_px": focal, "pitch_deg": pitch}
    off = {
        "camera_height_m": abs(np.log(height / cal["camera_height_m"])) > np.log1p(float(dc.height_warn_rel)),
        "focal_px": abs(np.log(focal / cal["focal_px"])) > np.log1p(float(dc.focal_warn_rel)),
        "pitch_deg": abs(pitch - cal["pitch_deg"]) > float(dc.pitch_warn_deg),
    }
    return {
        "ok": True,
        "method": "depth model + court-line rulers (MoGe-2, MAGE arXiv:2612.17342)",
        "model": MODEL,
        "depth_correction_s": round(float(est.scale), 4),
        "rel_std": round(est.rel_uncertainty, 4),
        "n_rulers": est.n_rulers,
        "outliers": est.outliers,
        "calibrated": {k: round(v, 3) for k, v in cal.items()},
        "depth": {k: round(v, 3) for k, v in dep.items()},
        "off": [k for k, v in off.items() if v],
        "consistent": not any(off.values()),
    }


def read_frame(video: str | Path, frame: int) -> np.ndarray | None:
    import cv2

    cap = cv2.VideoCapture(str(video))
    try:
        cap.set(cv2.CAP_PROP_POS_FRAMES, int(frame))
        ok, img = cap.read()
    finally:
        cap.release()
    return cv2.cvtColor(img, cv2.COLOR_BGR2RGB) if ok else None


def pick_frame(timeline) -> int | None:
    """A frame the main camera covers: the middle member of its segment, else the middle sample it maps (a single-frame
    or manual calibration), else the middle court sample."""
    cam = timeline.main_camera()
    for seg in timeline.segments:
        if seg.camera is cam and seg.members:
            return int(seg.members[len(seg.members) // 2].frame)
    for pool in ([s for s in timeline.samples if s.mapper is cam], [s for s in timeline.samples if s.court_ok]):
        if pool:
            return int(pool[len(pool) // 2].frame)
    return None


def depth_check(video: str | Path, cam: Camera | None, frame: int | None, cfg: Config, model=None) -> dict | None:
    """The audit block for `metrics["calibration"]["depth_check"]`; None when switched off."""
    dc = cfg.depth_check
    if not bool(dc.enabled):
        return None
    if not isinstance(cam, Camera) or frame is None:
        return {"ok": False, "reason": "no full camera calibration"}
    if model is None:
        try:
            from ..metric3d.depth import MoGeOnnx, fetch_moge

            model = MoGeOnnx(dc.model_path or fetch_moge(DEPTH_CACHE))
        except Exception as e:  # noqa: BLE001 — optional diagnostic: any failure becomes the reason
            return {"ok": False, "reason": f"depth model unavailable: {type(e).__name__}: {e}"}
    rgb = read_frame(video, frame)
    if rgb is None:
        return {"ok": False, "reason": f"cannot read frame {frame}"}
    out = measure(rgb, cam, model, cfg)
    out["frame"] = frame
    return out
