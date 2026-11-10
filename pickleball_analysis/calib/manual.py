"""Manual (one-time) calibration of a fixed camera from hand-picked image points (`pba calibrate`).

Points are dicts {"name": str, "u": px, "v": px} with a name from `geometry.CALIB_POINTS_WORLD` (14 court keypoints,
net/post tops, post bases), or {"X", "Y", "Z", "u", "v"} for any other known world point (SPEC §3 frame, metres).

Solve: focal from candidates (Zhang on the ground points when >= 4 of them, plus a log grid) -> PnP (SQPnP) ->
Huber LM over f, R, t. Refine the principal point with enough non-planar points, or when a centred fit
cannot explain the clicks and two off-ground points constrain the crop. Refuse unexplained clicks.

`calib.json` = {"image_size": [w, h], "points": [...], "camera": {"K", "R", "t", "dist"}} (+ "summary").
"""

from __future__ import annotations

import json
import logging
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import numpy as np

from ..config import Config, ensure_config
from ..geometry import CALIB_POINTS_WORLD
from .camera import Camera
from .solve import CalibrationError, focal_from_homography, intrinsics, refine

log = logging.getLogger(__name__)

CALIB_FILE_VERSION = 1


def parse_points(points: Sequence[Mapping[str, Any]]) -> tuple[list[str], np.ndarray, np.ndarray]:
    """-> (names, world (N, 3), image (N, 2)). Raises ValueError on unknown names / missing fields."""
    names: list[str] = []
    world: list[tuple[float, float, float]] = []
    image: list[tuple[float, float]] = []
    for i, p in enumerate(points):
        if "u" not in p or "v" not in p:
            raise ValueError(f"point {i}: needs 'u' and 'v' (pixels)")
        if p.get("name") is not None and str(p["name"]) in CALIB_POINTS_WORLD:
            name = str(p["name"])
            xyz = CALIB_POINTS_WORLD[name]
        elif all(k in p for k in ("X", "Y", "Z")):
            xyz = (float(p["X"]), float(p["Y"]), float(p["Z"]))
            name = str(p.get("name") or p.get("label") or f"point_{i}")
        else:
            known = ", ".join(CALIB_POINTS_WORLD)
            raise ValueError(f"point {i}: unknown name {p.get('name')!r} and no X/Y/Z (known names: {known})")
        names.append(name)
        world.append(xyz)
        image.append((float(p["u"]), float(p["v"])))
    return names, np.asarray(world, dtype=np.float64).reshape(-1, 3), np.asarray(image, dtype=np.float64).reshape(-1, 2)


def point_geometry(world: np.ndarray) -> tuple[float, float]:
    """(planarity, linearity): singular-value ratios s3/s1 and s2/s1 of the centred world points."""
    if len(world) < 2:
        return 0.0, 0.0
    s = np.linalg.svd(world - world.mean(axis=0), compute_uv=False)
    s = np.r_[s, np.zeros(3 - len(s))]
    if s[0] <= 0:
        return 0.0, 0.0
    return float(s[2] / s[0]), float(s[1] / s[0])


def _pnp(world: np.ndarray, image: np.ndarray, K: np.ndarray) -> tuple[np.ndarray, np.ndarray] | None:
    import cv2

    for flag in (cv2.SOLVEPNP_SQPNP, cv2.SOLVEPNP_ITERATIVE):
        try:
            ok, rvec, tvec = cv2.solvePnP(world, image, K, None, flags=flag)
        except cv2.error:
            continue
        if ok and np.isfinite(rvec).all() and np.isfinite(tvec).all():
            return rvec.reshape(3), tvec.reshape(3)
    return None


def _focal_candidates(world: np.ndarray, image: np.ndarray, size: tuple[int, int], lo: float, hi: float) -> list[float]:
    import cv2

    out: list[float] = []
    ground = np.abs(world[:, 2]) < 1e-9
    if int(ground.sum()) >= 4 and point_geometry(world[ground])[1] > 1e-3:
        H, _ = cv2.findHomography(world[ground, :2], image[ground], 0)
        if H is not None and np.isfinite(H).all():
            f = focal_from_homography(H, size)
            if f is not None and lo <= f <= hi:
                out.append(f)
    out += [float(f) for f in np.geomspace(lo, hi, 13)]
    return out


def calibrate_from_points(
    points: Sequence[Mapping[str, Any]],
    image_size: tuple[int, int],
    config: Config | Mapping[str, Any] | None = None,
) -> Camera:
    """Calibrate a static camera from >= 4 named/explicit world points clicked in one image.

    Per-point residuals are in `camera.info["points"]`; warnings (coplanar & near-collinear points, large
    residuals) in `camera.info["warnings"]`."""
    cfg = ensure_config(config)
    cb = cfg.calib
    size = (int(image_size[0]), int(image_size[1]))
    names, world, image = parse_points(points)
    if len(names) < 4:
        raise CalibrationError(f"need at least 4 points, got {len(names)}")
    planarity, linearity = point_geometry(world)
    if linearity < 1e-3:
        raise CalibrationError("all points are collinear: add a point off that line")
    # An above-ground camera looking at the court has a negative oriented
    # ground-to-image Jacobian. A reflection cannot be rescued by a pinhole fit.
    ground = world[:, 2] == 0
    if ground.sum() >= 4 and point_geometry(world[ground])[1] > 1e-3:
        import cv2

        H, _ = cv2.findHomography(world[ground, :2], image[ground], 0)
        if H is not None:
            denominator = H[2] @ np.r_[world[ground, :2].mean(axis=0), 1.0]
            if denominator != 0 and np.linalg.det(H) / denominator**3 > 0:
                raise CalibrationError("mirrored court assignment: check left/right names and the chosen near baseline")
    warnings: list[str] = []
    coplanar = planarity < 1e-3
    if coplanar and linearity < float(cb.manual_collinear_warn):
        warnings.append(
            f"points are coplanar and nearly collinear (spread ratio {linearity:.3f}): focal/pose poorly constrained; "
            "add points across the court and net/post tops"
        )
    elif coplanar:
        warnings.append(
            "all points on one plane: adding net_top_*/post_top_* points (off the ground plane) improves the focal estimate"
        )
    refine_pp = bool(cb.manual_refine_pp) and not coplanar and len(names) >= int(cb.manual_pp_min_points)
    best = _fit_points(world, image, size, cfg, refine_pp)
    if (
        not refine_pp
        and bool(cb.manual_refine_pp)
        and not coplanar
        and np.count_nonzero(~ground) >= 2
        and (best is None or np.mean(best[0].errors) > float(cb.huber_px))
    ):
        free = _fit_points(world, image, size, cfg, True)
        if free is not None and (best is None or free[0].cost < best[0].cost):
            best, refine_pp = free, True
    if best is None:
        raise CalibrationError("no physically valid camera fits these points (check names and clicks)")
    _, cam = best
    cam.info = {
        "method": "manual_points",
        "n_points": len(names),
        "coplanar": bool(coplanar),
        "refined_principal_point": bool(refine_pp),
        "warnings": warnings,
        "points": [
            {"name": n, "u": float(uv[0]), "v": float(uv[1]), "X": float(x[0]), "Y": float(x[1]), "Z": float(x[2])}
            for n, uv, x in zip(names, image, world, strict=True)
        ],
    }
    validate_manual_camera(cam, cfg)
    for w in cam.info["warnings"]:
        log.warning("manual calibration: %s", w)
    return cam


def _fit_points(
    world: np.ndarray, image: np.ndarray, size: tuple[int, int], cfg: Config, refine_pp: bool
) -> tuple[Any, Camera] | None:
    cb = cfg.calib
    sigma = float(cb.manual_pp_sigma_frac) * max(size) if refine_pp else None
    span = float(max(size))
    lo, hi = float(cb.min_focal_frac) * span, float(cb.max_focal_frac) * span
    best = None
    for f0 in _focal_candidates(world, image, size, max(lo, 0.25 * span), min(hi, 6.0 * span)):
        pose = _pnp(world, image, intrinsics(f0, size))
        if pose is None:
            continue
        fit = refine(world, image, f0, pose[0], pose[1], size, False, 0.0, int(cb.max_iter), float(cb.huber_px), sigma)
        cam = _camera(fit, size, cfg)
        depth = (world @ cam.R.T + cam.t)[:, 2]
        if not (cam.center[2] > 0 and np.all(depth > 0) and lo <= fit.f <= hi):
            continue
        if best is None or fit.cost < best[0].cost:
            best = (fit, cam)
    return best


def validate_manual_camera(camera: Camera, config: Config | Mapping[str, Any] | None = None) -> Camera:
    """Recompute diagnostics from the actual camera, including loaded files with stale summaries."""
    points = camera.info.get("points", [])
    if not points:
        return camera
    names, world, image = parse_points(points)
    res = np.linalg.norm(camera.project(world) - image, axis=1)
    worst = int(np.argmax(res))
    cb = ensure_config(config).calib
    limit = float(cb.manual_max_mean_px)
    if not np.isfinite(res).all() or np.mean(res) > limit:
        raise CalibrationError(
            f"manual camera residual mean {np.mean(res):.2f} px exceeds {limit:g} px; "
            f"worst point {names[worst]!r}: {res[worst]:.2f} px. Check its name/click and add spread-out points."
        )
    warnings = [w for w in camera.info.get("warnings", []) if not w.startswith("point ")]
    if res[worst] > float(cb.manual_point_warn_px):
        warnings.append(f"point {names[worst]!r} residual {res[worst]:.1f} px: re-click it or check its name")
    camera.info.update(
        mean_err_px=float(np.mean(res)),
        max_err_px=float(np.max(res)),
        points=[{**p, "residual_px": float(r)} for p, r in zip(points, res, strict=True)],
        warnings=warnings,
    )
    return camera


def _camera(fit: Any, size: tuple[int, int], cfg: Config) -> Camera:
    import cv2

    K = intrinsics(fit.f, size)
    if fit.pp is not None:
        K[0, 2], K[1, 2] = fit.pp
    return Camera(
        K=K,
        R=cv2.Rodrigues(fit.rvec)[0],
        t=fit.tvec,
        image_size=size,
        k1=fit.k1,
        kp_conf=float(cfg.court.kp_conf),
        label_mode="none",
    )


# --------------------------------------------------------------------------------------------- calib.json
def save_camera(camera: Camera, path: str | Path, points: Sequence[Mapping[str, Any]] | None = None) -> Path:
    """Write calib.json. `points` default to the camera's own (with residuals)."""
    pts = list(points) if points is not None else list(camera.info.get("points", []))
    doc = {
        "version": CALIB_FILE_VERSION,
        "image_size": [int(camera.image_size[0]), int(camera.image_size[1])],
        "points": pts,
        "camera": {
            "K": camera.K.tolist(),
            "R": camera.R.tolist(),
            "t": camera.t.tolist(),
            "dist": [camera.k1, 0.0, 0.0, 0.0, 0.0],
        },
        "summary": {
            "focal_px": camera.focal,
            "center_m": camera.center.tolist(),
            "mean_err_px": camera.info.get("mean_err_px"),
            "max_err_px": camera.info.get("max_err_px"),
            "warnings": camera.info.get("warnings", []),
        },
    }
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(doc, indent=2), encoding="utf-8")
    return out


def load_camera(path: str | Path, config: Config | Mapping[str, Any] | None = None) -> Camera:
    """Read calib.json. If it has points but no camera (hand-written file), solve from the points."""
    doc = json.loads(Path(path).read_text(encoding="utf-8"))
    size = (int(doc["image_size"][0]), int(doc["image_size"][1]))
    cam_d = doc.get("camera")
    if not cam_d:
        return calibrate_from_points(doc.get("points", []), size, config)
    dist = [float(v) for v in (cam_d.get("dist") or [0.0])]
    if any(abs(v) > 0 for v in dist[1:]):
        log.warning("calib.json: only k1 of 'dist' is used; other distortion terms ignored")
    cam = Camera(
        K=np.asarray(cam_d["K"], dtype=np.float64),
        R=np.asarray(cam_d["R"], dtype=np.float64),
        t=np.asarray(cam_d["t"], dtype=np.float64),
        image_size=size,
        k1=dist[0] if dist else 0.0,
        kp_conf=float(ensure_config(config).court.kp_conf),
    )
    pts = doc.get("points") or []
    cam.info = {"method": "manual_file", "points": pts, **(doc.get("summary") or {})}
    return validate_manual_camera(cam, config)


def scale_camera(camera: Camera, image_size: tuple[int, int]) -> Camera:
    """The same camera for a different video resolution with the same aspect ratio (K scaled)."""
    w0, h0 = camera.image_size
    w1, h1 = int(image_size[0]), int(image_size[1])
    if (w0, h0) == (w1, h1):
        return camera
    sx, sy = w1 / float(w0), h1 / float(h0)
    if abs(sx - sy) > 0.01 * max(sx, sy):
        raise CalibrationError(f"calibration image size {w0}x{h0} has a different aspect ratio than {w1}x{h1}")
    K = camera.K.copy()
    K[0, :] *= sx
    K[1, :] *= sx
    return Camera(
        K=K,
        R=camera.R,
        t=camera.t,
        image_size=(w1, h1),
        k1=camera.k1,
        kp_conf=camera.kp_conf,
        label_mode=camera.label_mode,
        info={
            **camera.info,
            "scaled_from": [w0, h0],
            "points": [{**p, "u": p["u"] * sx, "v": p["v"] * sy} for p in camera.info.get("points", [])],
        },
    )
