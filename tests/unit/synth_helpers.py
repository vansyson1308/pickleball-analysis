"""Tiny synthetic-scene helpers for builder unit tests (QC's full simulator lives in qc/sim/)."""

from __future__ import annotations

import numpy as np

from pickleball_analysis.geometry import COURT_KEYPOINTS_WORLD
from pickleball_analysis.types import Box, FrameDetections

IMAGE_SIZE = (1280, 720)


def camera_matrix(
    cam_pos: tuple[float, float, float] = (3.048, -6.0, 5.0),
    target: tuple[float, float, float] = (3.048, 6.7, 0.0),
    focal: float = 1000.0,
    image_size: tuple[int, int] = IMAGE_SIZE,
) -> np.ndarray:
    """3x4 projection matrix of a pinhole camera behind the near baseline looking at the court."""
    c = np.asarray(cam_pos, float)
    fwd = np.asarray(target, float) - c
    fwd /= np.linalg.norm(fwd)
    right = np.cross(fwd, [0.0, 0.0, 1.0])
    right /= np.linalg.norm(right)
    down = np.cross(fwd, right)
    R = np.vstack([right, down, fwd])
    t = -R @ c
    K = np.array([[focal, 0, image_size[0] / 2], [0, focal, image_size[1] / 2], [0, 0, 1.0]])
    return K @ np.hstack([R, t[:, None]])


def project(P: np.ndarray, xyz: np.ndarray) -> np.ndarray:
    xyz = np.asarray(xyz, float).reshape(-1, 3)
    h = np.hstack([xyz, np.ones((len(xyz), 1))]) @ P.T
    return h[:, :2] / h[:, 2:3]


def court_kps(P: np.ndarray, conf: float = 0.95) -> np.ndarray:
    uv = project(P, COURT_KEYPOINTS_WORLD)
    return np.hstack([uv, np.full((14, 1), conf)])


def person_box(P: np.ndarray, x: float, y: float, conf: float = 0.9, height_m: float = 1.75) -> Box:
    foot = project(P, [[x, y, 0.0]])[0]
    head = project(P, [[x, y, height_m]])[0]
    h = foot[1] - head[1]
    w = 0.4 * h
    return Box(foot[0] - w / 2, head[1], foot[0] + w / 2, foot[1], conf)


def ball_box(P: np.ndarray, x: float, y: float, z: float, conf: float = 0.8) -> Box:
    c = project(P, [[x, y, z]])[0]
    return Box(c[0] - 4, c[1] - 4, c[0] + 4, c[1] + 4, conf)


def make_stream(
    player_xy: dict[str, list[tuple[float, float]]],
    n_frames: int,
    fps: float = 30.0,
    extra_people: list[tuple[float, float]] | None = None,
    ball_frames: set[int] | None = None,
    court_every: int = 60,
    shuffle_seed: int | None = 0,
) -> tuple[list[FrameDetections], np.ndarray]:
    """Players follow the given per-frame world positions; detection list order is shuffled every frame."""
    P = camera_matrix()
    rng = np.random.default_rng(shuffle_seed)
    stream: list[FrameDetections] = []
    for f in range(n_frames):
        persons = [person_box(P, *traj[f]) for traj in player_xy.values()]
        persons += [person_box(P, x, y, conf=0.95) for x, y in (extra_people or [])]
        if shuffle_seed is not None:
            rng.shuffle(persons)
        balls = [ball_box(P, 3.0, 2.0 + 0.3 * (f % 30), 1.0)] if ball_frames is None or f in ball_frames else []
        stream.append(
            FrameDetections(
                frame=f,
                t=f / fps,
                court_kps=court_kps(P) if f % court_every == 0 else None,
                persons=persons,
                balls=balls,
                paddles=[],
            )
        )
    return stream, P


def linear_path(start: tuple[float, float], end: tuple[float, float], n: int) -> list[tuple[float, float]]:
    xs = np.linspace(start[0], end[0], n)
    ys = np.linspace(start[1], end[1], n)
    return [(float(x), float(y)) for x, y in zip(xs, ys, strict=True)]
