"""`pba calibrate`: one-time manual calibration of a fixed camera (OpenCV window, works on Windows/Linux/macOS).

Interactive: one frame is shown on a padded canvas (so points just outside the frame, e.g. near corners of a low
camera, can still be placed on the extrapolated lines). Select a point name with the "point" trackbar or n / p,
left-click to place it (the selection then moves to the next unplaced name), right-click removes the nearest point,
u = undo, s = solve + save calib.json, q / Esc = quit without saving. From 4 points on, the court, net and posts
reprojected through the solved camera are drawn live with per-point residuals.

Non-interactive: `--points points.json` (a list of point dicts, or {"image_size": [w, h], "points": [...]}) solves and
writes calib.json directly.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import numpy as np

from ..config import Config
from ..geometry import CALIB_POINTS_WORLD, COURT_KEYPOINTS_WORLD, COURT_LINES
from .camera import Camera
from .manual import calibrate_from_points, save_camera
from .solve import CalibrationError

log = logging.getLogger(__name__)

WINDOW = "pba calibrate"
NAMES: list[str] = list(CALIB_POINTS_WORLD)
PAD_FRAC = 0.15
MAX_VIEW_W = 1600


def read_frame(video: str | Path, t_s: float) -> np.ndarray:
    import cv2

    cap = cv2.VideoCapture(str(video))
    if not cap.isOpened():
        raise OSError(f"cannot open video {video}")
    try:
        fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
        n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        idx = int(round(max(0.0, t_s) * fps))
        if n > 0:
            idx = min(idx, n - 1)
        cap.set(cv2.CAP_PROP_POS_FRAMES, idx)
        ok, frame = cap.read()
        if not ok:
            cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
            ok, frame = cap.read()
        if not ok:
            raise OSError(f"cannot read a frame from {video}")
        return frame
    finally:
        cap.release()


def load_points_file(path: str | Path) -> tuple[list[dict[str, Any]], tuple[int, int] | None]:
    doc = json.loads(Path(path).read_text(encoding="utf-8"))
    if isinstance(doc, list):
        return [dict(p) for p in doc], None
    size = tuple(int(v) for v in doc["image_size"]) if doc.get("image_size") else None
    return [dict(p) for p in doc.get("points", [])], size  # type: ignore[return-value]


def scale_points(points: Sequence[Mapping[str, Any]], src: tuple[int, int], dst: tuple[int, int]) -> list[dict]:
    if tuple(src) == tuple(dst):
        return [dict(p) for p in points]
    sx, sy = dst[0] / float(src[0]), dst[1] / float(src[1])
    return [{**p, "u": float(p["u"]) * sx, "v": float(p["v"]) * sy} for p in points]


def summary_lines(cam: Camera) -> list[str]:
    c = cam.center
    lines = [
        f"focal {cam.focal:.1f} px, principal point ({cam.K[0, 2]:.1f}, {cam.K[1, 2]:.1f}), "
        f"camera at X {c[0]:.2f} Y {c[1]:.2f} Z {c[2]:.2f} m",
        f"residual mean {cam.info.get('mean_err_px', float('nan')):.2f} px, max {cam.info.get('max_err_px', 0):.2f} px",
    ]
    lines += [f"  {p['name']:<18} {p['residual_px']:6.2f} px" for p in cam.info.get("points", [])]
    lines += [f"WARNING: {w}" for w in cam.info.get("warnings", [])]
    return lines


def solve_points_file(
    video: str | Path | None,
    points_path: str | Path,
    out: str | Path,
    config: Config | None = None,
    image_size: tuple[int, int] | None = None,
) -> Camera:
    """Non-interactive: solve from a points file and write calib.json (image size = the video's)."""
    points, file_size = load_points_file(points_path)
    size = image_size
    if size is None and video is not None and Path(video).exists():
        from ..io.reader import probe

        info = probe(video)
        size = (info.width, info.height)
    if size is None:
        if file_size is None:
            raise CalibrationError("image size unknown: give a readable VIDEO or 'image_size' in the points file")
        size = file_size
    if file_size is not None and tuple(file_size) != tuple(size):
        log.warning("points measured at %sx%s, video is %sx%s: scaling points", *file_size, *size)
        points = scale_points(points, file_size, size)
    cam = calibrate_from_points(points, size, config)
    save_camera(cam, out, points=cam.info.get("points"))
    return cam


# ------------------------------------------------------------------------------------------- interactive
class _State:
    def __init__(self, frame: np.ndarray, config: Config | None) -> None:
        h, w = frame.shape[:2]
        self.size = (w, h)
        self.pad = int(round(PAD_FRAC * max(w, h)))
        self.scale = min(1.0, MAX_VIEW_W / float(w + 2 * self.pad))
        self.frame = frame
        self.config = config
        self.points: dict[str, tuple[float, float]] = {}
        self.order: list[str] = []
        self.sel = 0
        self.cam: Camera | None = None
        self.msg = ""

    def to_img(self, x: int, y: int) -> tuple[float, float]:
        return x / self.scale - self.pad, y / self.scale - self.pad

    def to_view(self, uv: np.ndarray) -> np.ndarray:
        return (np.asarray(uv, dtype=float) + self.pad) * self.scale

    def point_list(self) -> list[dict[str, Any]]:
        return [{"name": n, "u": u, "v": v} for n, (u, v) in self.points.items()]

    def solve(self) -> None:
        self.cam = None
        if len(self.points) < 4:
            self.msg = f"{len(self.points)} points: need >= 4 (add net/post tops for a low camera)"
            return
        try:
            self.cam = calibrate_from_points(self.point_list(), self.size, self.config)
            self.msg = f"focal {self.cam.focal:.0f} px, mean residual {self.cam.info['mean_err_px']:.2f} px"
        except (CalibrationError, ValueError) as exc:
            self.msg = f"no solution: {exc}"

    def place(self, uv: tuple[float, float]) -> None:
        name = NAMES[self.sel]
        self.points[name] = uv
        if name in self.order:
            self.order.remove(name)
        self.order.append(name)
        free = [i for i in range(len(NAMES)) if NAMES[(self.sel + i) % len(NAMES)] not in self.points]
        if free:
            self.sel = (self.sel + free[0]) % len(NAMES)
        self.solve()

    def remove_nearest(self, uv: tuple[float, float]) -> None:
        if not self.points:
            return
        name = min(self.points, key=lambda n: np.hypot(self.points[n][0] - uv[0], self.points[n][1] - uv[1]))
        self.points.pop(name)
        self.order.remove(name)
        self.solve()

    def undo(self) -> None:
        if self.order:
            self.points.pop(self.order.pop())
            self.solve()


def _draw(st: _State) -> np.ndarray:
    import cv2

    w, h = st.size
    canvas = np.full((h + 2 * st.pad, w + 2 * st.pad, 3), 60, dtype=np.uint8)
    canvas[st.pad : st.pad + h, st.pad : st.pad + w] = st.frame
    view = cv2.resize(canvas, None, fx=st.scale, fy=st.scale) if st.scale != 1.0 else canvas.copy()
    if st.cam is not None:

        def seg(a: np.ndarray, b: np.ndarray, col: tuple[int, int, int]) -> None:
            pts = st.to_view(st.cam.project(np.linspace(a, b, 30)))  # type: ignore[union-attr]
            pts = pts[np.isfinite(pts).all(axis=1)].astype(np.int32)
            if len(pts) > 1:
                cv2.polylines(view, [pts], False, col, 1, cv2.LINE_AA)

        for i, j in COURT_LINES:
            seg(COURT_KEYPOINTS_WORLD[i], COURT_KEYPOINTS_WORLD[j], (0, 255, 255))
        net = [CALIB_POINTS_WORLD[n] for n in ("post_top_left", "net_top_left", "net_top_center", "net_top_right",
                                                "post_top_right")]  # fmt: skip
        for a, b in zip(net[:-1], net[1:], strict=True):
            seg(np.array(a), np.array(b), (255, 200, 0))
        for n in ("post_top_left", "post_top_right"):
            top = np.array(CALIB_POINTS_WORLD[n])
            seg(top * [1, 1, 0], top, (255, 200, 0))
    res = {p["name"]: p["residual_px"] for p in (st.cam.info.get("points", []) if st.cam else [])}
    for n, (u, v) in st.points.items():
        x, y = st.to_view(np.array([[u, v]]))[0].astype(int)
        cv2.drawMarker(view, (int(x), int(y)), (0, 0, 255), cv2.MARKER_CROSS, 14, 2)
        label = n if n not in res else f"{n} {res[n]:.1f}px"
        cv2.putText(view, label, (int(x) + 6, int(y) - 6), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (0, 0, 255), 1, cv2.LINE_AA)
    lines = [f"[{i + 1:2d}] {'*' if n in st.points else ' '} {n}" for i, n in enumerate(NAMES)]
    for i, text in enumerate(lines):
        col = (0, 255, 0) if i == st.sel else (230, 230, 230)
        cv2.putText(view, text, (8, 18 + 16 * i), cv2.FONT_HERSHEY_SIMPLEX, 0.45, col, 1, cv2.LINE_AA)
    help_txt = "click=place  right-click=remove  n/p=next/prev  u=undo  s=save  q=quit"
    for k, text in enumerate([st.msg, help_txt]):
        cv2.putText(view, text, (8, view.shape[0] - 30 + 18 * k), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1,
                    cv2.LINE_AA)  # fmt: skip
    return view


def run_interactive(video: str | Path, out: str | Path, frame_s: float, config: Config | None = None) -> Camera | None:
    import cv2

    st = _State(read_frame(video, frame_s), config)
    cv2.namedWindow(WINDOW, cv2.WINDOW_AUTOSIZE)

    def on_mouse(event: int, x: int, y: int, _flags: int, _param: object) -> None:
        if event == cv2.EVENT_LBUTTONDOWN:
            st.place(st.to_img(x, y))
            cv2.setTrackbarPos("point", WINDOW, st.sel)
        elif event == cv2.EVENT_RBUTTONDOWN:
            st.remove_nearest(st.to_img(x, y))

    def on_track(pos: int) -> None:
        st.sel = int(pos)

    cv2.createTrackbar("point", WINDOW, 0, len(NAMES) - 1, on_track)
    cv2.setMouseCallback(WINDOW, on_mouse)
    st.solve()
    while True:
        cv2.imshow(WINDOW, _draw(st))
        key = cv2.waitKey(30) & 0xFF
        if key in (ord("q"), 27):
            cv2.destroyWindow(WINDOW)
            return None
        if key in (ord("n"), ord("p")):
            st.sel = (st.sel + (1 if key == ord("n") else -1)) % len(NAMES)
            cv2.setTrackbarPos("point", WINDOW, st.sel)
        elif key == ord("u"):
            st.undo()
        elif key == ord("s"):
            if st.cam is None:
                st.msg = "cannot save: no solution yet"
                continue
            save_camera(st.cam, out, points=st.cam.info.get("points"))
            cv2.destroyWindow(WINDOW)
            return st.cam
        if cv2.getWindowProperty(WINDOW, cv2.WND_PROP_VISIBLE) < 1:
            return None
