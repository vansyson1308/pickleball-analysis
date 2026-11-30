"""`pba calibrate`: one-time manual calibration of a fixed camera (OpenCV window, works on Windows/Linux/macOS).

Interactive: one frame is shown on a padded canvas (so points just outside the frame, e.g. near corners of a low
camera, can still be placed on the extrapolated lines), scaled to fit <= 90 % of the screen (screen size from the OS;
env `PBA_SCREEN=WxH` overrides; fallback 1600x900). Clicks are mapped back to native video pixels (sub-pixel when
zoomed). Select a point name with the "point" trackbar or n / p, left-click to place it (the selection then moves to
the next unplaced name), right-click removes the nearest point, u = undo, s = solve + save calib.json, q / Esc = quit
without saving. Zoom: mouse wheel zooms around the cursor (1x-12x), z toggles a 3x zoom at the cursor, 0 resets,
i / j / k / l pan while zoomed. From 4 points on, the court, net and posts reprojected through the solved camera are
drawn live with per-point residuals.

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
FIT_FRAC = 0.9  # displayed window <= 90 % of the screen
FALLBACK_SCREEN = (1600, 900)
CHROME_PX = (16, 110)  # window border + title bar + trackbar allowance (w, h) in screen px
MAX_ZOOM = 12.0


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
    from .manual import parse_points

    points = cam.info.get("points", [])
    residuals = np.array([])
    names = []
    if points:
        names, world, image = parse_points(points)
        residuals = np.linalg.norm(cam.project(world) - image, axis=1)
    c = cam.center
    lines = [
        f"focal {cam.focal:.1f} px, principal point ({cam.K[0, 2]:.1f}, {cam.K[1, 2]:.1f}), "
        f"camera at X {c[0]:.2f} Y {c[1]:.2f} Z {c[2]:.2f} m",
        f"residual mean {np.mean(residuals) if len(residuals) else cam.info.get('mean_err_px', float('nan')):.2f} px, "
        f"max {np.max(residuals) if len(residuals) else cam.info.get('max_err_px', 0):.2f} px",
    ]
    if len(residuals):
        lines += [f"  {name:<18} {residual:6.2f} px" for name, residual in zip(names, residuals, strict=True)]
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
def screen_size() -> tuple[int, int]:
    """Usable screen size in physical px: env PBA_SCREEN=WxH, else the OS (Windows: user32, Linux: xrandr),
    else FALLBACK_SCREEN. On Windows the process is made DPI-aware first so the OpenCV window and this size use the
    same (physical) pixels."""
    import os
    import sys

    env = os.environ.get("PBA_SCREEN", "")
    if "x" in env.lower():
        try:
            w, h = (int(v) for v in env.lower().split("x", 1))
            if w > 0 and h > 0:
                return w, h
        except ValueError:
            log.warning("ignoring PBA_SCREEN=%r (expected WxH)", env)
    try:
        if sys.platform.startswith("win"):
            import ctypes

            user32 = ctypes.windll.user32  # type: ignore[attr-defined]
            try:
                user32.SetProcessDPIAware()
            except Exception:  # noqa: BLE001 - best effort
                pass
            w, h = int(user32.GetSystemMetrics(0)), int(user32.GetSystemMetrics(1))
            if w > 0 and h > 0:
                return w, h
        elif sys.platform.startswith("linux") and os.environ.get("DISPLAY"):
            import re
            import subprocess

            out = subprocess.run(["xrandr", "--current"], capture_output=True, text=True, timeout=3).stdout
            m = re.search(r"current (\d+) x (\d+)", out)
            if m:
                return int(m.group(1)), int(m.group(2))
    except Exception as exc:  # noqa: BLE001 - any failure -> fallback
        log.debug("screen size query failed: %s", exc)
    return FALLBACK_SCREEN


def fit_scale(canvas_size: tuple[int, int], screen: tuple[int, int]) -> float:
    """Largest scale <= 1 at which the canvas plus window chrome fits in FIT_FRAC of the screen."""
    avail_w = FIT_FRAC * screen[0] - CHROME_PX[0]
    avail_h = FIT_FRAC * screen[1] - CHROME_PX[1]
    return float(max(0.05, min(1.0, avail_w / canvas_size[0], avail_h / canvas_size[1])))


class View:
    """Display <-> native-pixel mapping with zoom around a point.

    Canvas = video frame + `pad` px border. The display has a fixed size (canvas x `base_scale`); at zoom z the
    display shows the canvas region starting at `origin` (canvas px) at scale base_scale * z.
    display = (canvas - origin) * scale;  native video px = canvas - pad."""

    def __init__(self, frame_size: tuple[int, int], pad: int, base_scale: float) -> None:
        self.cw, self.ch = frame_size[0] + 2 * pad, frame_size[1] + 2 * pad
        self.pad = pad
        self.base = float(base_scale)
        self.out = (max(1, int(round(self.cw * self.base))), max(1, int(round(self.ch * self.base))))
        self.zoom = 1.0
        self.origin = np.zeros(2)

    @property
    def scale(self) -> float:
        return self.base * self.zoom

    def _clamp(self) -> None:
        span = np.array(self.out, dtype=float) / self.scale
        hi = np.maximum(np.array([self.cw, self.ch], dtype=float) - span, 0.0)
        self.origin = np.clip(self.origin, 0.0, hi)

    def to_native(self, x: float, y: float) -> tuple[float, float]:
        c = self.origin + np.array([x, y], dtype=float) / self.scale
        return float(c[0] - self.pad), float(c[1] - self.pad)

    def to_display(self, uv: np.ndarray) -> np.ndarray:
        uv = np.asarray(uv, dtype=float).reshape(-1, 2)
        return (uv + self.pad - self.origin) * self.scale

    def zoom_at(self, x: float, y: float, factor: float) -> None:
        """Change zoom by `factor` keeping the native point under display (x, y) fixed."""
        anchor = self.origin + np.array([x, y], dtype=float) / self.scale
        self.zoom = float(np.clip(self.zoom * factor, 1.0, MAX_ZOOM))
        self.origin = anchor - np.array([x, y], dtype=float) / self.scale
        self._clamp()

    def pan(self, dx_display: float, dy_display: float) -> None:
        self.origin = self.origin + np.array([dx_display, dy_display], dtype=float) / self.scale
        self._clamp()

    def reset(self) -> None:
        self.zoom, self.origin = 1.0, np.zeros(2)

    def render(self, canvas: np.ndarray) -> np.ndarray:
        import cv2

        s = self.scale
        M = np.array([[s, 0.0, -self.origin[0] * s], [0.0, s, -self.origin[1] * s]])
        interp = cv2.INTER_AREA if s < 1.0 else (cv2.INTER_NEAREST if s >= 3.0 else cv2.INTER_LINEAR)
        return cv2.warpAffine(canvas, M, self.out, flags=interp, borderValue=(60, 60, 60))


class _State:
    def __init__(self, frame: np.ndarray, config: Config | None, screen: tuple[int, int] | None = None) -> None:
        h, w = frame.shape[:2]
        self.size = (w, h)
        self.pad = int(round(PAD_FRAC * max(w, h)))
        scr = screen if screen is not None else FALLBACK_SCREEN
        self.view = View(self.size, self.pad, fit_scale((w + 2 * self.pad, h + 2 * self.pad), scr))
        self.canvas = np.full((h + 2 * self.pad, w + 2 * self.pad, 3), 60, dtype=np.uint8)
        self.canvas[self.pad : self.pad + h, self.pad : self.pad + w] = frame
        self.frame = frame
        self.config = config
        self.points: dict[str, tuple[float, float]] = {}
        self.order: list[str] = []
        self.sel = 0
        self.cam: Camera | None = None
        self.msg = ""
        self.mouse = (self.view.out[0] / 2.0, self.view.out[1] / 2.0)

    @property
    def scale(self) -> float:
        return self.view.scale

    def to_img(self, x: float, y: float) -> tuple[float, float]:
        return self.view.to_native(x, y)

    def to_view(self, uv: np.ndarray) -> np.ndarray:
        return self.view.to_display(uv)

    def point_list(self) -> list[dict[str, Any]]:
        return [{"name": n, "u": u, "v": v} for n, (u, v) in self.points.items()]

    def solve(self) -> None:
        self.cam = None
        if len(self.points) < 4:
            self.msg = f"{len(self.points)} points: need >= 4 (add net/post points for a low camera)"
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

    def handle_mouse(self, event: str, x: float, y: float, wheel: float = 0.0) -> None:
        """Window-independent mouse handling (event: move | left | right | wheel)."""
        self.mouse = (float(x), float(y))
        if event == "left":
            self.place(self.to_img(x, y))
        elif event == "right":
            self.remove_nearest(self.to_img(x, y))
        elif event == "wheel" and wheel:
            self.view.zoom_at(x, y, 1.25 if wheel > 0 else 0.8)

    def handle_key(self, key: int) -> str | None:
        """Returns "quit" / "save" for the caller, None otherwise."""
        ch = chr(key) if 0 <= key < 256 else ""
        step = 0.25 * min(self.view.out)
        if ch == "q" or key == 27:
            return "quit"
        if ch == "s":
            return "save"
        if ch in ("n", "p"):
            self.sel = (self.sel + (1 if ch == "n" else -1)) % len(NAMES)
        elif ch == "u":
            self.undo()
        elif ch == "z":
            if self.view.zoom > 1.0:
                self.view.reset()
            else:
                self.view.zoom_at(*self.mouse, 3.0)
        elif ch == "0":
            self.view.reset()
        elif ch in ("i", "j", "k", "l"):
            dx, dy = {"i": (0, -step), "k": (0, step), "j": (-step, 0), "l": (step, 0)}[ch]
            self.view.pan(dx, dy)
        return None


def _draw(st: _State) -> np.ndarray:
    import cv2

    view = st.view.render(st.canvas)
    if st.cam is not None:

        def seg(a: np.ndarray, b: np.ndarray, col: tuple[int, int, int]) -> None:
            pts = st.to_view(st.cam.project(np.linspace(a, b, 30)))  # type: ignore[union-attr]
            pts = pts[np.isfinite(pts).all(axis=1)]
            pts = np.clip(pts, -1e5, 1e5).astype(np.int32)
            if len(pts) > 1:
                cv2.polylines(view, [pts], False, col, 1, cv2.LINE_AA)

        for i, j in COURT_LINES:
            seg(COURT_KEYPOINTS_WORLD[i], COURT_KEYPOINTS_WORLD[j], (0, 255, 255))
        net = [CALIB_POINTS_WORLD[n] for n in ("post_top_left", "net_top_left", "net_top_center", "net_top_right",
                                                "post_top_right")]  # fmt: skip
        for a, b in zip(net[:-1], net[1:], strict=True):
            seg(np.array(a), np.array(b), (255, 200, 0))
        for n in ("left", "right"):
            seg(np.array(CALIB_POINTS_WORLD[f"post_base_{n}"]), np.array(CALIB_POINTS_WORLD[f"post_top_{n}"]),
                (255, 200, 0))  # fmt: skip
    res = {p["name"]: p["residual_px"] for p in (st.cam.info.get("points", []) if st.cam else [])}
    for n, (u, v) in st.points.items():
        x, y = st.to_view(np.array([[u, v]]))[0]
        if not (-50 <= x <= view.shape[1] + 50 and -50 <= y <= view.shape[0] + 50):
            continue
        cv2.drawMarker(view, (int(round(x)), int(round(y))), (0, 0, 255), cv2.MARKER_CROSS, 14, 1)
        label = n if n not in res else f"{n} {res[n]:.1f}px"
        cv2.putText(view, label, (int(x) + 6, int(y) - 6), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (0, 0, 255), 1, cv2.LINE_AA)
    row = max(10, min(16, (view.shape[0] - 70) // max(1, len(NAMES))))
    fs = 0.45 * row / 16.0
    for i, n in enumerate(NAMES):
        col = (0, 255, 0) if i == st.sel else (230, 230, 230)
        text = f"[{i + 1:2d}] {'*' if n in st.points else ' '} {n}"
        cv2.putText(view, text, (8, row + row * i), cv2.FONT_HERSHEY_SIMPLEX, fs, col, 1, cv2.LINE_AA)
    zoom = f"zoom {st.view.zoom:.1f}x  " if st.view.zoom > 1.0 else ""
    help_txt = f"{zoom}click=place  right=remove  wheel/z=zoom  0=fit  ijkl=pan  n/p=name  u=undo  s=save  q=quit"
    for k, text in enumerate([st.msg, help_txt]):
        cv2.putText(view, text, (8, view.shape[0] - 30 + 18 * k), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (255, 255, 255), 1,
                    cv2.LINE_AA)  # fmt: skip
    return view


def run_interactive(
    video: str | Path,
    out: str | Path,
    frame_s: float,
    config: Config | None = None,
    screen: tuple[int, int] | None = None,
) -> Camera | None:
    import cv2

    st = _State(read_frame(video, frame_s), config, screen or screen_size())
    log.info("display %dx%d (scale %.2f of the padded frame)", *st.view.out, st.view.base)
    cv2.namedWindow(WINDOW, cv2.WINDOW_AUTOSIZE)

    def on_mouse(event: int, x: int, y: int, flags: int, _param: object) -> None:
        if event == cv2.EVENT_LBUTTONDOWN:
            st.handle_mouse("left", x, y)
            cv2.setTrackbarPos("point", WINDOW, st.sel)
        elif event == cv2.EVENT_RBUTTONDOWN:
            st.handle_mouse("right", x, y)
        elif event == cv2.EVENT_MOUSEWHEEL:
            st.handle_mouse("wheel", x, y, float(cv2.getMouseWheelDelta(flags)))
        elif event == cv2.EVENT_MOUSEMOVE:
            st.handle_mouse("move", x, y)

    def on_track(pos: int) -> None:
        st.sel = int(pos)

    cv2.createTrackbar("point", WINDOW, 0, len(NAMES) - 1, on_track)
    cv2.setMouseCallback(WINDOW, on_mouse)
    st.solve()
    while True:
        cv2.imshow(WINDOW, _draw(st))
        key = cv2.waitKey(30)
        if key >= 0:
            sel_before = st.sel
            action = st.handle_key(key & 0xFF)
            if st.sel != sel_before:
                cv2.setTrackbarPos("point", WINDOW, st.sel)
            if action == "quit":
                cv2.destroyWindow(WINDOW)
                return None
            if action == "save":
                if st.cam is None:
                    st.msg = "cannot save: no solution yet"
                    continue
                save_camera(st.cam, out, points=st.cam.info.get("points"))
                cv2.destroyWindow(WINDOW)
                return st.cam
        if cv2.getWindowProperty(WINDOW, cv2.WND_PROP_VISIBLE) < 1:
            return None
