"""Body geometry from one fixed camera (SPEC 5.8): what the pose of a player says in metres.

One camera cannot see depth along its rays; what it can see, it sees here:
- `plane_heights`: a keypoint's height where its ray crosses the vertical plane through the player's foot point that faces
  the camera. Exact for a point at the foot's depth; a point a metre further away reads tan(depression) metres higher.
- `knee_deg`: the knee angle from those heights. Flexing the knee moves it forward, which the camera sees as height
  (behind the player) or as depth lost (in front of him); with the hip over the ankle,
  rho = (z_knee - z_ankle) / (z_hip - z_ankle) = rho0 + 1/2 tan(b) tan(depression) * away, and the knee = 180 - 2 b,
  rho0 being the player's own straight-leg ratio (`Build`). A trunk's lean towards the net is not observable from behind
  (its image length hardly changes between 0 and 2 x the depression), so no check reads it.
- `wrist_ground`: a wrist's ground point at a given height (the ball's fitted height at contact: an assumption, the
  hand holds the paddle at the ball), as `pose.ankle_height_m` for ankles.
- `facing_ratio` / `facing_sign`: how far, and whether, the torso faces the net, from the shoulders' image spread and
  order against the player's own shoulder width.
- `build`: a player's own proportions (SPEC v2.16, F-v2-65), read from his frames: the shoulders' half-width (the
  upper quartile of his net-facing frames' spread, near half first: a turned torso reads narrower), the legs'
  straight-height ratio and length (medians over his longest legs, BUILD_TOP of his near-half frames facing the net). Low cameras
  see a knee's flexion as a few hundredths of this ratio, so a keypoint model's own leg proportions decide the reading;
  the leg's hip-to-ankle length is the reading's check (`leg_span`: a knee angle shortens it by as much), and the
  scatter of his straight legs read as a knee is read bounds its error (`ratio_band`, M6 round 3, SPEC v2.17; not the
  hips sitting back in a lunge, Question 64).
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from ..geometry import NET_Y_M

HIP, KNEE, ANKLE = (11, 12), (13, 14), (15, 16)  # COCO-17 (left, right)
SHOULDER, WRIST = (5, 6), (9, 10)
SHOULDER_Z_M = 1.4  # a standing player's shoulders for the facing test: their height (m)
# `build`: the spread's quantile (a quarter of the facing frames turned more than a third of the way, M6 round 2 on
# D-PUB: 0.20-0.23 m; on QC's scenes 0.199-0.204 m against its 0.2), the longest legs' share (QC's scenes: >= 0.79 of
# them truly at 172-178 deg) and the frames each reading needs
BUILD_HALF_Q, BUILD_TOP, BUILD_MIN = 0.75, 0.05, 10


@dataclass(frozen=True)
class Build:
    """A player's proportions from his own frames: the shoulders' half-width (m), the legs' straight-height ratio and
    hip-to-ankle length (m), with the number of frames each was read from (NaN / 0 when too few), and the spread of
    that ratio read over windows as a knee is read (`leg_ratio_sd`)."""

    shoulder_half_m: float
    shoulder_frames: int
    leg_ratio: float
    leg_frames: int
    leg_length_m: float = float("nan")
    leg_ratio_sd: float = float("nan")


def net_facing(y: float) -> np.ndarray:
    """Unit ground direction from a player at court Y towards the net."""
    return np.array([0.0, 1.0 if y < NET_Y_M else -1.0])


def plane_points(cam, uv: np.ndarray, foot_xy: np.ndarray) -> np.ndarray:
    """(across, height) in metres of pixels `uv` (n, 2) on the vertical plane through `foot_xy` that faces the camera."""
    c, rays = cam.ray(np.asarray(uv, float).reshape(-1, 2))
    n = np.asarray(foot_xy, float) - c[:2]
    n = n / np.linalg.norm(n)
    with np.errstate(divide="ignore", invalid="ignore"):
        s = float(n @ (np.asarray(foot_xy, float) - c[:2])) / (rays[:, :2] @ n)
    s = np.where(s > 0, s, np.nan)
    return np.c_[(c[:2] + s[:, None] * rays[:, :2] - foot_xy) @ np.array([-n[1], n[0]]), c[2] + s * rays[:, 2]]


def plane_heights(cam, uv: np.ndarray, foot_xy: np.ndarray) -> np.ndarray:
    """Heights (m) of pixels `uv` (n, 2) on the vertical plane through `foot_xy` that faces the camera."""
    return plane_points(cam, uv, foot_xy)[:, 1]


def view(cam, foot_xy: np.ndarray, facing: np.ndarray) -> tuple[float, float]:
    """(tan of the depression at which the camera sees the foot point, cosine between the player's facing and the
    camera's horizontal view direction: +1 = the camera behind him, -1 = in front)."""
    c = cam.center
    h = np.asarray(foot_xy, float) - c[:2]
    dist = float(np.linalg.norm(h))
    return float(c[2]) / dist, float(np.asarray(facing, float) @ (h / dist))


def depression(cam, xy: np.ndarray, z: float) -> float:
    """The tan of the depression at which the camera sees the point (xy, z) (SPEC v2.18)."""
    c = cam.center
    return float((c[2] - z) / max(float(np.linalg.norm(np.asarray(xy, float) - c[:2])), 1e-6))


def knee_deg(rho: float, tan_dep: float, away: float, signed: bool = False, rho0: float = 0.5) -> float:
    """Knee angle (deg, 180 = straight) of a leg whose height ratio is `rho` (straight: `rho0`), its knee seen at
    depression tan `tan_dep`; `signed` keeps a reading past straight (> 180: hyperextended) instead of 180."""
    k = tan_dep * away
    if not np.isfinite(rho) or abs(k) < 1e-6:
        return float("nan")
    x = 2.0 * (rho - rho0) / k
    return float(180.0 - 2.0 * np.degrees(np.arctan(x if signed else max(x, 0.0))))


def ratio_band(knee: float, depth: float, d_rho: float) -> float:
    """The most a height-ratio error of +- `d_rho` moves a knee reading of `knee` deg (<= 180) seen at depth factor
    `depth` (tan of the depression x away x turn, as `knee_deg`; negative from in front); infinite for an unknown one."""
    if not (np.isfinite(d_rho) and abs(depth) > 0):
        return float("inf")
    x, dx = np.tan(np.radians(180.0 - knee) / 2.0), 2.0 * d_rho / abs(depth)
    return float(max(abs(180.0 - 2.0 * np.degrees(np.arctan(max(e, 0.0))) - knee) for e in (x - dx, x + dx)))


def leg_span(knee: float, rho0: float) -> float:
    """The hip-to-ankle distance of a leg bent to `knee` deg over that of the straight leg, its shin `rho0` of it."""
    a, b = 1.0 - rho0, rho0
    return float(np.sqrt(max(a * a + b * b - 2.0 * a * b * np.cos(np.radians(knee)), 0.0)))


def leg(cam, kp: np.ndarray, ankle_z: float, min_conf: float):
    """(height ratio, hip-to-ankle length in m, tan of the knee's depression, ankles' ground point) of the legs whose
    three keypoints are confident, on the plane through the ankles' ground point (their ray met at `ankle_z`,
    `pose.ankle_height_m`); None if unseen. The ratio is the legs' midpoints' (each hip sits inside its ankle; seen
    obliquely that inset turns into depth, which cancels between two legs and stays in one); the length is each leg's
    own, across and up the plane (a leg spread wide keeps it), their mean."""
    legs = [s for s in (0, 1) if (kp[[HIP[s], KNEE[s], ANKLE[s]], 2] >= min_conf).all()]
    if not legs:
        return None
    hip, knee, ankle = (kp[[j[s] for s in legs], :2].mean(axis=0) for j in (HIP, KNEE, ANKLE))
    foot = cam.image_to_plane(ankle.reshape(1, 2), ankle_z)[0]
    if not np.isfinite(foot).all():
        return None
    p = plane_points(cam, np.array([hip, knee, *kp[[j[s] for s in legs for j in (HIP, ANKLE)], :2]]), foot)
    zh, zk = p[0, 1], p[1, 1]
    if not zh - ankle_z > 0.2:
        return None
    tan_dep = (cam.center[2] - zk) / float(np.linalg.norm(foot - cam.center[:2]))
    return (zk - ankle_z) / (zh - ankle_z), float(np.linalg.norm(p[2::2] - p[3::2], axis=1).mean()), tan_dep, foot


def wrist_ground(cam, uv: np.ndarray, z: float) -> np.ndarray:
    """Ground point (x, y) under a wrist at pixel `uv` taken to be at height `z` (m)."""
    return cam.image_to_plane(np.asarray(uv, float).reshape(1, 2), float(z))[0]


def facing_ratio(cam, kp: np.ndarray, foot_xy: np.ndarray, facing: np.ndarray, min_conf: float, half: float) -> float:
    """The shoulders' image spread over that of a torso facing `facing` with shoulders `half` (m) apart each side: about
    the cosine of the torso's yaw from `facing` (negative: reversed, the torso faces away); NaN when either shoulder is
    unsure or the width unknown."""
    if (kp[list(SHOULDER), 2] < min_conf).any() or not half > 0:
        return float("nan")
    f = np.asarray(facing, float)
    right = np.array([f[1], -f[0]])  # a player's right, facing f (z up)
    ends = [np.r_[np.asarray(foot_xy, float) + s * half * right, SHOULDER_Z_M] for s in (-1.0, 1.0)]
    expect = float(np.diff(cam.project(np.array(ends))[:, 0])[0])
    seen = float(kp[SHOULDER[1], 0] - kp[SHOULDER[0], 0])
    return seen / expect if np.isfinite(expect) and abs(expect) > 1e-6 else float("nan")


def facing_sign(cam, kp: np.ndarray, foot_xy: np.ndarray, facing: np.ndarray, min_conf: float, half: float) -> float:
    """+1 when the shoulders' image order is that of a torso facing `facing`, -1 when reversed, NaN when either
    shoulder is unsure or the torso is side-on (shoulders less than a quarter of their expected spread apart)."""
    ratio = facing_ratio(cam, kp, foot_xy, facing, min_conf, half)
    return float(np.sign(ratio)) if abs(ratio) >= 0.25 else float("nan")


def spread(x: np.ndarray) -> float:
    """A robust standard deviation (1.4826 x the median absolute deviation); NaN when empty."""
    return 1.4826 * float(np.median(np.abs(x - np.median(x)))) if len(x) else float("nan")


def build(frames, ankle_z: float, min_conf: float, turn_min: float, window: int = 0) -> Build:
    """A player's `Build` from his posed frames [(camera, keypoints[, frame])]: the half-width first (the BUILD_HALF_Q
    quantile of the spread of a 1 m half-width's share over his net-facing frames on the near half, else on the far
    half: the far side's facing test needs it too; the far half reads narrower), then the legs over his near-half frames
    facing the net within `turn_min` (from the far side a knee's flexion hardly shows): the median ratio and length of
    the longest BUILD_TOP; then his straight legs read as a knee is read: medians over windows of 2 `window` + 1 frames
    that do not overlap (>= 3 frames each), the ratio's spread over the longest BUILD_TOP of those (fewer than BUILD_MIN
    of them: the longest frames' own). On QC's scenes 0.004-0.007 (a knee's error there, 2-7 deg); on D-PUB
    0.007-0.021. Each needs BUILD_MIN frames."""
    got = []
    for cam, kp, *at in frames:
        seen = leg(cam, kp, ankle_z, min_conf) if hasattr(cam, "ray") else None
        if seen is not None:
            r = facing_ratio(cam, kp, seen[3], net_facing(seen[3][1]), min_conf, 1.0)
            got.append((r, *seen[:2], seen[3][1] < NET_Y_M, at[0] if at else np.nan))
    r, rho, length, near, at = (np.array(v, float) for v in zip(*got, strict=True)) if got else (np.zeros(0),) * 5
    facing = r[(r > 0) & (near > 0)]  # the near half's spread, where the knees are read; else the far half's
    facing = facing if len(facing) >= BUILD_MIN else r[r > 0]
    half = float(np.quantile(facing, BUILD_HALF_Q)) if len(facing) >= BUILD_MIN else float("nan")
    fit = (r / half >= turn_min) & (near > 0) if np.isfinite(half) else np.zeros(len(r), bool)
    top = fit & (length >= np.quantile(length[fit], 1.0 - BUILD_TOP)) if fit.any() else fit
    n = int(top.sum()) if top.sum() >= BUILD_MIN else 0
    straight = (float(np.median(rho[top])), float(np.median(length[top]))) if n else (np.nan, np.nan)
    keep = fit & np.isfinite(at)  # windows of a knee reading's size that do not overlap: each one sample of its error
    o = np.argsort(at[keep], kind="stable")
    f, wr, wl = at[keep][o] // (2 * window + 1), rho[keep][o], length[keep][o]
    _, first, cnt = np.unique(f, return_index=True, return_counts=True)
    w = [(np.median(wr[a : a + c]), np.median(wl[a : a + c])) for a, c in zip(first, cnt, strict=True) if c >= 3]
    wr, wl = (np.array(v, float) for v in zip(*w, strict=True)) if w else (np.zeros(0),) * 2
    top_w = wl >= np.quantile(wl, 1.0 - BUILD_TOP) if len(wl) else np.zeros(0, bool)
    sd = spread(wr[top_w]) if top_w.sum() >= BUILD_MIN else spread(rho[top])
    return Build(half, int(len(facing)) if np.isfinite(half) else 0, straight[0], n, straight[1], sd if n else np.nan)


__all__ = ["Build", "build", "facing_ratio", "facing_sign", "knee_deg", "leg", "leg_span", "net_facing",
           "plane_heights", "plane_points", "view", "wrist_ground"]  # fmt: skip
