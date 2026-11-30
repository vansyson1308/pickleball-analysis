"""Save / load the FrameDetections stream as gzipped JSON lines (no pickles), so analysis can be re-run
without inference (`pba reanalyze DIR`)."""

from __future__ import annotations

import gzip
import json
from collections.abc import Iterable, Iterator
from pathlib import Path

import numpy as np

from ..types import Box, FrameDetections

DETECTIONS_FILE = "detections.jsonl.gz"


def _boxes(boxes: list[Box], *, exact_conf: bool = False) -> list[list[float]]:
    # Faint evidence just below the activity threshold must not round into confident evidence.
    return [
        [round(b.x1, 2), round(b.y1, 2), round(b.x2, 2), round(b.y2, 2), b.conf if exact_conf else round(b.conf, 4)]
        for b in boxes
    ]


def _to_record(fd: FrameDetections) -> dict:
    return {
        "frame": fd.frame,
        "t": fd.t,
        "court_kps": None if fd.court_kps is None else np.round(np.asarray(fd.court_kps, float), 3).tolist(),
        "persons": _boxes(fd.persons),
        "balls": _boxes(fd.balls, exact_conf=True),
        "paddles": _boxes(fd.paddles),
        "pose": None
        if fd.pose is None
        else {str(k): np.asarray(v, float).round(3).tolist() for k, v in fd.pose.items()},
        "appearance": None
        if fd.appearance is None
        else [None if a is None else np.asarray(a, float).round(3).tolist() for a in fd.appearance],
    }


def save_detections(stream: Iterable[FrameDetections], path: str | Path) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(path, "wt", encoding="utf-8") as handle:
        for fd in stream:
            handle.write(json.dumps(_to_record(fd), separators=(",", ":")) + "\n")
    return path


def load_detections(path: str | Path) -> Iterator[FrameDetections]:
    with gzip.open(Path(path), "rt", encoding="utf-8") as handle:
        for line in handle:
            if not line.strip():
                continue
            r = json.loads(line)
            yield FrameDetections(
                frame=int(r["frame"]),
                t=float(r["t"]),
                court_kps=None if r["court_kps"] is None else np.asarray(r["court_kps"], dtype=float),
                persons=[Box(*b) for b in r["persons"]],
                balls=[Box(*b) for b in r["balls"]],
                paddles=[Box(*b) for b in r["paddles"]],
                pose=None if r.get("pose") is None else {int(k): np.asarray(v, float) for k, v in r["pose"].items()},
                appearance=None
                if r.get("appearance") is None
                else [None if a is None else np.asarray(a, float) for a in r["appearance"]],
            )
