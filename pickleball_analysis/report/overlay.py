"""The overlay variant of a rally clip (SPEC 5.10, DECISIONS D15): the video's own frames with the ball trail, the
landing marks, the player ids, the score and a minimap, drawn from the run's tables, encoded with ffmpeg (H.264).

What is drawn is what the tables say, never a new estimate: the trail is the ball table's image track (`u`, `v`) over
the last TRAIL_S without the 2-D tracker's fill (a FILLED row no physics fit replaced, `x` empty: a straight line
across a gap, so the gap, not the ball), two rows joined only when at most `overlay.trail_max_gap_frames` processed
frames and `overlay.trail_max_jump_px` pixels apart (a gap starts a new segment, SPEC v2.22, v2.23 `trail_joins`), the
ball's ring on such a row only; a landing mark is a bounce event's floor point (`x`, `y`) from its frame on; a player's id sits on his ground
point (`players.x`, `y` through the camera, else his foot pixel; an interpolated row's ring is thinner), from his row at
the frame or the nearest within PLAYERS_S (a run with a frame stride); the panel names the rally, and shows a score only
where the owner corrected it (`score_after` once the rally has ended: the decoded score is an estimate, said in the
report, not on the video, SPEC v2.22); the minimap shows the players, the landing marks and the fitted ball's ground
point (the physics fit's `x`, `y`) on a top view of the court. Presentation constants, not analysis thresholds: they
change no table.
"""

from __future__ import annotations

import functools
import logging
import subprocess
import tempfile
from contextlib import suppress
from dataclasses import dataclass
from fractions import Fraction

import cv2
import numpy as np
import pandas as pd

from ..geometry import CENTER_X_M, COURT_LENGTH_M, COURT_WIDTH_M, NET_Y_M, NVZ_FAR_Y_M, NVZ_NEAR_Y_M
from ..io.decode import read_exact

log = logging.getLogger(__name__)
TRAIL_S = 0.6  # the ball trail's length
FILLED = "interp"  # the ball table's `source` of a row interpolated across missing detections (a fitted flight's
# such rows carry the fit's x, y, z and its projected u, v instead)
PLAYERS_S = 0.1  # a frame without a players row shows the nearest within this
RING_M = (0.35, 0.18)  # a player's ground ring and a landing mark's, radius in metres
TEAM_BGR = {"A": (255, 150, 30), "B": (30, 140, 255)}
OTHER_BGR, MARK_BGR, BALL_BGR, LINE_BGR = (200, 200, 200), (0, 235, 255), (60, 60, 255), (235, 235, 235)
MAP_SPAN = ((-1.5, COURT_WIDTH_M + 1.5), (-3.0, COURT_LENGTH_M + 3.0))  # the minimap's x and y range (m)
MAP_H = 0.34  # the minimap's height, a share of the frame's
PRESET, CRF = "veryfast", "23"  # libx264's preset and -crf; h264_nvenc's -cq = crf + 10, the same SSIM (M8 round 2)
NVENC_OFF: set[str] = set()  # the ffmpeg executables whose h264_nvenc failed in this process: libx264 from then on


class ClipsError(RuntimeError):
    """ffmpeg could not write a clip."""


def nvenc(crf: str) -> list[str]:
    return ["-c:v", "h264_nvenc", "-preset", "p4", "-tune", "hq", "-rc", "vbr", "-cq", str(int(crf) + 10), "-b:v", "0"]


def nvenc_works(ffmpeg: str) -> bool:
    """ffmpeg has NVIDIA's H.264 encoder and a 1080p test encode with the clips' own arguments goes through it now (a
    build lists the encoder on any machine). `has_nvenc`: asked once per ffmpeg and process."""
    test = ["-v", "error", "-f", "lavfi", "-i", "color=black:s=1920x1080:r=30:d=0.2", *nvenc(CRF), "-pix_fmt", "yuv420p",
            "-f", "null", "-"]  # fmt: skip
    try:
        listed = subprocess.run([ffmpeg, "-hide_banner", "-encoders"], capture_output=True, encoding="utf-8",
                                errors="replace", timeout=30)  # fmt: skip
        ok = " h264_nvenc " in listed.stdout and subprocess.run([ffmpeg, *test], capture_output=True,
                                                                  timeout=60).returncode == 0  # fmt: skip
    except (OSError, subprocess.TimeoutExpired):
        ok = False
    log.info("clips: H.264 by %s", "h264_nvenc (GPU)" if ok else "libx264 (CPU)")
    return ok


has_nvenc = functools.cache(nvenc_works)


def uses_nvenc(ffmpeg: str) -> bool:
    return ffmpeg not in NVENC_OFF and has_nvenc(ffmpeg)


def h264(ffmpeg: str, crf: str = CRF) -> list[str]:
    """The video encoder's arguments (SPEC v2.28): h264_nvenc where ffmpeg and the GPU have it, else libx264."""
    return nvenc(crf) if uses_nvenc(ffmpeg) else ["-c:v", "libx264", "-preset", PRESET, "-crf", crf]


def with_fallback(ffmpeg: str, encode):
    """encode() on the encoder decided first (encode's threads probing at once could disagree); when it fails on
    h264_nvenc with NVENC's own error (its sessions or the GPU's memory taken: a driver may allow fewer sessions than a
    run's workers open) or NVIDIA's encoder fails its test now too, libx264 for the rest of this process and encode()
    once more, so the clips a reel joins never mix encoders. Another failure (a full disk, the source) is raised."""
    nvenc = bool(ffmpeg) and uses_nvenc(ffmpeg)
    try:
        return encode()
    except ClipsError as err:
        if not nvenc or ("OpenEncodeSession" not in str(err) and nvenc_works(ffmpeg)):
            raise
        NVENC_OFF.add(ffmpeg)
        log.warning("clips: h264_nvenc failed (%s); libx264 from here on", str(err)[-200:])
        return encode()


def seek(frame: int, fps: float, offset: float) -> float:
    """The container time ffmpeg seeks to so that source frame `frame` (numbered from the video stream's first, which
    starts `offset` s into the container) is the first frame at or after it."""
    return max(0.0, offset + (frame - 0.25) / fps)


@dataclass(frozen=True)
class Scene:
    """The run's tables by frame: the ball's pixel and fitted ground point, the players, the bounces; the camera; the
    trail's limits (`trail_joins`' max_gap_frames, max_jump_px, stride)."""

    ball_uv: dict
    ball_xy: dict
    players: dict
    player_frames: np.ndarray  # the players' frames, sorted
    bounces: tuple
    camera_at: object  # frame -> Camera | None
    trail: tuple = (3, 150.0, 1)

    def people(self, f: int, fps: float) -> list:
        """The players rows of frame `f`, else of the nearest frame within PLAYERS_S."""
        if f in self.players or not len(self.player_frames):
            return self.players.get(f, [])
        i = int(np.searchsorted(self.player_frames, f))
        near = [int(g) for g in self.player_frames[max(0, i - 1) : i + 1]]
        g = min(near, key=lambda g: abs(g - f))
        return self.players[g] if abs(g - f) <= PLAYERS_S * fps else []


def scene(ball: pd.DataFrame, players: pd.DataFrame, events: pd.DataFrame, camera_at,
          trail: tuple = (3, 150.0, 1)) -> Scene:  # fmt: skip
    """The overlay's data from the run's ball, players and events tables, a frame's camera and the trail's limits."""
    seen = ball.dropna(subset=["u", "v"])
    if "source" in seen.columns:  # the tracker's straight fill out, a fitted flight's projected points kept
        fill = seen.source.astype(str) == FILLED
        seen = seen[~(fill & seen.x.isna())] if "x" in seen.columns else seen[~fill]
    uv = dict(zip(seen.frame.astype(int), zip(seen.u.astype(float), seen.v.astype(float), strict=True), strict=True))
    fit = ball.dropna(subset=["x", "y", "z"]) if {"x", "y", "z"} <= set(ball.columns) else None  # the physics fit's
    xy = {} if fit is None else dict(zip(fit.frame.astype(int), zip(fit.x, fit.y, strict=True), strict=True))
    by_frame: dict[int, list] = {}
    cols = ["frame", "player_id", "team", "u", "v", "x", "y", "interpolated"]
    for f, pid, team, u, v, x, y, interp in players[cols].itertuples(index=False, name=None):
        by_frame.setdefault(int(f), []).append((str(pid), team if team in TEAM_BGR else None, u, v, x, y, bool(interp)))
    b = events[(events.type == "bounce")].dropna(subset=["x", "y"]).sort_values("frame")
    bounces = tuple(zip(b.frame.astype(int), b.x.astype(float), b.y.astype(float), strict=True))
    return Scene(uv, xy, by_frame, np.array(sorted(by_frame), dtype=np.int64), bounces, camera_at, tuple(trail))


def ring(cam, xy, radius: float) -> np.ndarray | None:
    """The image polygon (int32) of a ground circle around `xy`, None without a camera or off the image."""
    if cam is None or not hasattr(cam, "ground_to_image"):
        return None
    a = np.linspace(0.0, 2.0 * np.pi, 24, endpoint=False)
    uv = cam.ground_to_image(np.c_[xy[0] + radius * np.cos(a), xy[1] + radius * np.sin(a)])
    return np.round(uv).astype(np.int32) if np.isfinite(uv).all() else None


def text_panel(lines: list[str], size: int) -> np.ndarray:
    """A BGRA panel with the lines (Vietnamese glyphs need PIL's TrueType text, not OpenCV's)."""
    from PIL import Image, ImageDraw

    from ..technique.keyframes import _font

    font, pad = _font(size), size // 2
    widths = [int(font.getlength(line)) for line in lines]
    panel = Image.new("RGBA", (max(widths) + 2 * pad, len(lines) * (size + pad // 2) + pad), (20, 24, 32, 200))
    draw = ImageDraw.Draw(panel)
    for i, line in enumerate(lines):
        draw.text((pad, pad // 2 + i * (size + pad // 2)), line, font=font, fill=(255, 255, 255, 255))
    return cv2.cvtColor(np.asarray(panel), cv2.COLOR_RGBA2BGRA)


def paste(img: np.ndarray, panel: np.ndarray, x: int, y: int) -> None:
    """Alpha-blend a BGRA panel onto the frame at (x, y), clipped to the frame (OpenCV's blend: 1/6 numpy's CPU)."""
    h, w = min(panel.shape[0], img.shape[0] - y), min(panel.shape[1], img.shape[1] - x)
    if h <= 0 or w <= 0:
        return
    alpha = panel[:h, :w, 3].astype(np.float32)
    roi = img[y : y + h, x : x + w]
    roi[:] = cv2.blendLinear(np.ascontiguousarray(panel[:h, :w, :3]), roi, alpha, 255.0 - alpha)


class Minimap:
    """A top view of the court (near side at the bottom, as the camera sees it) in the frame's top-right corner."""

    def __init__(self, frame_h: int, frame_w: int):
        (x0, x1), (y0, y1) = MAP_SPAN
        self.k = MAP_H * frame_h / (y1 - y0)
        self.w, self.h = round((x1 - x0) * self.k), round((y1 - y0) * self.k)
        self.left, self.top = frame_w - self.w - frame_h // 60, frame_h // 60
        bg = np.zeros((self.h, self.w, 4), np.uint8)
        bg[:] = (40, 90, 50, 190)
        lines = [((0, 0), (COURT_WIDTH_M, 0)), ((0, COURT_LENGTH_M), (COURT_WIDTH_M, COURT_LENGTH_M)),
                 ((0, 0), (0, COURT_LENGTH_M)), ((COURT_WIDTH_M, 0), (COURT_WIDTH_M, COURT_LENGTH_M)),
                 ((0, NVZ_NEAR_Y_M), (COURT_WIDTH_M, NVZ_NEAR_Y_M)), ((0, NVZ_FAR_Y_M), (COURT_WIDTH_M, NVZ_FAR_Y_M)),
                 ((CENTER_X_M, 0), (CENTER_X_M, NVZ_NEAR_Y_M)), ((CENTER_X_M, NVZ_FAR_Y_M), (CENTER_X_M, COURT_LENGTH_M))]  # fmt: skip
        for a, b in lines:
            cv2.line(bg, self.px(a, False), self.px(b, False), (*LINE_BGR, 255), 1, cv2.LINE_AA)
        cv2.line(bg, self.px((-0.3, NET_Y_M), False), self.px((COURT_WIDTH_M + 0.3, NET_Y_M), False),
                 (255, 255, 255, 255), 2, cv2.LINE_AA)  # fmt: skip
        self.bg = bg

    def px(self, xy, absolute: bool = True) -> tuple[int, int]:
        (x0, _), (_, y1) = MAP_SPAN
        u, v = (xy[0] - x0) * self.k, (y1 - xy[1]) * self.k
        return (round(u) + self.left, round(v) + self.top) if absolute else (round(u), round(v))

    def draw(self, img: np.ndarray, people: list, marks: list, ball_xy) -> None:
        paste(img, self.bg, self.left, self.top)
        r = max(3, round(0.25 * self.k))
        for x, y in marks:
            cv2.drawMarker(img, self.px((x, y)), MARK_BGR, cv2.MARKER_TILTED_CROSS, 2 * r, 2, cv2.LINE_AA)
        for pid, team, *_, x, y, _ in people:
            if np.isfinite([x, y]).all():
                p = self.px((x, y))
                cv2.circle(img, p, r + 1, TEAM_BGR.get(team, OTHER_BGR), -1, cv2.LINE_AA)
                cv2.putText(img, pid, (p[0] + r + 2, p[1] + r), cv2.FONT_HERSHEY_SIMPLEX, 0.035 * self.k,
                            (255, 255, 255), 1, cv2.LINE_AA)  # fmt: skip
        if ball_xy is not None:
            cv2.circle(img, self.px(ball_xy), max(2, r // 2), BALL_BGR, -1, cv2.LINE_AA)


@dataclass(frozen=True)
class Rally:
    """What the overlay says of a clip's rally: its last frame, the bounces of the clip's span (frame, x, y) and the
    score panels during and after it."""

    end_frame: int
    bounces: tuple
    during: np.ndarray
    after: np.ndarray


def say(v) -> str:
    return "—" if v is None or (isinstance(v, float) and np.isnan(v)) else str(v)


def rally_panels(rally, span: tuple[int, int], sc: Scene, fps: float, text_px: int, corrected: bool = False) -> Rally:
    """The overlay's view of a rallies row: a panel (Vietnamese) naming the rally, as the report's rally list does; a
    score only when the owner corrected the rally's (a `score` op sets its score_after only): "Tỉ số (đã sửa)" once
    the rally has ended. The decoded score, server and winner are estimates (AC-4.4): the report says them, the video
    does not (SPEC v2.22: beside a broadcast's own scoreboard they disagree in the same frame)."""
    head = f"Pha {int(rally.rally_id)}"
    marks = tuple(b for b in sc.bounces if span[0] <= b[0] <= span[1])
    end = [head, f"Tỉ số (đã sửa) {say(rally.score_after)}"] if corrected else [head]
    return Rally(round(float(rally.t_end) * fps), marks, text_panel([head], text_px), text_panel(end, text_px))


def label_at(x: float, below: float, above: float, shape: tuple, thick: int) -> tuple[int, int]:
    """Where a player's id is written (its text's baseline origin): under his ring (`below`, its lowest pixel row),
    else, for a player at the lens whose ring reaches the frame's bottom, over it (`above`); always inside the frame."""
    h, w = shape[:2]
    y = round(below) + 20 * thick
    if y > h - 4 * thick:
        y = round(above) - 8 * thick
    return min(max(round(x) - 12 * thick, 0), w - 40 * thick), min(max(y, 20 * thick), h - 4 * thick)


def trail_joins(ball_uv: dict, f: int, fps: float, max_gap_frames: int = 3, max_jump_px: float = 150.0,
                stride: int = 1) -> list[tuple]:  # fmt: skip
    """The trail's lines at source frame `f`: consecutive rows of the last TRAIL_S at most `max_gap_frames` processed
    frames (x `stride` source frames, SPEC v2.23) and `max_jump_px` pixels apart, ((frame, uv), (frame, uv)) each; a
    pair further apart is a gap, where a new segment starts."""
    rows = [(g, ball_uv[g]) for g in range(f - round(TRAIL_S * fps), f + 1) if g in ball_uv]
    most = max_gap_frames * max(1, int(stride))
    return [(a, b) for a, b in zip(rows, rows[1:], strict=False)
            if b[0] - a[0] <= most and float(np.hypot(*np.subtract(b[1], a[1]))) <= max_jump_px]  # fmt: skip


def draw(img: np.ndarray, f: int, sc: Scene, rally: Rally, fps: float, minimap: Minimap) -> None:
    """The overlay of source frame `f` on its image: the marks (`draw_marks`), the rally's panel, the minimap."""
    people, marks = draw_marks(img, f, sc, rally, fps)
    # the score under the minimap (top right): a broadcast's own scoreboard is top left or top centre on D-PUB
    panel = rally.during if f <= rally.end_frame else rally.after
    paste(img, panel, minimap.left + minimap.w - panel.shape[1], minimap.top + minimap.h + img.shape[0] // 60)
    minimap.draw(img, people, marks, sc.ball_xy.get(f))


def draw_marks(img: np.ndarray, f: int, sc: Scene, rally: Rally, fps: float) -> tuple[list, list]:
    """The overlay's marks on source frame `f`'s image — landing marks, the ball's trail and ring, the players' rings
    and ids (the share clips' too, SPEC v2.24) — and the frame's (players, landing marks) for the minimap."""
    cam, thick = sc.camera_at(f), max(1, round(img.shape[0] / 540))
    marks = [(x, y) for g, x, y in rally.bounces if g <= f]  # a landing mark from its frame on
    for x, y in marks:
        poly = ring(cam, (x, y), RING_M[1])
        if poly is not None:
            cv2.polylines(img, [poly], True, MARK_BGR, thick + 1, cv2.LINE_AA)
    for (_, p0), (g1, p1) in trail_joins(sc.ball_uv, f, fps, *sc.trail):
        w = 1 + round(3 * (1.0 - (f - g1) / (TRAIL_S * fps)) * thick)
        cv2.line(img, np.round(p0).astype(int).tolist(), np.round(p1).astype(int).tolist(), BALL_BGR, w, cv2.LINE_AA)
    if f in sc.ball_uv:
        cv2.circle(img, np.round(sc.ball_uv[f]).astype(int).tolist(), 5 * thick, BALL_BGR, thick, cv2.LINE_AA)
    people = sc.people(f, fps)
    for pid, team, u, v, x, y, interp in people:
        color = TEAM_BGR.get(team, OTHER_BGR)
        poly = ring(cam, (x, y), RING_M[0]) if np.isfinite([x, y]).all() else None
        if poly is not None:
            cv2.polylines(img, [poly], True, color, thick if interp else 2 * thick, cv2.LINE_AA)
            org = label_at(poly[:, 0].mean(), poly[:, 1].max(), poly[:, 1].min(), img.shape, thick)
        elif np.isfinite([u, v]).all():
            org = label_at(u, v, v, img.shape, thick)
        else:
            continue
        cv2.putText(img, pid, org, cv2.FONT_HERSHEY_SIMPLEX, 0.6 * thick, (0, 0, 0), 3 * thick, cv2.LINE_AA)
        cv2.putText(img, pid, org, cv2.FONT_HERSHEY_SIMPLEX, 0.6 * thick, color, thick, cv2.LINE_AA)
    return people, marks


def plain_args(ffmpeg: str, n: int, fps: float, path) -> list[str]:
    """The plain clip's output: n frames from the input's seek, H.264 (an odd size cropped by a pixel), audio AAC."""
    return ["-map", "0:v:0", "-map", "0:a:0?", "-frames:v", str(n), "-t", f"{n / fps:.6f}", "-vsync", "passthrough",
            "-vf", "crop=trunc(iw/2)*2:trunc(ih/2)*2:0:0", *h264(ffmpeg), "-pix_fmt", "yuv420p", "-c:a", "aac",
            "-b:a", "128k", "-movflags", "+faststart", str(path)]  # fmt: skip


def said(log_file) -> str:
    """The end of an ffmpeg process's error output."""
    log_file.seek(0)
    return log_file.read().decode("utf-8", errors="replace").strip()[-300:]


def render(ffmpeg: str, video: str, span: tuple[int, int], fps: float, size: tuple[int, int], sc: Scene, rally: Rally,
           path, offset: float = 0.0, plain=None) -> int:  # fmt: skip
    """Source frames span[0]..span[1] with the overlay -> `path` (H.264, the source's audio copied), at the source's
    size (an odd one cropped by a pixel for H.264). The decode starts at `seek` (the video stream starting `offset` s
    into the container) and passes the frames through one for one, so on a constant-rate video the n-th frame out is
    source frame span[0] + n (a variable rate is `write_clips`' warning). With `plain`, the same decode also writes
    the plain clip there (`clips.cut`'s output: one decode for both, M8 round 2). On a failure the partial files are
    removed and ClipsError raised. Returns the number of frames written."""
    k0, k1 = span
    w, h = size[0] // 2 * 2, size[1] // 2 * 2
    start, n = seek(k0, fps, offset), k1 - k0 + 1
    logs = {"dir": path.parent}  # ffmpeg's own messages, beside the clip (a child may not write the system's temp)
    with tempfile.TemporaryFile(**logs) as dec_log, tempfile.TemporaryFile(**logs) as enc_log:
        dec = subprocess.Popen([ffmpeg, "-y", "-v", "error", "-ss", f"{start:.6f}", "-i", str(video),
                                *(plain_args(ffmpeg, n, fps, plain) if plain else []), "-frames:v", str(n), "-an",
                                "-vsync", "passthrough", "-vf", f"crop={w}:{h}:0:0", "-f", "rawvideo",
                                "-pix_fmt", "bgr24", "pipe:1"], stdout=subprocess.PIPE, stderr=dec_log)  # fmt: skip
        enc = subprocess.Popen([ffmpeg, "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{w}x{h}",
                                "-r", str(Fraction(fps).limit_denominator(10000)), "-i", "pipe:0", "-ss", f"{start:.6f}",
                                "-t", f"{n / fps:.6f}", "-i", str(video), "-map", "0:v", "-map", "1:a?",
                                *h264(ffmpeg), "-pix_fmt", "yuv420p", "-c:a", "copy",
                                "-movflags", "+faststart", str(path)], stdin=subprocess.PIPE, stderr=enc_log)  # fmt: skip
        minimap, done, broken, frame = Minimap(h, w), 0, None, bytearray(w * h * 3)  # one buffer for every frame
        try:
            while done < n and (buf := read_exact(dec.stdout, len(frame), frame)) is not None:
                img = np.frombuffer(buf, np.uint8).reshape(h, w, 3)
                draw(img, k0 + done, sc, rally, fps, minimap)
                enc.stdin.write(buf)
                done += 1
        except OSError as exc:  # the encoder stopped reading: its own message says why
            broken = exc
        finally:
            for pipe in (enc.stdin, dec.stdout):
                try:
                    pipe.close()
                except OSError:
                    pass
            if dec.poll() is None and done < n and broken is not None:  # at the end it may still be writing `plain`
                dec.kill()
            codes = dec.wait(), enc.wait()
        if broken is not None or codes[1] != 0 or done == 0 or (plain and (codes[0] != 0 or not plain.exists())):
            for clip in (path, plain) if plain else (path,):
                with suppress(OSError):  # one a player holds open stays: the error says what failed
                    clip.unlink(missing_ok=True)
            raise ClipsError(f"ffmpeg could not write the overlay {path.name}: {said(enc_log) or said(dec_log)}")
    if done < n:  # a container's frame count can overstate the video's end
        log.warning("overlay %s: %d of %d frames decoded", path, done, n)
    return done
