"""`pba ingest SRC --out DIR` (SPEC v2.27-v2.28, DECISIONS D41): any video a phone or a camera makes becomes
`DIR/source.mp4` (8-bit SDR, constant rate <= 60, progressive, shown upright, long side <= 1920, faststart) and
`DIR/ingest.json` with the seven capture checks, each with a Vietnamese reason when it warns or fails. A video that
already is all that, in H.264 / HEVC / AV1 / VP9 the run's reader decodes, is copied (its video packets unchanged,
remuxed); anything else is re-encoded once to H.264 BT.709. It makes no output of `pba run` and lives outside the
tables' code digest (`stages.code_digest`, as the run's orchestration, Answer 90)."""

from __future__ import annotations

import json
import logging
import math
import os
import re
import shutil
import subprocess
import time
from dataclasses import dataclass
from fractions import Fraction
from functools import lru_cache
from pathlib import Path
from typing import Any

import numpy as np

from .config import Config, ensure_config, load_config

log = logging.getLogger(__name__)

OUT_NAME, DOC_NAME = "source.mp4", "ingest.json"
CHECKS = ("duration", "resolution", "fps", "bitrate", "light", "court", "stable")  # SPEC v2.27, in this order
RATES = tuple(Fraction(r) for r in ("24000/1001", "24", "25", "30000/1001", "30", "48", "50", "60000/1001", "60", "100",
                                     "120000/1001", "120", "240"))  # fmt: skip  # the standard rates (SPEC v2.27)
VFR_SHARE, VFR_OFF = 0.01, 0.10  # variable: > 1 % of the intervals off 1 / nominal by > 10 % of it or 1.5 ticks (100)
NEAR_MEDIAN = 0.05  # the intervals the median is refined with: within 5 % of it or 1.5 time-base ticks (Question 99)
COPY_CODECS = ("h264", "hevc", "av1", "vp9")  # copied when all else conforms and OpenCV decodes the first frame (106)
SAME_VIEW, VIEW_WIDTH = 0.1, 640  # `stable` (103): a pair is one view from this phase-correlation response, at 640 px
LUMA = np.array([0.114, 0.587, 0.299])  # BT.601 luma of a BGR pixel, as OpenCV's grey
HDR_TRANSFERS = ("smpte2084", "arib-std-b67")  # PQ, HLG: tone-mapped; a 10-bit SDR source only loses its bits
TONEMAP = ("zscale=t=linear:npl=100,format=gbrpf32le,zscale=p=bt709,tonemap=tonemap=hable:desat=0,"
           "zscale=t=bt709:m=bt709:r=tv,format=yuv420p")  # fmt: skip
BT709 = ["-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709", "-color_range", "tv"]
FILM = "đặt camera cố định phía sau đường cuối sân, trên cao, thấy trọn cả sân (docs/CAMERA_SETUP.md)"


class IngestError(ValueError):
    """The file is no video ffprobe can read, or ffmpeg could not write the output (a Vietnamese message)."""


@dataclass(frozen=True)
class Source:
    path: Path
    index: int  # the video stream's index in the file
    codec: str
    pix_fmt: str
    width: int  # shown (a ±90° rotation tag swaps the stored sides)
    height: int
    rotation: int
    rate: Fraction  # nominal
    vfr: bool
    hdr: bool
    tone_map: bool  # PQ or HLG
    interlaced: bool  # a field order other than progressive / unknown
    duration_s: float
    video_bps: float | None
    audio: str | None  # the first audio stream's codec

    def doc(self) -> dict[str, Any]:
        return {"name": self.path.name, "bytes": self.path.stat().st_size, "codec": self.codec, "width": self.width,
                "height": self.height, "rotation": self.rotation, "fps": round(float(self.rate), 6), "vfr": self.vfr,
                "hdr": self.hdr, "interlaced": self.interlaced, "duration_s": round(self.duration_s, 3)}  # fmt: skip


def tool(name: str) -> str:
    found = shutil.which(name)
    if found is None:
        raise IngestError(f"Không tìm thấy {name}: cài ffmpeg (kèm ffprobe) rồi chạy lại.")
    return found


def ffprobe(path: Path, *args: str) -> str:
    done = subprocess.run([tool("ffprobe"), "-v", "error", *args, str(path)], capture_output=True, encoding="utf-8",
                          errors="replace")  # fmt: skip
    if done.returncode != 0:
        raise IngestError(f"Không đọc được tệp {path.name} như một video: {done.stderr.strip()[-200:]}")
    return done.stdout


def nearest_rate(rate: float) -> Fraction:
    return min(RATES, key=lambda r: abs(float(r) - rate))


def nominal_rate(times: np.ndarray, fallback: float, tick: float = 0.0) -> tuple[Fraction, bool]:
    """(the standard rate nearest 1 / the median interval of the packets' timestamps, variable). The median is refined
    by the mean of the intervals within NEAR_MEDIAN of it or 1.5 ticks of the time base: a container's millisecond
    timestamps alternate 33 / 34 ms (29.97, not 30), and a second rate (a phone going 30 -> 24 in low light) stays out."""
    gaps = np.diff(np.sort(np.asarray(times, dtype=float)))
    gaps = gaps[gaps > 0]
    if len(gaps) < 2:
        return nearest_rate(fallback), False
    med = float(np.median(gaps))
    rate = nearest_rate(1.0 / float(gaps[np.abs(gaps - med) <= max(NEAR_MEDIAN * med, 1.5 * tick)].mean()))
    step = 1.0 / float(rate)
    return rate, bool(np.mean(np.abs(gaps - step) > max(VFR_OFF * step, 1.5 * tick)) > VFR_SHARE)


def output_rate(rate: Fraction, max_fps: int) -> Fraction:
    """The nominal rate if <= max_fps, else divided by the smallest whole number that brings it there."""
    return rate if rate <= max_fps else rate / math.ceil(rate / max_fps)


def rotation_of(stream: dict) -> int:
    for side in stream.get("side_data_list") or []:
        if "rotation" in side:
            return int(round(float(side["rotation"])))
    return int(float((stream.get("tags") or {}).get("rotate", 0) or 0))


def bit_depth(stream: dict) -> int:
    """`bits_per_raw_sample`, else the depth a pixel format names before its byte order (yuv420p10le, p010le: 10;
    nv12, yuvj420p: 8; a wider format such as rgb48le counts as 16)."""
    raw = str(stream.get("bits_per_raw_sample") or "")
    found = re.search(r"(\d+)(?:le|be)$", str(stream.get("pix_fmt") or ""))
    return int(raw) if raw.isdigit() else min(16, int(found.group(1)[-2:])) if found else 8


def fraction(text: Any, default: Fraction) -> Fraction:
    """ffprobe's rate ("30000/1001"); "0/0" and the like give `default`."""
    try:
        value = Fraction(str(text))
    except (ValueError, ZeroDivisionError):
        return default
    return value if value > 0 else default


def seconds(*values: Any) -> float:
    """The first positive number of ffprobe's durations ("N/A" and missing skipped), else 0."""
    for x in values:
        try:
            if float(x) > 0:
                return float(x)
        except (TypeError, ValueError):
            continue
    return 0.0


def video_bitrate(v: dict, streams: list[dict], fmt: dict, path: Path, duration: float) -> float | None:
    if str(v.get("bit_rate") or "").isdigit():
        return float(v["bit_rate"])
    total = float(fmt["bit_rate"]) if str(fmt.get("bit_rate") or "").isdigit() else None
    total = total if total else (path.stat().st_size * 8 / duration if duration > 0 else None)
    others = sum(float(s["bit_rate"]) for s in streams if s is not v and str(s.get("bit_rate") or "").isdigit())
    return total - others if total else None


def probe_source(path: Path) -> Source:
    d = json.loads(ffprobe(path, "-show_streams", "-show_format", "-of", "json") or "{}")
    streams, fmt = d.get("streams", []), d.get("format", {})
    v = next((s for s in streams if s.get("codec_type") == "video"
              and not (s.get("disposition") or {}).get("attached_pic")), None)  # fmt: skip
    if v is None:
        raise IngestError(f"Tệp {path.name} không có hình video.")
    out = ffprobe(path, "-select_streams", str(v["index"]), "-show_entries", "packet=pts_time", "-of", "csv=p=0")
    times = np.array([float(x.strip(",")) for x in out.split() if x.strip(",") not in ("", "N/A")])
    fallback = float(fraction(v.get("avg_frame_rate"), fraction(v.get("r_frame_rate"), Fraction(30))))
    rate, vfr = nominal_rate(times, fallback, float(fraction(v.get("time_base"), Fraction(0))))
    rotation = rotation_of(v)
    w, h = int(v["width"]), int(v["height"])
    w, h = (h, w) if abs(rotation) % 180 == 90 else (w, h)
    span = float(np.ptp(times)) + 1.0 / float(rate) if len(times) > 1 else 0.0  # a raw stream has no duration
    duration = seconds(fmt.get("duration"), v.get("duration")) or span
    tone = v.get("color_transfer") in HDR_TRANSFERS
    return Source(path=path, index=int(v["index"]), codec=str(v.get("codec_name")), pix_fmt=str(v.get("pix_fmt")),
                  width=w, height=h, rotation=rotation, rate=rate, vfr=vfr, hdr=tone or bit_depth(v) > 8, tone_map=tone,
                  interlaced=str(v.get("field_order") or "unknown") not in ("progressive", "unknown"),
                  duration_s=duration, video_bps=video_bitrate(v, streams, fmt, path, duration),
                  audio=next((s.get("codec_name") for s in streams if s.get("codec_type") == "audio"), None))  # fmt: skip


def copyable(src: Source, ing: Config) -> bool:
    """SPEC v2.28 (Answer 106), all but the decode test: H.264 / HEVC / AV1 / VP9, yuv420p 8-bit SDR, progressive,
    constant rate, untagged, long side and rate within the output's limits."""
    return (src.codec in COPY_CODECS and src.pix_fmt == "yuv420p" and not src.hdr and not src.interlaced
            and not src.vfr and src.rotation == 0 and max(src.width, src.height) <= int(ing.long_side_px)
            and src.rate <= int(ing.max_fps))  # fmt: skip


def first_frame_decodes(path: Path) -> bool:
    """The run's reader (OpenCV) decodes the video's first frame: its Windows wheel reads AV1, its Linux one does not."""
    import cv2

    cap = cv2.VideoCapture(str(path))
    try:
        ok, img = cap.read()
    finally:
        cap.release()
    return bool(ok) and img is not None and img.size > 0


def conformant(src: Source, ing: Config) -> bool:
    """SPEC v2.28: copied, not re-encoded."""
    return copyable(src, ing) and first_frame_decodes(src.path)


def out_size(width: int, height: int, long_side: int) -> tuple[int, int]:
    """Long side at most `long_side`, aspect kept, both sides even."""
    f = min(1.0, long_side / max(width, height))
    return max(2, int(round(width * f / 2)) * 2), max(2, int(round(height * f / 2)) * 2)


@lru_cache(maxsize=1)
def has_zscale() -> bool:
    got = subprocess.run([tool("ffmpeg"), "-hide_banner", "-filters"], capture_output=True, encoding="utf-8",
                         errors="replace").stdout  # fmt: skip
    return " zscale " in got


def ffmpeg_args(src: Source, ing: Config, rate: Fraction, part: Path) -> tuple[list[str], bool]:
    """(the ffmpeg command, re-encoded): a copy remuxed with +faststart (HEVC tagged hvc1, as players expect), or the
    one re-encode (the rotation applied by ffmpeg's autorotate, deinterlaced one frame per frame, HDR tone-mapped,
    scaled, constant rate, H.264 yuv420p tagged BT.709)."""
    audio = ["-c:a", "copy"] if src.audio == "aac" else ["-c:a", "aac", "-b:a", f"{int(ing.audio_kbps)}k"]
    head = [tool("ffmpeg"), "-v", "error", "-y", "-i", str(src.path), "-map", f"0:{src.index}", "-map", "0:a:0?"]
    tail = [*audio, "-movflags", "+faststart", "-f", "mp4", str(part)]
    if conformant(src, ing):
        return [*head, "-c:v", "copy", *(["-tag:v", "hvc1"] if src.codec == "hevc" else []), *tail], False
    w, h = out_size(src.width, src.height, int(ing.long_side_px))
    chain = ["bwdif=mode=send_frame"] if src.interlaced else []
    chain += [f"fps={rate.numerator}/{rate.denominator}"]
    if src.tone_map and not has_zscale():
        log.warning("ffmpeg has no zscale filter: %s is converted without tone mapping", src.path.name)
    chain += ([TONEMAP, f"scale={w}:{h}"] if src.tone_map and has_zscale()
              else [f"scale={w}:{h}:out_color_matrix=bt709:out_range=tv", "format=yuv420p"])  # fmt: skip
    video = ["-vf", ",".join(chain), "-c:v", "libx264", "-preset", "veryfast", "-crf", str(int(ing.crf)), "-pix_fmt",
             "yuv420p", *BT709]  # fmt: skip
    return [*head, *video, *tail], True


def write_output(src: Source, video: Path, ing: Config, rate: Fraction) -> dict[str, Any]:
    part = video.with_name(video.name + ".part")
    cmd, reencoded = ffmpeg_args(src, ing, rate, part)
    done = subprocess.run(cmd, capture_output=True, encoding="utf-8", errors="replace")
    if done.returncode != 0 or not part.is_file():
        part.unlink(missing_ok=True)
        raise IngestError(f"ffmpeg không chuyển được video: {done.stderr.strip()[-300:]}")
    os.replace(part, video)
    d = json.loads(ffprobe(video, "-select_streams", "v:0", "-show_entries", "stream=codec_name,width,height,nb_frames"
                           ":format=duration", "-of", "json"))  # fmt: skip
    s = d["streams"][0]
    frames = int(s.get("nb_frames") or 0) or len(ffprobe(video, "-select_streams", "v:0", "-show_entries",
                                                         "packet=pts_time", "-of", "csv=p=0").split())  # fmt: skip
    return {"path": OUT_NAME, "codec": s.get("codec_name"), "width": int(s["width"]), "height": int(s["height"]),
            "fps": round(float(rate), 6), "frames": frames, "duration_s": round(float(d["format"]["duration"]), 3),
            "reencoded": reencoded}  # fmt: skip


def court_samples(video: Path, frames: int, n: int, cfg: Config) -> tuple[list[np.ndarray], list[np.ndarray | None]]:
    """The frames at (i + ½) / n of the video's length and the court model's (14, 3) keypoints on each (None: none)."""
    import cv2

    from .detect.court import CourtDetector
    from .detect.device import resolve_device

    cap, images = cv2.VideoCapture(str(video)), []
    try:
        for i in range(n):
            cap.set(cv2.CAP_PROP_POS_FRAMES, int((i + 0.5) / n * frames))
            ok, img = cap.read()
            if ok:
                images.append(img)
    finally:
        cap.release()
    if not images:
        return [], []
    h, w = images[0].shape[:2]
    return images, CourtDetector(cfg, resolve_device("auto"), (w, h))(images)


def check(cid: str, level: str, value: Any, limit: Any, message: str = "") -> dict[str, Any]:
    return {"id": cid, "level": level, "value": value, "limit": limit,
            "message": message if level in ("warn", "fail") else ""}  # fmt: skip


def band(value: float, fail_below: float, warn_below: float) -> str:
    return "fail" if value < fail_below else "warn" if value < warn_below else "ok"


def capture_checks(src: Source, rate: Fraction, images: list, kps: list, cfg: Config) -> list[dict[str, Any]]:
    """The first four from the source, `light`, `court`, `stable` from the output's samples (skip without them)."""
    ing = cfg.ingest
    lo, hi = (float(x) for x in ing.duration_s)
    d = round(src.duration_s, 1)
    long = f"Video dài {d / 3600:.1f} giờ: tối đa {hi / 3600:g} giờ. Hãy gửi từng trận một."
    short = f"Video chỉ dài {d:g} giây: cần ít nhất {lo:g} giây. Hãy quay trọn ít nhất một pha bóng."
    out = [check("duration", "fail" if d < lo or d > hi else "ok", d, [lo, hi], short if d < lo else long)]
    side, (s_fail, s_warn) = min(src.width, src.height), ing.short_side_px
    level = band(side, s_fail, s_warn)
    small = (f"Video {src.width}×{src.height} quá nhỏ: cạnh ngắn cần ít nhất {s_fail} điểm ảnh. Hãy quay 1080p."
             if level == "fail" else f"Video {src.width}×{src.height}: nên quay 1080p (Full HD) để thấy rõ bóng.")  # fmt: skip
    out.append(check("resolution", level, side, [s_fail, s_warn], small))
    fps, (f_fail, f_warn) = round(float(rate), 3), ing.fps
    out.append(check("fps", band(round(fps), f_fail, f_warn), fps, [f_fail, f_warn],  # 30000/1001 is a 30
                     f"Video {fps:g} hình/giây: cần ít nhất {f_fail}, nên quay 30 hoặc 60 hình/giây để bắt kịp bóng."))  # fmt: skip
    bpp = None if not src.video_bps else round(src.video_bps / (src.width * src.height * float(src.rate)), 4)
    floor = float(ing.min_bits_per_pixel)
    out.append(check("bitrate", "skip" if bpp is None else "warn" if bpp < floor else "ok", bpp, floor,
                     f"Video bị nén mạnh ({bpp} bit mỗi điểm ảnh): hình sẽ nhòe khi bóng bay nhanh. Hãy gửi tệp gốc "
                     "từ máy quay, không gửi bản đã nén qua mạng xã hội."))  # fmt: skip
    return out + sample_checks(images, kps, cfg)


def sample_checks(images: list, kps: list, cfg: Config) -> list[dict[str, Any]]:
    from .detect.court import court_usable

    ing, kp_conf, min_kps = cfg.ingest, float(cfg.court.kp_conf), int(cfg.court.min_kps)
    dark, bright = (float(x) for x in ing.light)
    lumas = [float(img.reshape(-1, 3).mean(axis=0) @ LUMA) if img.ndim == 3 else float(img.mean()) for img in images]
    luma = round(float(np.mean(lumas)), 1) if images else None
    light = "skip" if luma is None else "warn" if luma < dark or luma > bright else "ok"
    say = (f"Hình quá tối (độ sáng {luma}/255): hãy quay ở sân đủ đèn, tránh ngược sáng."
           if luma is not None and luma < dark else f"Hình quá sáng (độ sáng {luma}/255): tránh quay ngược nắng.")  # fmt: skip
    out = [check("light", light, luma, [dark, bright], say)]
    n, (c_fail, c_warn) = int(ing.court_frames), ing.court_found
    found = [k for k in kps if court_usable(k, kp_conf, min_kps)]
    level = "skip" if not images else band(len(found), c_fail, c_warn)
    out.append(check("court", level, None if not images else len(found), [c_fail, c_warn],
                     f"Chỉ thấy rõ sân trong {len(found)}/{n} khung hình kiểm tra: {FILM}."))  # fmt: skip
    seen = [img for img, k in zip(images, kps, strict=False) if court_usable(k, kp_conf, min_kps)]
    return [*out, stable_check(seen, [float(x) for x in ing.stable_pct])]


def views(images: list[np.ndarray], warn_pct: float) -> tuple[np.ndarray, np.ndarray]:
    """(same view, shift % of the diagonal) for every pair of the samples: grey, 640 px wide, OpenCV `phaseCorrelate`
    with a Hanning window; one view when the response is >= SAME_VIEW and the shift <= the warn limit (SPEC v2.28).
    Every sample takes the first one's size (a stream that changes its size midway is still compared, not a crash)."""
    import cv2

    h0, w0 = images[0].shape[:2]
    size, greys = (VIEW_WIDTH, max(2, round(h0 * VIEW_WIDTH / w0))), []
    for img in images:
        g = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY) if img.ndim == 3 else img
        greys.append(cv2.resize(g, size, interpolation=cv2.INTER_AREA).astype(np.float32))
    n, (h, w) = len(greys), greys[0].shape
    win, diag = cv2.createHanningWindow((w, h), cv2.CV_32F), math.hypot(w, h)
    same, shift = np.eye(n, dtype=bool), np.zeros((n, n))
    for i in range(n):
        for j in range(i + 1, n):
            (dx, dy), response = cv2.phaseCorrelate(greys[i], greys[j], win)
            shift[i, j] = shift[j, i] = 100.0 * math.hypot(dx, dy) / diag
            same[i, j] = same[j, i] = response >= SAME_VIEW and shift[i, j] <= warn_pct
    return same, shift


def stable_check(seen: list[np.ndarray], limits: list[float]) -> dict[str, Any]:
    """Answer 103 on the samples where the court is found: the reference is the sample with the most same-view partners
    (earliest on a tie); `value` the largest shift in its view; `others` the samples outside it. fail: >= 2 others;
    warn: one, or `value` > the ok limit. A view that comes back between two of the reference's is a cut or an edit;
    anything else is a camera that moved or was held in hand."""
    ok_pct, warn_pct = limits
    if len(seen) < 2:
        return check("stable", "skip", None, limits)
    same, shift = views(seen, warn_pct)
    ref = int(np.argmax(same.sum(axis=1)))
    mine = np.flatnonzero(same[ref])
    value, others = round(float(shift[ref, mine].max()), 2), np.flatnonzero(~same[ref])
    level = "fail" if len(others) >= 2 else "warn" if len(others) or value > ok_pct else "ok"
    seen_other = f"{len(others)}/{len(seen)} khung hình kiểm tra thấy góc nhìn khác"
    if any(mine.min() < i < mine.max() for i in others):
        say = (f"Video có đoạn cắt ghép hoặc đổi góc quay ({seen_other}): hãy gửi video gốc quay liền một mạch từ một "
               "camera cố định, chưa qua chỉnh sửa.")  # fmt: skip
    else:
        how = [f"lệch {value}% đường chéo hình"] if len(mine) > 1 else []  # a reference alone in its view: no shift
        say = (f"Camera bị xê dịch hoặc cầm tay ({', '.join(how + ([seen_other] if len(others) else []))}): hãy đặt "
               "camera trên giá cố định, không cầm tay, tắt chống rung.")  # fmt: skip
    return check("stable", level, value, limits, say)


def verdict(checks: list[dict[str, Any]]) -> str:
    levels = {c["level"] for c in checks}
    return "fail" if "fail" in levels else "warn" if "warn" in levels else "ok"


def as_config(config: Config | dict | str | Path | None) -> Config:
    return load_config(config) if isinstance(config, (str, Path)) else ensure_config(config)


def write_atomic(doc: dict, path: Path) -> None:
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, path)


def ingest(src: str | Path, out_dir: str | Path, config: Config | dict | str | Path | None = None) -> dict[str, Any]:
    """`out_dir/source.mp4` and `out_dir/ingest.json` (returned). A source that fails `duration` is not transcoded (its
    `out` fields null but the path); `light`, `court` and `stable` read the output's samples."""
    t0, cfg, out_dir = time.perf_counter(), as_config(config), Path(out_dir)
    (out_dir / DOC_NAME).unlink(missing_ok=True)  # never beside another source's output: written last, when all is done
    source = probe_source(Path(src))
    out_dir.mkdir(parents=True, exist_ok=True)
    rate, video = output_rate(source.rate, int(cfg.ingest.max_fps)), out_dir / OUT_NAME
    out: dict[str, Any] = dict.fromkeys(("codec", "width", "height", "fps", "frames", "duration_s", "reencoded"))
    out = {"path": OUT_NAME, **out}
    images, kps = [], []
    lo, hi = (float(x) for x in cfg.ingest.duration_s)
    if lo <= round(source.duration_s, 1) <= hi:
        out = write_output(source, video, cfg.ingest, rate)
        images, kps = court_samples(video, out["frames"], int(cfg.ingest.court_frames), cfg)
        if not images:  # the checks of the picture would all be skipped: no verdict without them
            raise IngestError(f"Không đọc được hình nào từ {OUT_NAME} vừa tạo: hãy gửi lại video gốc.")
    else:
        video.unlink(missing_ok=True)  # an earlier ingest's output never passes for this source's
    checks = capture_checks(source, rate, images, kps, cfg)
    doc = {"version": 1, "src": source.doc(), "out": out, "checks": checks, "verdict": verdict(checks),
           "seconds": round(time.perf_counter() - t0, 1)}  # fmt: skip
    write_atomic(doc, out_dir / DOC_NAME)
    return doc
