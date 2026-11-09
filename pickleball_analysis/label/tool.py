"""OpenCV frame stepper. Keyboard/pointer actions write draft labels, never QC sign-off."""

from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np
import pandas as pd

from ..config import load_config
from ..io.reader import probe
from ..io.writers import read_table
from .model import KINDS, Labels, LabelSession, sample_frames


def _tables(run_dir: str | None) -> dict:
    if not run_dir:
        return {}
    out = Path(run_dir)
    return {name: read_table(out, name) for name in ("players", "rallies", "events", "ball")}


def proposals(session: LabelSession, tables: dict) -> list[dict]:
    frame, mode = session.frame, session.mode
    table = tables.get(
        {"identity": "players", "rally": "rallies", "hit": "events", "bounce": "events", "ball": "ball"}[mode]
    )
    if table is None or table.empty:
        return []
    if mode == "rally":
        fps = session.labels.data["fps"]
        return [
            {
                "start_frame": round(r.t_start * fps),
                "end_frame": round(r.t_end * fps),
                "winner_team": None if pd.isna(r.winner_team) else r.winner_team,
                "server_id": None if pd.isna(r.server_id) else r.server_id,
            }
            for r in table[table.t_start.le(frame / fps) & table.t_end.ge(frame / fps)].itertuples()
        ]
    rows = table[table.frame == frame]
    if mode in ("hit", "bounce"):
        rows = rows[rows.type == mode]
        return [{"frame": frame, **({"player_id": r.player_id} if mode == "hit" else {})} for r in rows.itertuples()]
    return [
        {"frame": frame, "u": float(r.u), "v": float(r.v), **({"player_id": r.player_id} if mode == "identity" else {})}
        for r in rows.dropna(subset=["u", "v"]).itertuples()
    ]


def draw(image: np.ndarray, session: LabelSession, suggested: list[dict]) -> tuple[np.ndarray, float]:
    scale = min(1.0, 1280 / image.shape[1], 720 / image.shape[0])
    picture = cv2.resize(image, (round(image.shape[1] * scale), round(image.shape[0] * scale)))
    picture = cv2.copyMakeBorder(picture, 96, 76, 0, 0, cv2.BORDER_CONSTANT, value=(24, 31, 26))
    records = [r for r in session.labels.data[KINDS[session.mode]] if r.get("frame") == session.frame]
    for collection, color in ((suggested, (130, 150, 135)), (records, (100, 235, 205))):
        for record in collection:
            if "u" in record:
                point = (round(record["u"] * scale), round(record["v"] * scale) + 96)
                cv2.circle(picture, point, 6, color, 2)
                cv2.putText(
                    picture,
                    record.get("player_id", "ball"),
                    (point[0] + 9, point[1] - 8),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.55,
                    color,
                    2,
                )
    lines = [
        f"PBA LABEL | {session.mode.upper()} | frame {session.frame} | {session.frame / session.labels.data['fps']:.3f} s | player {session.player_id}",
        "1-4: A1 A2 B1 B2 | 5-6: A3 B3 | I/R/H/B/C: mode | [ ]: frame | , .: sample / second",
        "Click: foot / ball | Enter: accept proposal / mark hit or bounce | Rally: S start, a/b winner, E end",
    ]
    for i, line in enumerate(lines):
        cv2.putText(picture, line, (12, 25 + i * 25), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (230, 238, 226), 1)
    for i, line in enumerate(
        [
            session.message,
            "W: save draft | U: undo | Space: play/pause | Q: save & quit | Esc: quit without saving changes",
        ]
    ):
        cv2.putText(
            picture, line, (12, picture.shape[0] - 44 + i * 24), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (210, 230, 200), 1
        )
    return picture, scale


def run_label(
    video: str,
    out: str,
    *,
    mode: str = "identity",
    run_dir: str | None = None,
    interval_s: float | None = None,
    labeller: str | None = None,
) -> int:
    if not Path(video).is_file():
        raise FileNotFoundError(f"video not found: {video}")
    info, cfg = probe(video), load_config()
    tables = _tables(run_dir)
    rallies = tables["rallies"].to_dict("records") if "rallies" in tables else []
    labels = Labels(video, info.fps, (info.width, info.height), info.n_frames, Path(out), labeller)
    samples = sample_frames(
        info.n_frames, info.fps, interval_s if interval_s is not None else cfg.label.interval_s, rallies
    )
    session = LabelSession(labels, mode, samples, cfg.label.step_s)
    window, scale = "PBA Label - draft annotations", 1.0
    cv2.namedWindow(window, cv2.WINDOW_AUTOSIZE)

    def mouse(event, x, y, flags, userdata):
        if event == cv2.EVENT_LBUTTONDOWN:
            session.click(x / scale, (y - 96) / scale)

    cv2.setMouseCallback(window, mouse)
    capture = cv2.VideoCapture(str(video))
    cached_frame, image = None, None
    try:
        while True:
            if cached_frame != session.frame:
                capture.set(cv2.CAP_PROP_POS_FRAMES, session.frame)
                ok, image = capture.read()
                if not ok:
                    raise OSError(f"cannot read video frame {session.frame}")
                cached_frame = session.frame
            suggested = proposals(session, tables)
            shown, scale = draw(image, session, suggested)
            cv2.imshow(window, shown)
            raw = cv2.waitKeyEx(max(1, round(1000 / info.fps)) if session.playing else 40)
            if cv2.getWindowProperty(window, cv2.WND_PROP_VISIBLE) < 1:
                break
            key = chr(raw) if 0 <= raw < 128 else ""
            # Uppercase mode shortcuts leave lowercase b available for rally winner B.
            if key in {"I": "identity", "R": "rally", "H": "hit", "B": "bounce", "C": "ball"}:
                session.mode = {"I": "identity", "R": "rally", "H": "hit", "B": "bounce", "C": "ball"}[key]
                session.message = f"Mode: {session.mode}"
            elif key and session.key(key, suggested) == "quit":
                break
            elif session.playing:
                session.move(1)
    finally:
        capture.release()
        cv2.destroyWindow(window)
    return 0
