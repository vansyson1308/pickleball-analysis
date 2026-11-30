"""Atomic ball-only enrichment of a saved stream; every other JSON byte is retained."""

from __future__ import annotations

import gzip
import hashlib
import json
import re
import tempfile
import time
from collections.abc import Iterable
from pathlib import Path

import numpy as np
from scipy.optimize import linear_sum_assignment

from ..config import Config
from ..types import Box
from .detections import DETECTIONS_FILE, _boxes


def replace_balls(line: str, balls: list[Box]) -> tuple[str, str]:
    """Return the replaced line and its byte-preserved non-ball portion."""
    match = re.search(r'"balls"\s*:\s*', line)
    if match is None:
        raise ValueError("saved detection has no balls field")
    start = match.end()
    _, end = json.JSONDecoder().raw_decode(line, start)
    value = json.dumps(_boxes(balls, exact_conf=True), separators=(",", ":"), allow_nan=False)
    replaced = line[:start] + value + line[end:]
    return replaced, line[:start] + line[end:]


def merge_ball_stream(path: Path, predictions: Iterable[tuple[int, list[Box]]], confident: float) -> dict:
    """Consume predictions in saved frame order, verify, then replace atomically.

    Any missing/extra frame, invalid prediction or interrupted inference leaves the source untouched.
    Strong-box agreement is measured after the saved format's coordinate rounding.
    """
    before, after = hashlib.sha256(), hashlib.sha256()
    canonical_before, canonical_after = hashlib.sha256(), hashlib.sha256()
    report = dict(frames=0, old_confident=0, new_confident=0, matched_confident=0, max_shift_px=0.0, stored_boxes=0)
    stream = iter(predictions)
    with tempfile.NamedTemporaryFile(dir=path.parent, suffix=".jsonl.gz", delete=False) as handle:
        temporary = Path(handle.name)
    try:
        with (
            gzip.open(path, "rt", encoding="utf-8", newline="") as source,
            temporary.open("wb", buffering=1 << 20) as raw,
        ):
            with gzip.GzipFile(filename="", mode="wb", fileobj=raw, mtime=0) as destination:
                for line in source:
                    record = json.loads(line)
                    item = next(stream, None)
                    if item is None or item[0] != record["frame"]:
                        raise ValueError(f"ball refresh frame mismatch at {record['frame']}")
                    new_line, nonball = replace_balls(line, item[1])
                    new_record = json.loads(new_line)
                    _, new_nonball = replace_balls(new_line, [])
                    before.update(nonball.encode("utf-8"))
                    after.update(new_nonball.encode("utf-8"))
                    old_boxes = np.array([b for b in record.pop("balls") if b[4] >= confident]).reshape(-1, 5)
                    all_boxes = new_record.pop("balls")
                    if record != new_record:
                        raise ValueError("ball refresh changed a non-ball field")
                    new_boxes = np.array([b for b in all_boxes if b[4] >= confident]).reshape(-1, 5)
                    for digest, data in ((canonical_before, record), (canonical_after, new_record)):
                        digest.update((json.dumps(data, sort_keys=True, separators=(",", ":")) + "\n").encode())
                    if len(old_boxes) and len(new_boxes):
                        old_xy, new_xy = (
                            (old_boxes[:, :2] + old_boxes[:, 2:4]) / 2,
                            (new_boxes[:, :2] + new_boxes[:, 2:4]) / 2,
                        )
                        distance = np.linalg.norm(old_xy[:, None] - new_xy[None], axis=2)
                        rows, cols = linear_sum_assignment(distance)
                        report["max_shift_px"] = max(report["max_shift_px"], float(distance[rows, cols].max()))
                        report["matched_confident"] += len(rows)
                    report["frames"] += 1
                    report["old_confident"] += len(old_boxes)
                    report["new_confident"] += len(new_boxes)
                    report["stored_boxes"] += len(all_boxes)
                    destination.write(new_line.encode("utf-8"))
        if next(stream, None) is not None or before.digest() != after.digest():
            raise ValueError("ball refresh has extra frames or changed non-ball bytes")
        report.update(
            nonball_raw_before=before.hexdigest(),
            nonball_raw_after=after.hexdigest(),
            nonball_before=canonical_before.hexdigest(),
            nonball_after=canonical_after.hexdigest(),
            boxes_per_frame=report["stored_boxes"] / max(1, report["frames"]),
        )
        temporary.replace(path)
        return report
    finally:
        temporary.unlink(missing_ok=True)


def refresh_balls(run_dir: Path, cfg: Config, device: str) -> dict:
    """Run only the existing object model, with the saved run's source frames and batch shape."""
    from ..detect.device import resolve_device
    from ..detect.models import resolve_path, sha256_of
    from ..detect.objects import ObjectDetector
    from .reader import iter_frames, prefetch, probe

    run = json.loads((run_dir / "run.json").read_text(encoding="utf-8"))
    info = probe(run["video"])
    cfg.detect.batch = int(run["batch"])
    cfg.objects.imgsz = int(re.search(r"objects=(\d+)", run["imgsz"]).group(1))
    start = time.perf_counter()
    detector = ObjectDetector(cfg, resolve_device(device), (info.width, info.height))
    frames = iter_frames(run["video"], run.get("start_s"), run.get("end_s"), run.get("frame_stride", 1))

    def predictions():
        batch, last_report, count = [], start, 0
        for item in prefetch(frames, cfg.video.prefetch):
            batch.append(item)
            if len(batch) < cfg.detect.batch:
                continue
            for (frame, _, _), result in zip(batch, detector([i[2] for i in batch]), strict=True):
                yield frame, result.balls
            count += len(batch)
            batch = []
            now = time.perf_counter()
            if now - last_report >= 30:
                print(f"ball-only {run_dir.parent.name}: {count} frames / {now - start:.1f} s", flush=True)
                last_report = now
        if batch:
            for (frame, _, _), result in zip(batch, detector([i[2] for i in batch]), strict=True):
                yield frame, result.balls

    # Keep GPU inference moving while the consumer verifies and compresses the saved JSON.
    report = merge_ball_stream(run_dir / DETECTIONS_FILE, prefetch(predictions(), cfg.detect.batch * 2), cfg.ball.conf)
    report.update(
        seconds=time.perf_counter() - start,
        device=device,
        precision=detector.predict.note,
        imgsz=detector.imgsz,
        batch=cfg.detect.batch,
        storage_floor=cfg.objects.ball_store_conf,
        confident_floor=cfg.ball.conf,
        weights_sha256=sha256_of(resolve_path(cfg.objects.weights)),
    )
    (run_dir / "ball_refresh.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report
