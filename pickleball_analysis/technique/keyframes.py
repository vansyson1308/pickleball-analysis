"""Technique keyframes (SPEC 5.8, `pba keyframes`): for each near-side shot whose hitter has pose at contact, a JPEG crop
of him with his skeleton and a short Vietnamese caption of the shot's checks, saved as `keyframes/<shot_id>.jpg` and
linked from the shot's technique rows (`keyframe_path`, set only for the files written)."""

from __future__ import annotations

import time
from pathlib import Path

import numpy as np
import pandas as pd

from ..config import Config
from ..geometry import NET_Y_M
from . import COCO_KP
from .checks import physical, pose_near, stride

EDGES = ((5, 7), (7, 9), (6, 8), (8, 10), (5, 6), (5, 11), (6, 12), (11, 12), (11, 13), (13, 15), (12, 14), (14, 16))
NAMES = {"ready_position": "tư thế sẵn sàng", "set_at_opponent_contact": "đứng vững khi đối thủ đánh",
         "early_prep": "chuẩn bị sớm", "contact_in_front": "tiếp xúc trước người",
         "knee_vs_waist_bend": "khuỵu gối, không gập lưng", "stationary_at_contact": "đứng yên khi đánh",
         "backpedal": "không lùi ngửa", "serve_legality": "giao bóng hợp lệ"}  # fmt: skip
SHOT_TYPES = {"serve": "giao bóng", "return": "trả giao bóng", "drive": "đánh mạnh", "drop": "bỏ nhỏ", "dink": "dink",
              "lob": "lốp bóng", "overhead": "đập bóng", "reset": "reset", "speedup": "tăng tốc", "unknown": "chưa rõ"}  # fmt: skip
VERDICTS = {"ok": "đạt", "flag": "cần sửa", "uncertain": "chưa rõ"}
HEIGHT_PX = 420  # every keyframe is scaled to this crop height


def caption(shot_id: int, player_id: str, shot_type: str, rows: pd.DataFrame, fastest: float = np.inf) -> list[str]:
    """The keyframe's caption lines: the shot, then each of the hitter's checks with its value ± band and verdict; "—"
    for a value outside what a body can show (`checks.physical`, feet up to `fastest` m/s; SPEC v2.17)."""
    lines = [f"Cú #{shot_id} · {player_id} · {SHOT_TYPES.get(shot_type, shot_type)}"]
    for r in rows.itertuples():
        digits = 0 if r.unit in ("deg", "ms") else 2
        band = getattr(r, "band", np.nan)
        band = "" if pd.isna(band) else f" ± {band:.{digits}f}"
        value = "" if pd.isna(r.value) or r.unit is None else f" {r.value:.{digits}f}{band} {r.unit}".replace(".", ",")
        value = value if pd.isna(r.value) or physical(r.check, r.value, fastest) else " —"
        lines.append(f"{NAMES.get(r.check, r.check)}:{value} — {VERDICTS.get(r.verdict, r.verdict)}")
    return lines


def _font(size: int):
    from PIL import ImageFont

    try:  # a font with Vietnamese glyphs: matplotlib ships DejaVu Sans
        from matplotlib import font_manager

        return ImageFont.truetype(font_manager.findfont("DejaVu Sans"), size)
    except Exception:  # noqa: BLE001 - any missing font falls back to PIL's own
        return ImageFont.load_default()


def render(image: np.ndarray, kp: np.ndarray, lines: list[str], min_conf: float) -> np.ndarray:
    """The hitter's crop (BGR) with skeleton and caption."""
    import cv2
    from PIL import Image, ImageDraw

    seen = kp[:, 2] >= min_conf
    pts = kp[seen, :2] if seen.any() else kp[:, :2]
    (x1, y1), (x2, y2) = pts.min(axis=0), pts.max(axis=0)
    pad = max(0.4 * max(x2 - x1, y2 - y1), 40.0)
    h, w = image.shape[:2]
    x1, y1 = int(max(0, x1 - pad)), int(max(0, y1 - pad))
    x2, y2 = int(min(w, x2 + pad)), int(min(h, y2 + pad))
    crop = image[y1:y2, x1:x2].copy()
    s = HEIGHT_PX / max(1, crop.shape[0])
    crop = cv2.resize(crop, (max(1, round(crop.shape[1] * s)), HEIGHT_PX))
    p = (kp[:, :2] - [x1, y1]) * s
    for a, b in EDGES:
        if seen[a] and seen[b]:
            cv2.line(crop, tuple(map(int, p[a])), tuple(map(int, p[b])), (0, 255, 255), 2, cv2.LINE_AA)
    knees = (COCO_KP["left_knee"], COCO_KP["right_knee"])
    for i in np.flatnonzero(seen):
        cv2.circle(crop, tuple(map(int, p[i])), 4, (0, 0, 255) if i in knees else (0, 200, 0), -1, cv2.LINE_AA)
    font = _font(16)
    width = max(crop.shape[1], 30 + 9 * max(len(t) for t in lines))
    canvas = Image.new("RGB", (width, HEIGHT_PX + 22 * len(lines) + 10), (20, 20, 20))
    canvas.paste(Image.fromarray(crop[:, :, ::-1]), (0, 0))
    draw = ImageDraw.Draw(canvas)
    for n, text in enumerate(lines):
        draw.text((8, HEIGHT_PX + 6 + 22 * n), text, font=font, fill=(240, 240, 240))
    return np.asarray(canvas)[:, :, ::-1]


def jobs(tables: dict[str, pd.DataFrame], fps: float, fastest: float = np.inf) -> dict[int, list]:
    """Per video frame, the keyframes to cut there: (path, shot_id, keypoints, caption lines)."""
    tech, shots, pose, players = (tables[n] for n in ("technique", "shots", "pose", "players"))
    side = players.dropna(subset=["y"]).set_index(["frame", "player_id"]).y
    kps = {(int(f), str(p)): np.asarray(k, float).reshape(17, 3) for f, p, k in zip(pose.frame, pose.player_id,
                                                                                   pose.kp, strict=True)}  # fmt: skip
    out: dict[int, list] = {}
    for s in shots.itertuples():
        f, pid = int(s.frame), str(s.player_id)
        kp = pose_near(kps, pid, f, stride(fps))
        if kp is None or not side.get((f, pid), np.inf) < NET_Y_M:
            continue
        rows = tech[(tech.shot_id == s.shot_id) & (tech.player_id == pid)]
        lines = caption(int(s.shot_id), pid, str(s.shot_type), rows, fastest)
        out.setdefault(f, []).append((f"keyframes/{int(s.shot_id)}.jpg", int(s.shot_id), kp, lines))
    return out


def write_keyframes(video: str, tables: dict[str, pd.DataFrame], out: Path, size, fps: float,
                    cfg: Config, cache_dir: Path | None = None) -> tuple[pd.DataFrame, int, float]:  # fmt: skip
    """Render the near-side shots' keyframes; returns the technique table with their paths, the number written and the
    seconds it took. Uses `cache_dir/<frame>.png` when present (one decode pass with pose, SPEC v2.30)."""
    import cv2

    from ..detect.pose import frames_of, open_video

    started = time.perf_counter()
    todo = jobs(tables, fps, float(cfg.qc.max_player_speed_mps))
    (out / "keyframes").mkdir(parents=True, exist_ok=True)
    written = {}
    missing_frames = []
    for frame in sorted(todo):
        cached = (cache_dir / f"{frame}.png") if cache_dir is not None else None
        if cached is not None and cached.is_file():
            image = cv2.imdecode(np.fromfile(str(cached), dtype=np.uint8), cv2.IMREAD_COLOR)
            if image is not None:
                for path, shot_id, kp, lines in todo[frame]:
                    picture = render(image, kp, lines, float(cfg.pose.kp_conf))
                    if cv2.imwrite(str(out / path), picture, [cv2.IMWRITE_JPEG_QUALITY, 90]):
                        written[shot_id] = path
                continue
        missing_frames.append(frame)
    if missing_frames:
        capture, _ = open_video(video, size)
        for frame, image in frames_of(capture, missing_frames):
            for path, shot_id, kp, lines in todo[frame]:
                picture = render(image, kp, lines, float(cfg.pose.kp_conf))
                if cv2.imwrite(str(out / path), picture, [cv2.IMWRITE_JPEG_QUALITY, 90]):
                    written[shot_id] = path
    tech = tables["technique"]
    hitter = dict(zip(tables["shots"].shot_id, tables["shots"].player_id, strict=True))
    paths = [
        written.get(int(s)) if hitter.get(s) == p else None for s, p in zip(tech.shot_id, tech.player_id, strict=True)
    ]
    return tech.assign(keyframe_path=paths), len(written), time.perf_counter() - started


__all__ = ["caption", "jobs", "render", "write_keyframes"]
