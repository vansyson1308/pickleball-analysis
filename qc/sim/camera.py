"""Fixed-camera generator and pinhole projection (independent implementation).

Conventions: x_cam = R @ X_world + t; pixel = K @ x_cam / z_cam. Camera axes: x right, y down,
z forward (optical axis). Square pixels, principal point at the image centre, no distortion.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from .court import CENTER_X, COURT_KPS_WORLD, MIRROR_PERMS, NET_Y

IMAGE_SIZE = (1920, 1080)

# AC-1.1 pose ranges.
HEIGHT_RANGE = (2.5, 6.0)
BACK_RANGE = (0.0, 8.0)
LATERAL_RANGE = (-2.0, 2.0)
HFOV_RANGE = (50.0, 100.0)


@dataclass
class SimCamera:
    K: np.ndarray
    R: np.ndarray
    t: np.ndarray
    image_size: tuple = IMAGE_SIZE
    params: dict = field(default_factory=dict)

    @property
    def focal(self) -> float:
        return float(self.K[0, 0])

    @property
    def center(self) -> np.ndarray:
        """Camera centre in world coordinates."""
        return -self.R.T @ self.t

    def project(self, xyz) -> np.ndarray:
        return project(self.K, self.R, self.t, xyz)

    def depth(self, xyz) -> np.ndarray:
        xyz = np.atleast_2d(np.asarray(xyz, dtype=float))
        return (xyz @ self.R.T + self.t)[:, 2]

    def ground_from_pixel(self, uv) -> np.ndarray:
        """Intersect pixel rays with z = 0 (QC reference; used by sanity tests)."""
        uv = np.atleast_2d(np.asarray(uv, dtype=float))
        Kinv = np.linalg.inv(self.K)
        rays_cam = np.c_[uv, np.ones(len(uv))] @ Kinv.T
        rays_w = rays_cam @ self.R  # R^T applied to each row
        C = self.center
        s = -C[2] / rays_w[:, 2]
        return C[None, :2] + s[:, None] * rays_w[:, :2]

    def in_image(self, uv, margin: float = 0.0) -> np.ndarray:
        uv = np.atleast_2d(uv)
        W, H = self.image_size
        return (uv[:, 0] >= margin) & (uv[:, 0] <= W - 1 - margin) & (uv[:, 1] >= margin) & (uv[:, 1] <= H - 1 - margin)

    def to_dict(self) -> dict:
        return {
            "K": self.K.tolist(),
            "R": self.R.tolist(),
            "t": self.t.tolist(),
            "image_size": list(self.image_size),
            "params": dict(self.params),
        }


def project(K, R, t, xyz) -> np.ndarray:
    """Project world points (N,3) to pixels (N,2). Points behind the camera give NaN."""
    xyz = np.atleast_2d(np.asarray(xyz, dtype=float))
    pc = xyz @ np.asarray(R, dtype=float).T + np.asarray(t, dtype=float).reshape(1, 3)
    z = pc[:, 2]
    with np.errstate(divide="ignore", invalid="ignore"):
        uvw = pc @ np.asarray(K, dtype=float).T
        uv = uvw[:, :2] / uvw[:, 2:3]
    uv[z <= 1e-9] = np.nan
    return uv


def look_at(C, target) -> tuple:
    """Rotation R and translation t for a camera at C looking at target with no roll."""
    C = np.asarray(C, dtype=float)
    fwd = np.asarray(target, dtype=float) - C
    fwd /= np.linalg.norm(fwd)
    up = np.array([0.0, 0.0, 1.0])
    right = np.cross(fwd, up)
    right /= np.linalg.norm(right)
    down = np.cross(fwd, right)
    R = np.vstack([right, down, fwd])
    t = -R @ C
    return R, t


def intrinsics(hfov_deg: float, image_size=IMAGE_SIZE) -> np.ndarray:
    W, H = image_size
    f = (W / 2.0) / np.tan(np.radians(hfov_deg) / 2.0)
    return np.array([[f, 0.0, W / 2.0], [0.0, f, H / 2.0], [0.0, 0.0, 1.0]])


def make_camera(height=4.5, back=4.0, lateral=0.0, hfov=70.0, image_size=IMAGE_SIZE, target=None) -> SimCamera:
    """Camera `back` metres behind the NEAR baseline (Y = -back), X = centre + lateral, Z = height,
    looking at the court centre (CENTER_X, NET_Y, 0) unless `target` is given."""
    C = np.array([CENTER_X + lateral, -back, height])
    tgt = np.array([CENTER_X, NET_Y, 0.0]) if target is None else np.asarray(target, dtype=float)
    R, t = look_at(C, tgt)
    K = intrinsics(hfov, image_size)
    return SimCamera(
        K=K,
        R=R,
        t=t,
        image_size=tuple(image_size),
        params={"height": height, "back": back, "lateral": lateral, "hfov": hfov},
    )


def kps_visible(cam: SimCamera, margin: float = 10.0) -> np.ndarray:
    uv = cam.project(COURT_KPS_WORLD)
    ok = np.isfinite(uv).all(axis=1) & cam.in_image(np.nan_to_num(uv, nan=-1e9), margin)
    return ok


def random_camera(rng, image_size=IMAGE_SIZE, require_all_kps: bool = True, max_tries: int = 1000) -> SimCamera:
    """Random fixed camera within the AC-1.1 ranges.

    `rng` may be an int seed or a numpy Generator. With `require_all_kps` (default) poses are
    rejection-sampled until all 14 court keypoints are inside the image (10 px margin): the club
    camera guide (docs/CAMERA_SETUP.md) requires all 4 corners visible, and a calibration test on
    keypoints outside the frame would not be meaningful.
    """
    rng = np.random.default_rng(rng) if not isinstance(rng, np.random.Generator) else rng
    for _ in range(max_tries):
        cam = make_camera(
            height=float(rng.uniform(*HEIGHT_RANGE)),
            back=float(rng.uniform(*BACK_RANGE)),
            lateral=float(rng.uniform(*LATERAL_RANGE)),
            hfov=float(rng.uniform(*HFOV_RANGE)),
            image_size=image_size,
        )
        if not require_all_kps or kps_visible(cam).all():
            return cam
    raise RuntimeError("could not sample a camera with all keypoints visible")


def random_cameras(n: int, seed: int = 0, **kw) -> list:
    rng = np.random.default_rng(seed)
    return [random_camera(rng, **kw) for _ in range(n)]


def court_kps_px(cam: SimCamera, rng=None, sigma: float = 1.5, conf: float = 0.9) -> np.ndarray:
    """(14,3) array u, v, conf for the camera, Gaussian pixel noise sigma. Off-image kps get conf 0."""
    uv = cam.project(COURT_KPS_WORLD)
    if rng is not None and sigma > 0:
        uv = uv + rng.normal(0.0, sigma, uv.shape)
    vis = kps_visible(cam, margin=0.0)
    c = np.where(vis, conf, 0.0)
    return np.c_[uv, c]


def mirror_kps(kps: np.ndarray, mode: str) -> np.ndarray:
    """Relabel a (14,3) / (N,14,3) kp array as a detector with mirrored labels would output it.

    out[..., i, :] = kps[..., perm[i], :] — label i carries the pixel of true point perm[i].
    """
    perm = MIRROR_PERMS[mode]
    return np.asarray(kps)[..., perm, :]


def kps_sequence(cam: SimCamera, n_frames: int, seed: int = 0, sigma: float = 1.5, conf: float = 0.9) -> list:
    rng = np.random.default_rng(seed)
    return [court_kps_px(cam, rng, sigma, conf) for _ in range(n_frames)]


def sample_points_3d(n: int = 200, seed: int = 0) -> np.ndarray:
    """Random 3-D points over the court volume (z up to 3 m) for reprojection tests (AC-1.1)."""
    rng = np.random.default_rng(seed)
    from .court import COURT_L, COURT_W

    return np.c_[rng.uniform(0, COURT_W, n), rng.uniform(0, COURT_L, n), rng.uniform(0, 3.0, n)]
