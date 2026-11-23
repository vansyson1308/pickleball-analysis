"""Pinhole camera in the SPEC §3 world frame (metres, Z up).

Convention: x_cam = R @ X_world + t; pixel = K @ distort(x_cam / z_cam). Camera axes x right, y down, z forward.
Square pixels, zero skew, optional single radial term k1 (normalised coordinates).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import numpy as np

from ..geometry import COURT_KEYPOINTS_WORLD
from .labels import LABEL_PERMS


@dataclass
class Camera:
    K: np.ndarray  # (3, 3)
    R: np.ndarray  # (3, 3) world -> camera rotation
    t: np.ndarray  # (3,)
    image_size: tuple[int, int] = (0, 0)
    k1: float = 0.0
    kp_conf: float = 0.5  # keypoint confidence threshold used by `reprojection_error`
    label_mode: str = "none"  # majority label correction applied to the calibration keypoints
    info: dict[str, Any] = field(default_factory=dict)  # fit diagnostics (n_frames, n_obs, rms_px, ...)

    def __post_init__(self) -> None:
        self.K = np.asarray(self.K, dtype=np.float64).reshape(3, 3)
        self.R = np.asarray(self.R, dtype=np.float64).reshape(3, 3)
        self.t = np.asarray(self.t, dtype=np.float64).reshape(3)
        self.k1 = float(self.k1)

    # ----------------------------------------------------------------- basic properties
    @property
    def focal(self) -> float:
        return float(self.K[0, 0])

    @property
    def center(self) -> np.ndarray:
        """Camera centre in world coordinates (m)."""
        return -self.R.T @ self.t

    @property
    def rvec(self) -> np.ndarray:
        import cv2

        return cv2.Rodrigues(self.R)[0].reshape(3)

    # ----------------------------------------------------------------- projection
    def project(self, xyz: np.ndarray) -> np.ndarray:
        """World points (N, 3) -> pixels (N, 2). Points at or behind the camera plane give NaN."""
        xyz = np.asarray(xyz, dtype=np.float64).reshape(-1, 3)
        pc = xyz @ self.R.T + self.t
        z = pc[:, 2]
        with np.errstate(divide="ignore", invalid="ignore"):
            xn = pc[:, :2] / z[:, None]
        if self.k1:
            xn = xn * (1.0 + self.k1 * np.sum(xn * xn, axis=1, keepdims=True))
        uv = xn * self.focal + self.K[:2, 2]
        uv[~(z > 1e-9)] = np.nan
        return uv

    def ground_to_image(self, xy: np.ndarray) -> np.ndarray:
        xy = np.asarray(xy, dtype=np.float64).reshape(-1, 2)
        return self.project(np.hstack([xy, np.zeros((len(xy), 1))]))

    def _normalised(self, uv: np.ndarray) -> np.ndarray:
        uv = np.asarray(uv, dtype=np.float64).reshape(-1, 2)
        xd = (uv - self.K[:2, 2]) / self.focal
        if not self.k1:
            return xd
        xn = xd.copy()  # fixed-point inversion of x_d = x_n (1 + k1 r^2)
        for _ in range(20):
            xn = xd / (1.0 + self.k1 * np.sum(xn * xn, axis=1, keepdims=True))
        return xn

    def ray(self, uv: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        """Viewing rays: (origin (3,) = camera centre, unit directions (N, 3)) in world coordinates."""
        xn = self._normalised(uv)
        d_cam = np.hstack([xn, np.ones((len(xn), 1))])
        d = d_cam @ self.R  # R^T applied to each row
        d /= np.linalg.norm(d, axis=1, keepdims=True)
        return self.center, d

    def image_to_ground(self, uv: np.ndarray) -> np.ndarray:
        """Intersect pixel rays with the ground plane z = 0 -> (N, 2) world XY. NaN where the ray misses it.

        Valid only for points that are on the ground (feet, bounces); never for an airborne ball."""
        return self.image_to_plane(uv, 0.0)

    def image_to_plane(self, uv: np.ndarray, z: float) -> np.ndarray:
        """Intersect pixel rays with the horizontal plane at height z -> (N, 2) world XY (the ground point under a
        body point known to be at that height, e.g. an ankle). NaN where the ray misses it."""
        c, d = self.ray(uv)
        with np.errstate(divide="ignore", invalid="ignore"):
            s = (z - c[2]) / d[:, 2]
        out = c[None, :2] + s[:, None] * d[:, :2]
        out[~(s > 0) | ~np.isfinite(s)] = np.nan
        return out

    # ----------------------------------------------------------------- diagnostics
    def kp_errors(self, kps: np.ndarray, conf_threshold: float | None = None) -> np.ndarray:
        """Per-keypoint reprojection error (14,) in px for the labels as given; NaN below the conf threshold."""
        kps = np.asarray(kps, dtype=np.float64).reshape(14, 3)
        thr = self.kp_conf if conf_threshold is None else float(conf_threshold)
        proj = self.project(COURT_KEYPOINTS_WORLD)
        err = np.linalg.norm(proj - kps[:, :2], axis=1)
        err[~(kps[:, 2] >= thr) | ~np.isfinite(err)] = np.nan
        return err

    def reprojection_error(
        self, kps: np.ndarray, conf_threshold: float | None = None, fix_labels: bool = True
    ) -> float:
        """Mean px error over keypoints with conf >= threshold (NaN if none).

        With `fix_labels` (default) the keypoint labels are read under the court symmetry (identity, left/right,
        near/far, both) that fits this camera best, so a detector with mirrored labels is scored on geometry, not
        on its label convention (SPEC §3 / AC-1.2)."""
        kps = np.asarray(kps, dtype=np.float64).reshape(14, 3)
        perms = LABEL_PERMS.values() if fix_labels else [LABEL_PERMS["none"]]
        best = np.nan
        for perm in perms:
            err = self.kp_errors(kps[perm], conf_threshold)
            if np.isfinite(err).any():
                m = float(np.nanmean(err))
                if not np.isfinite(best) or m < best:
                    best = m
        return best

    def reprojection_error_points(self, points: list[dict[str, Any]]) -> float:
        """Mean px residual over calibration points ({"name","u","v"} or {"X","Y","Z","u","v"})."""
        from .manual import parse_points

        _, world, image = parse_points(points)
        if not len(world):
            return float("nan")
        return float(np.nanmean(np.linalg.norm(self.project(world) - image, axis=1)))

    def to_dict(self) -> dict[str, Any]:
        return {
            "K": self.K.tolist(),
            "R": self.R.tolist(),
            "t": self.t.tolist(),
            "k1": self.k1,
            "image_size": [int(self.image_size[0]), int(self.image_size[1])],
            "focal_px": self.focal,
            "center_m": self.center.tolist(),
            "label_mode": self.label_mode,
            "info": dict(self.info),
        }

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> Camera:
        return cls(
            K=np.asarray(d["K"]),
            R=np.asarray(d["R"]),
            t=np.asarray(d["t"]),
            image_size=tuple(d.get("image_size", (0, 0))),  # type: ignore[arg-type]
            k1=float(d.get("k1", 0.0)),
            label_mode=str(d.get("label_mode", "none")),
            info=dict(d.get("info", {})),
        )
