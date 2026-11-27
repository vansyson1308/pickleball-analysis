"""Body geometry from one fixed camera (SPEC 5.8): what the pose of a player says in metres.

One camera cannot see depth along its rays; what it can see, it sees here:
- `plane_heights`: a keypoint's height where its ray crosses the vertical plane through the player's foot point that faces
  the camera. Exact for a point at the foot's depth; a point a metre further away reads tan(depression) metres higher.
- `knee_deg`: the knee angle from those heights. Flexing the knee moves it forward, which the camera sees as height
  (behind the player) or as depth lost (in front of him); with equal thigh and shin and the hip over the ankle,
  rho = (z_knee - z_ankle) / (z_hip - z_ankle) = 1/2 + 1/2 tan(b) tan(depression) * away, and the knee = 180 - 2 b.
  A trunk's lean towards the net is not observable from behind (its image length hardly changes between 0 and 2 x the
  depression), so no check reads it.
- `wrist_ground`: a wrist's ground point at a given height (the ball's fitted height at contact: an assumption, the
  hand holds the paddle at the ball), as `pose.ankle_height_m` for ankles.
- `facing_sign`: whether the torso faces the net, from the order of the shoulders in the image.
"""

from __future__ import annotations

import numpy as np

from ..geometry import NET_Y_M

HIP, KNEE, ANKLE = (11, 12), (13, 14), (15, 16)  # COCO-17 (left, right)
SHOULDER, WRIST = (5, 6), (9, 10)
SHOULDER_Z_M, SHOULDER_HALF_M = 1.4, 0.2  # a standing player's shoulders for the facing test: height, half spread


def net_facing(y: float) -> np.ndarray:
    """Unit ground direction from a player at court Y towards the net."""
    return np.array([0.0, 1.0 if y < NET_Y_M else -1.0])


def plane_heights(cam, uv: np.ndarray, foot_xy: np.ndarray) -> np.ndarray:
    """Heights (m) of pixels `uv` (n, 2) on the vertical plane through `foot_xy` that faces the camera."""
    c, rays = cam.ray(np.asarray(uv, float).reshape(-1, 2))
    n = np.asarray(foot_xy, float) - c[:2]
    n = n / np.linalg.norm(n)
    with np.errstate(divide="ignore", invalid="ignore"):
        s = float(n @ (np.asarray(foot_xy, float) - c[:2])) / (rays[:, :2] @ n)
    return np.where(s > 0, c[2] + s * rays[:, 2], np.nan)


def view(cam, foot_xy: np.ndarray, facing: np.ndarray) -> tuple[float, float]:
    """(tan of the depression at which the camera sees the foot point, cosine between the player's facing and the
    camera's horizontal view direction: +1 = the camera behind him, -1 = in front)."""
    c = cam.center
    h = np.asarray(foot_xy, float) - c[:2]
    dist = float(np.linalg.norm(h))
    return float(c[2]) / dist, float(np.asarray(facing, float) @ (h / dist))


def knee_deg(rho: float, tan_dep: float, away: float, signed: bool = False) -> float:
    """Knee angle (deg, 180 = straight) of a leg whose height ratio is `rho`, its knee seen at depression tan `tan_dep`;
    `signed` keeps a reading past straight (> 180: hyperextended, which a knee hardly does) instead of 180."""
    k = tan_dep * away
    if not np.isfinite(rho) or abs(k) < 1e-6:
        return float("nan")
    x = (2.0 * rho - 1.0) / k
    return float(180.0 - 2.0 * np.degrees(np.arctan(x if signed else max(x, 0.0))))


def knee_frame(cam, kp: np.ndarray, ankle_z: float, min_conf: float, signed: bool = False, turn: float = 1.0) -> float:
    """One frame's knee angle (`knee_deg`): the hip, knee and ankle midpoints of the legs whose three keypoints are
    confident (each hip sits inside its ankle; seen obliquely that inset turns into depth, which cancels between two
    legs and stays in one), measured on the plane through the ankles' ground point (their ray met at `ankle_z`,
    `pose.ankle_height_m`). It assumes the knee flexes towards the player's facing, the net, with the hip over the
    ankle (hips sitting back read more flexion); `turn` (cos of the torso's yaw from the net, `facing_ratio`) scales the
    share of that flexion the camera sees in depth."""
    legs = [s for s in (0, 1) if (kp[[HIP[s], KNEE[s], ANKLE[s]], 2] >= min_conf).all()]
    if not legs:
        return float("nan")
    hip, knee, ankle = (kp[[j[s] for s in legs], :2].mean(axis=0) for j in (HIP, KNEE, ANKLE))
    foot = cam.image_to_plane(ankle.reshape(1, 2), ankle_z)[0]
    if not np.isfinite(foot).all():
        return float("nan")
    zh, zk = plane_heights(cam, np.array([hip, knee]), foot)
    if not zh - ankle_z > 0.2:
        return float("nan")
    c = cam.center
    _, away = view(cam, foot, net_facing(foot[1]))
    tan_dep = (c[2] - zk) / float(np.linalg.norm(foot - c[:2]))
    return knee_deg((zk - ankle_z) / (zh - ankle_z), tan_dep, away * turn, signed)


def wrist_ground(cam, uv: np.ndarray, z: float) -> np.ndarray:
    """Ground point (x, y) under a wrist at pixel `uv` taken to be at height `z` (m)."""
    return cam.image_to_plane(np.asarray(uv, float).reshape(1, 2), float(z))[0]


def facing_ratio(cam, kp: np.ndarray, foot_xy: np.ndarray, facing: np.ndarray, min_conf: float) -> float:
    """The shoulders' image spread over that of a torso facing `facing` with shoulders SHOULDER_HALF_M apart each side:
    about the cosine of the torso's yaw from `facing` (negative: reversed, the torso faces away); NaN when either
    shoulder is unsure."""
    if (kp[list(SHOULDER), 2] < min_conf).any():
        return float("nan")
    f = np.asarray(facing, float)
    right = np.array([f[1], -f[0]])  # a player's right, facing f (z up)
    ends = [np.r_[np.asarray(foot_xy, float) + s * SHOULDER_HALF_M * right, SHOULDER_Z_M] for s in (-1.0, 1.0)]
    expect = float(np.diff(cam.project(np.array(ends))[:, 0])[0])
    seen = float(kp[SHOULDER[1], 0] - kp[SHOULDER[0], 0])
    return seen / expect if np.isfinite(expect) and abs(expect) > 1e-6 else float("nan")


def facing_sign(cam, kp: np.ndarray, foot_xy: np.ndarray, facing: np.ndarray, min_conf: float) -> float:
    """+1 when the shoulders' image order is that of a torso facing `facing`, -1 when reversed, NaN when either
    shoulder is unsure or the torso is side-on (shoulders less than a quarter of their expected spread apart)."""
    ratio = facing_ratio(cam, kp, foot_xy, facing, min_conf)
    return float(np.sign(ratio)) if abs(ratio) >= 0.25 else float("nan")


__all__ = ["facing_ratio", "facing_sign", "knee_deg", "knee_frame", "net_facing", "plane_heights", "view",
           "wrist_ground"]  # fmt: skip
