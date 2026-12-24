"""Top-down COCO-17 pose on player crops around the ball: a frozen input, `pose.parquet` (SPEC 5.6 v2.10, 5.8).

Runs once per clip (`pba pose RUN --video VIDEO`); `--technique` then adds only the frames the technique checks read
that are still missing (`technique.checks.technique_targets`), tagged so the event code never reads them (M6 round 1).
The event code's frames are every frame where the ball path (the run's ball rows)
is within a player's reach in the image, ± `pose.window_s` (at least ± 8 frames): not keyed to the event code's candidates,
so a change of the typing never needs the pose again. (Adding every raw ball detection posed 48 % more crops on Orlando
for 0.5 % of the candidates.) A player is posed where a detection box carries his tracked foot point (one box, one player).
"""

from __future__ import annotations

import queue
import threading
import time
from collections.abc import Iterator
from contextlib import closing

import numpy as np
import pandas as pd

from ..config import Config
from ..types import FrameDetections
from .models import ensure_pretrained, load_yolo

KEYPOINTS = 17  # COCO-17: 5/6 shoulders, 7/8 elbows, 9/10 wrists (left/right)
BATCH = 32  # crops per forward pass (64 is no faster on a GTX 1650)
MARGIN = 1.25  # crop side over the longer box side: room for the arms and the paddle
MATCH_IOU = 0.5  # the posed person is the detection that overlaps the player's box this much (SPEC 5.8: box IoU)
MIN_HALF = 8  # frames posed at least before and after the ball is in reach (ACCEPTANCE M3 round 6 A)


def player_boxes(players: pd.DataFrame, stream: list[FrameDetections], cfg: Config) -> pd.DataFrame:
    """The detection box of every players row: the box whose foot is the row's tracked foot point (within the foot
    measurement tolerance). A box that two rows claim is nobody's; interpolated rows have no box and are not posed."""
    tolerance = 1.96 * cfg.players.meas_sigma_px  # 97 % of rows on D-PUB carry their box's foot exactly
    by_frame = {fd.frame: fd.persons for fd in stream}
    rows = []
    for frame, group in players.dropna(subset=["u", "v"]).groupby("frame"):
        boxes = by_frame.get(int(frame), [])
        if not boxes:
            continue
        feet = np.array([b.foot for b in boxes])
        dist = np.hypot(feet[None, :, 0] - group.u.to_numpy()[:, None], feet[None, :, 1] - group.v.to_numpy()[:, None])
        claims = dist <= tolerance
        shared = claims.sum(axis=0) > 1
        for i, r in enumerate(group.itertuples()):
            k = int(np.argmin(np.where(claims[i] & ~shared, dist[i], np.inf)))
            if claims[i, k] and not shared[k]:
                b = boxes[k]
                rows.append((int(frame), r.player_id, b.x1, b.y1, b.x2, b.y2))
    return pd.DataFrame(rows, columns=["frame", "player_id", "x1", "y1", "x2", "y2"])


def pose_targets(points: pd.DataFrame, boxes: pd.DataFrame, fps: float, cfg: Config) -> pd.DataFrame:
    """(frame, player) pairs to pose: a ball point inside the player's box grown by his reach, ± window_s."""
    reach = cfg.hits.max_player_dist_m / cfg.players.cut_height_m[0]  # reach per metre of body height
    joined = boxes.merge(points[["frame", "u", "v"]], on="frame")
    grow = (joined.y2 - joined.y1) * reach
    near = joined[
        joined.u.between(joined.x1 - grow, joined.x2 + grow) & joined.v.between(joined.y1 - grow, joined.y2 + grow)
    ]
    half = max(MIN_HALF, round(cfg.pose.window_s * fps))
    wanted = {(f + d, pid) for f, pid in zip(near.frame, near.player_id, strict=True) for d in range(-half, half + 1)}
    keep = pd.DataFrame(sorted(wanted), columns=["frame", "player_id"])
    return keep.merge(boxes, on=["frame", "player_id"]).sort_values(["frame", "player_id"]).reset_index(drop=True)


def stream_pose(stream: list[FrameDetections], players: pd.DataFrame, ball: pd.DataFrame, fps: float, cfg: Config,
                boxes: pd.DataFrame | None = None):  # fmt: skip
    """The `pose` table from the stream's own keypoints (SPEC 4.1: `FrameDetections.pose`, person index -> COCO-17),
    chosen as `pba pose` chooses its targets (the player's detection box, the ball in his reach), from the ball rows
    given - in the analysis the 2-D track before the contacts, where `pba pose` reads the run's final ball."""
    boxes = player_boxes(players, stream, cfg) if boxes is None else boxes
    targets = pose_targets(ball.dropna(subset=["u", "v"]), boxes, fps, cfg) if len(boxes) else boxes
    return stream_rows(stream, targets, "stream")


def stream_rows(stream: list[FrameDetections], targets: pd.DataFrame, source: str) -> pd.DataFrame:
    """Pose rows of the targets (frame, player_id, box) from the stream's keypoints of the target's box."""
    by_frame = {fd.frame: fd for fd in stream if fd.pose}
    rows = []
    for r in targets.itertuples():
        fd = by_frame.get(int(r.frame))
        if fd is None:
            continue
        k = next((i for i, b in enumerate(fd.persons) if (b.x1, b.y1, b.x2, b.y2) == (r.x1, r.y1, r.x2, r.y2)), None)
        if k is not None and fd.pose.get(k) is not None:
            rows.append(dict(frame=int(r.frame), player_id=r.player_id, kp=np.asarray(fd.pose[k], float).ravel(),
                             source=source))  # fmt: skip
    return pd.DataFrame(rows, columns=["frame", "player_id", "kp", "source"])


def crop(
    image: np.ndarray, box: tuple[float, float, float, float], size_px: int
) -> tuple[np.ndarray, np.ndarray, float]:
    """Square crop around a person box grown by MARGIN, resized to `size_px` so a batch is one tensor; returns the
    crop, its origin in the frame and its side in frame pixels."""
    import cv2

    x1, y1, x2, y2 = box
    cx, cy, side = (x1 + x2) / 2, (y1 + y2) / 2, MARGIN * max(x2 - x1, y2 - y1)
    h, w = image.shape[:2]
    left, top = int(round(cx - side / 2)), int(round(cy - side / 2))
    size = max(2, int(round(side)))
    out = np.zeros((size, size, 3), dtype=image.dtype)
    sx, sy, ex, ey = max(0, left), max(0, top), min(w, left + size), min(h, top + size)
    if ex > sx and ey > sy:
        out[sy - top : ey - top, sx - left : ex - left] = image[sy:ey, sx:ex]
    return cv2.resize(out, (size_px, size_px), interpolation=cv2.INTER_AREA), np.array([left, top], float), float(size)


def open_video(video: str, size: tuple[int, int], hw: bool = False):
    """A capture of the run's video and its back-end. FFmpeg by default (the same pixels on every platform); `hw` asks
    for Media Foundation hardware decoding (Windows; its pixels differ by colour conversion, so a pose made with it is
    only reproducible with it). Refuses a video that does not open or whose frame size is not the run's. An AV1 source
    is decoded by ffmpeg's dav1d when its frames are OpenCV's FFmpeg back end's, pixel for pixel (`io.decode`)."""
    import cv2

    from ..io.decode import pipe_frames

    pipe = None if hw else pipe_frames(video)
    if pipe is not None and pipe.size == tuple(size):
        return pipe, "ffmpeg"
    capture, backend = cv2.VideoCapture(str(video), cv2.CAP_FFMPEG), "ffmpeg"
    if hw and hasattr(cv2, "CAP_MSMF"):
        capture.release()
        params = [cv2.CAP_PROP_HW_ACCELERATION, cv2.VIDEO_ACCELERATION_ANY]
        capture, backend = cv2.VideoCapture(str(video), cv2.CAP_MSMF, params), "msmf-hw"
    shape = (int(capture.get(cv2.CAP_PROP_FRAME_WIDTH)), int(capture.get(cv2.CAP_PROP_FRAME_HEIGHT)))
    if not capture.isOpened() or shape != tuple(size):
        capture.release()
        raise ValueError(f"{video}: cannot be read as this run's video ({backend}: frame size {shape}, run {size})")
    return capture, backend


def frames_of(capture, wanted: list[int]) -> Iterator[tuple[int, np.ndarray]]:
    """Decode the video once, yielding only the wanted frames (grab skips the rest); a video that ends before the last
    wanted frame is an error, not a shorter pose table."""
    if hasattr(capture, "frames"):  # io.decode.PipeFrames
        with closing(capture.frames(wanted)) as frames:
            yield from frames
        return
    target, current = sorted(set(wanted)), 0
    try:
        for frame in target:
            while current < frame and capture.grab():
                current += 1
            ok, image = capture.read()
            if current != frame or not ok:
                raise ValueError(f"the video ends at frame {current}, before wanted frame {frame}")
            current += 1
            yield frame, image
    finally:
        capture.release()


def crops_of(
    capture,
    by_frame: dict,
    size_px: int,
    batch: int,
    out: queue.Queue,
    failed: list,
    stop,
    save_frames: set[int] | None = None,
    cache_dir=None,
) -> None:
    """Reader thread: decode the wanted frames, crop the targets, hand over batches in frame order (None ends; an
    exception is handed to the main thread through `failed`; `stop` ends it early when the main thread fails)."""
    import cv2

    pending = []
    wanted = sorted(set(by_frame) | (save_frames or set()))
    if save_frames and cache_dir is not None:
        cache_dir.mkdir(parents=True, exist_ok=True)
    try:
        for frame, image in frames_of(capture, wanted):
            if stop.is_set():
                return
            if save_frames and cache_dir is not None and frame in save_frames:
                ok, buf = cv2.imencode(".png", image, [cv2.IMWRITE_PNG_COMPRESSION, 1])
                if ok:
                    (cache_dir / f"{frame}.png").write_bytes(buf.tobytes())
            if frame in by_frame:
                for r in by_frame[frame].itertuples():
                    box = (r.x1, r.y1, r.x2, r.y2)
                    pending.append((*crop(image, box, size_px), frame, r.player_id, box))
                if len(pending) >= batch:
                    out.put(pending)
                    pending = []
        if pending:
            out.put(pending)
    except Exception as error:  # noqa: BLE001 - re-raised by run_pose
        failed.append(error)
    finally:
        out.put(None)


def iou(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """IoU of boxes `a` (n, 4) with one box `b` (4,), xyxy."""
    w = np.clip(np.minimum(a[:, 2], b[2]) - np.maximum(a[:, 0], b[0]), 0, None)
    h = np.clip(np.minimum(a[:, 3], b[3]) - np.maximum(a[:, 1], b[1]), 0, None)
    inter = w * h
    union = (a[:, 2] - a[:, 0]) * (a[:, 3] - a[:, 1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / np.maximum(union, 1e-9)


def predict(net, crops: list[np.ndarray], targets: list[np.ndarray], device: str) -> list[np.ndarray | None]:
    """Keypoints (17, 3) in crop pixels of the person whose box best overlaps each crop's target box (IoU >=
    MATCH_IOU), else None. The Ultralytics predictor's steps (RGB, /255, one forward pass, NMS at conf 0.25 and IoU 0.7)
    for the whole batch on the GPU: same keypoints to 1e-4 px, without its per-image Python."""
    import torch
    import torchvision

    with torch.inference_mode():
        x = torch.from_numpy(np.stack(crops)).to(device).flip(-1).permute(0, 3, 1, 2).float().div_(255)
        out = net(x)[0].transpose(1, 2)  # (batch, anchors, box xywh + score + 17 x 3)
        b, a = torch.nonzero(out[..., 4] > 0.25, as_tuple=True)
        found = out[b, a]
        boxes = torch.cat([found[:, :2] - found[:, 2:4] / 2, found[:, :2] + found[:, 2:4] / 2], 1)
        keep = torchvision.ops.batched_nms(boxes, found[:, 4], b, 0.7)
        boxes, owner = boxes[keep].cpu().numpy(), b[keep].cpu().numpy()
        points = found[keep, 5:].reshape(-1, KEYPOINTS, 3).cpu().numpy()
    result = []
    for i, target in enumerate(targets):
        mine = np.flatnonzero(owner == i)
        overlap = iou(boxes[mine], target) if len(mine) else np.zeros(0)
        best = int(np.argmax(overlap)) if len(mine) else -1
        result.append(points[mine[best]].copy() if best >= 0 and overlap[best] >= MATCH_IOU else None)
    return result


def run_pose(video: str, ball, players, stream, fps: float, size, cfg: Config, device: str, hw: bool = False,
             targets: pd.DataFrame | None = None, tag: str = "", save_frames: set[int] | None = None,
             cache_dir=None):  # fmt: skip
    """Pose of the target (frame, player) pairs; returns the `pose` table, the seconds it took, the video back-end and
    the number of targets. Decoding runs in a reader thread beside the GPU; batches keep frame order. `targets` (frame,
    player_id, box) replace the ball's (`pba pose --technique`); `tag` is appended to the rows' source."""
    import torch

    started = time.perf_counter()
    torch.backends.cudnn.benchmark, torch.backends.cudnn.deterministic = False, True
    prev_threads = torch.get_num_threads()
    if str(device).startswith("cuda") and prev_threads > 2:
        torch.set_num_threads(2)
    try:
        pc, pp = cfg.pose, cfg.persons
        weights = ensure_pretrained(
            str(pc.weights), str(pp.cache_dir), str(pp.download_url), pc.sha256, pp.allow_download
        )
        model = load_yolo(weights)
        net = model.model.fuse().to(device).eval()  # what the predictor runs: Conv and BatchNorm fused
        if targets is None:
            targets = pose_targets(ball.dropna(subset=["u", "v"]), player_boxes(players, stream, cfg), fps, cfg)
        by_frame = {f: g for f, g in targets.groupby("frame")}
        batches: queue.Queue = queue.Queue(maxsize=8)
        capture, backend = open_video(video, size, hw)
        failed: list = []
        stop = threading.Event()
        reader = threading.Thread(
            target=crops_of,
            args=(capture, by_frame, int(pc.imgsz), BATCH, batches, failed, stop, save_frames, cache_dir),
        )
        reader.start()
        try:
            rows = pose_rows(batches, net, int(pc.imgsz), str(pc.weights) + tag, device)
        except BaseException:
            stop.set()  # let the reader finish its pending put and end, then re-raise
            while batches.get() is not None:
                pass
            raise
        finally:
            reader.join()
        if failed:
            raise failed[0]
        table = pd.DataFrame(rows, columns=["frame", "player_id", "kp", "source"])
        return table, time.perf_counter() - started, backend, len(targets)
    finally:
        torch.set_num_threads(prev_threads)


def pose_rows(batches: queue.Queue, net, imgsz: int, source: str, device: str) -> list[dict]:
    """Consume the reader's batches: keypoints of each target mapped back to frame pixels."""
    rows = []
    while (batch := batches.get()) is not None:
        scale = [imgsz / side for _, _, side, *_ in batch]
        boxes = [
            (np.asarray(box) - np.tile(origin, 2)) * s
            for (_, origin, _, _, _, box), s in zip(batch, scale, strict=True)
        ]
        found = predict(net, [c for c, *_ in batch], boxes, device)
        for (_, origin, _, frame, pid, _), s, kp in zip(batch, scale, found, strict=True):
            if kp is not None:
                kp[:, :2] = kp[:, :2] / s + origin
                rows.append(dict(frame=frame, player_id=pid, kp=kp.ravel().round(2).tolist(), source=source))
    return rows
