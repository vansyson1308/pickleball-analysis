"""OpenCV frame stepper. Keyboard/pointer actions write draft labels, never QC sign-off."""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path

import cv2
import numpy as np
import pandas as pd

from ..config import load_config
from ..io.reader import probe
from ..io.writers import read_table
from .model import KINDS, Labels, LabelSession, sample_frames

STROBE_SPAN, STROBE_RADIUS, STROBE_DIFF = 8, 15, 30  # frames, pixels, grey levels
MODE_KEYS = {"I": "identity", "R": "rally", "H": "hit", "B": "bounce", "C": "ball"}


def _tables(run_dir: str | None) -> dict:
    if not run_dir:
        return {}
    out = Path(run_dir)
    names = ("players", "rallies", "events", "ball")
    present = [n for n in names if (out / f"{n}.parquet").exists() or (out / f"{n}.csv").exists()]
    tables = {name: read_table(out, name) for name in present}  # a stage replay has no rallies table
    if (out / "contacts.parquet").exists():  # contact candidates (M3 round 5); older runs have none
        tables["contacts"] = pd.read_parquet(out / "contacts.parquet")
    return tables


def _point(row) -> tuple[int, int]:
    return round(float(row.u)), round(float(row.v))


def strobe(
    frames: Mapping[int, np.ndarray],
    center: int,
    ball: pd.DataFrame,
    players: pd.DataFrame,
    ring: tuple[float, float] | None = None,
    span: int = STROBE_SPAN,
    radius: int = STROBE_RADIUS,
    every: int = 1,
) -> np.ndarray:
    """Frame `center` with the ball crops of frames center-span..center+span pasted in place and numbered."""
    base = frames[center]
    image = base.copy()
    height, width = image.shape[:2]
    rows = ball[ball.frame.between(center - span, center + span) & (ball.frame != center)]
    rows = rows.dropna(subset=["u", "v"]).drop_duplicates("frame")
    order = sorted(
        (r for r in rows.itertuples() if int(r.frame) in frames), key=lambda r: (-abs(r.frame - center), r.frame)
    )
    for row in order:  # nearest offsets pasted last, on top
        u, v = _point(row)
        top, left = max(0, v - radius), max(0, u - radius)
        bottom, right = min(height, v + radius + 1), min(width, u + radius + 1)
        if top < bottom and left < right:
            crop, under = frames[int(row.frame)][top:bottom, left:right], base[top:bottom, left:right]
            # Only pixels that differ from the base frame (the moving ball) so crops never hide each other's balls.
            moved = np.abs(crop.astype(np.int16) - under).max(axis=2) > STROBE_DIFF
            image[top:bottom, left:right][moved] = crop[moved]
    for row in (r for r in order if (int(r.frame) - center) % every == 0):  # number every `every`-th crop
        u, v = _point(row)
        text = f"{int(row.frame) - center:+d}"
        cv2.putText(image, text, (u + radius // 2, v - radius // 2), cv2.FONT_HERSHEY_SIMPLEX, 0.4, (0, 230, 255), 1)
    if ring is not None:
        cv2.circle(image, (round(ring[0]), round(ring[1])), radius + 6, (60, 60, 255), 2)
    for row in players[players.frame == center].dropna(subset=["u", "v"]).sort_values("player_id").itertuples():
        u, v = _point(row)
        cv2.circle(image, (u, v), 3, (255, 200, 0), -1)
        cv2.putText(image, str(row.player_id), (u - 10, v + 16), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 200, 0), 1)
    return image


def contact_image(frames: Mapping[int, np.ndarray], session: LabelSession, tables: dict) -> np.ndarray:
    """Strobe around the current frame; ring at the run's candidate when the current frame is one."""
    contacts, ring = tables.get("contacts"), None
    if contacts is not None and not contacts.empty:
        here = contacts[contacts.frame == session.frame].sort_values("contact_id")
        here = here.dropna(subset=["u", "v"])
        ring = (float(here.u.iloc[0]), float(here.v.iloc[0])) if len(here) else None
    return strobe(frames, session.frame, tables["ball"], tables["players"], ring)


def _read_window(
    capture: cv2.VideoCapture, center: int, n_frames: int, cache: Mapping[int, np.ndarray], span: int
) -> dict[int, np.ndarray]:
    """Frames center-span..center+span, reusing cached ones; one seek and sequential reads for the rest."""
    wanted = range(max(0, center - span), min(n_frames, center + span + 1))
    frames = {f: cache[f] for f in wanted if f in cache}
    missing = [f for f in wanted if f not in frames]
    if missing:
        capture.set(cv2.CAP_PROP_POS_FRAMES, missing[0])
        for f in range(missing[0], missing[-1] + 1):
            ok, image = capture.read()
            if not ok:
                break
            frames.setdefault(f, image)
    if center not in frames:
        raise OSError(f"cannot read video frame {center}")
    return frames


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
    head = f"PBA LABEL | {session.mode.upper()} | frame {session.frame} | {session.frame / session.labels.data['fps']:.3f} s"
    if session.mode == "contact":
        here, rally = session.candidate_here(), session.rally_here()
        frame = session.candidates[here] if here is not None else session.frame
        done = {r["frame"]: r for r in session.labels.data["contacts"]}.get(frame)
        verdict = f"{done['kind']} {done['player_id'] or ''}" if done else "-"
        where = f"candidate {here + 1}/{len(session.candidates)} at {frame}" if here is not None else "no candidate"
        state = "no rally" if rally is None else "rally COMPLETE" if rally.get("contacts_complete") else "rally open"
        lines = [
            f"{head} | {where} | label {verdict} | {state}" + (" | ADDING" if session.adding else ""),
            "1-6: paddle A1 A2 B1 B2 A3 B3 | H hand | F floor | N none | O other court | M: add at this frame",
            "Space: play to next candidate | [ ]: frame | , .: candidate | S, a/b, E: rally | C: rally complete",
        ]
    else:
        lines = [
            f"{head} | player {session.player_id}",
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
    if mode == "contact" and not run_dir:
        raise ValueError("--mode contact needs --run (contacts, ball and players tables)")
    tables = _tables(run_dir)
    missing = [name for name in ("ball", "players") if mode == "contact" and name not in tables]
    if missing:
        raise ValueError(f"--mode contact needs {', '.join(missing)} table(s) in {run_dir}")
    candidates = tables["contacts"].frame.astype(int).tolist() if "contacts" in tables else []
    rallies = tables["rallies"].to_dict("records") if "rallies" in tables else []
    labels = Labels(video, info.fps, (info.width, info.height), info.n_frames, Path(out), labeller)
    samples = sample_frames(
        info.n_frames, info.fps, interval_s if interval_s is not None else cfg.label.interval_s, rallies
    )
    session = LabelSession(labels, mode, samples, cfg.label.step_s, candidates)
    if mode == "contact" and "contacts" not in tables:
        session.message = "Run has no contacts.parquet: only M (add contact) and rally keys apply."
    window, scale = "PBA Label - draft annotations", 1.0
    cv2.namedWindow(window, cv2.WINDOW_AUTOSIZE)

    def mouse(event, x, y, flags, userdata):
        if event == cv2.EVENT_LBUTTONDOWN:
            session.click(x / scale, (y - 96) / scale)

    cv2.setMouseCallback(window, mouse)
    capture = cv2.VideoCapture(str(video))
    cached_frame, frames = None, {}
    span = STROBE_SPAN if session.mode == "contact" else 0
    try:
        while True:
            if cached_frame != session.frame:
                frames = _read_window(capture, session.frame, info.n_frames, frames, span)
                cached_frame = session.frame
            if session.mode == "contact":
                image, suggested = contact_image(frames, session, tables), []
            else:
                image, suggested = frames[session.frame], proposals(session, tables)
            shown, scale = draw(image, session, suggested)
            cv2.imshow(window, shown)
            raw = cv2.waitKeyEx(max(1, round(1000 / info.fps)) if session.playing else 40)
            if cv2.getWindowProperty(window, cv2.WND_PROP_VISIBLE) < 1:
                break
            key = chr(raw) if 0 <= raw < 128 else ""
            # Uppercase mode shortcuts leave lowercase b for rally winner B; contact mode keeps H/B for itself.
            if session.mode != "contact" and key in MODE_KEYS:
                session.mode = MODE_KEYS[key]
                session.message = f"Mode: {session.mode}"
            elif key and session.key(key, suggested) == "quit":
                break
            elif session.playing:
                session.tick()
    finally:
        capture.release()
        cv2.destroyWindow(window)
    return 0


def verify_image(frames: Mapping[int, np.ndarray], session, tables: dict) -> np.ndarray:
    """The item's strobe: an event +-8 frames with its ring, a window whole (every 10th crop numbered)."""
    from .verify import span

    first, centre, last = span(session.item)
    shown = min(frames, key=lambda f: (abs(f - session.frame), f))  # a frame the decoder could not read: the nearest
    item, half = session.item, max(centre - first, last - centre)
    ring = (float(item["u"]), float(item["v"])) if "u" in item and "v" in item else None
    every = 1 if half <= STROBE_SPAN else 10
    return strobe(frames, shown, tables["ball"], tables["players"], ring, span=half, every=every)


def draw_verify(image: np.ndarray, session) -> np.ndarray:
    scale = min(1.0, 1280 / image.shape[1], 720 / image.shape[0])
    picture = cv2.resize(image, (round(image.shape[1] * scale), round(image.shape[0] * scale)))
    picture = cv2.copyMakeBorder(picture, 76, 52, 0, 0, cv2.BORDER_CONSTANT, value=(24, 31, 26))
    item, total = session.item, len(session.sample["items"])
    done = session.data["verdicts"].get(item["id"], {})
    lines = [
        f"PBA VERIFY | {session.index + 1}/{total} | {item['id']} | frame {session.frame} | verdict {done.get('verdict', '-')}"
        + f" | note {session.note or '-'}"
        + (" | TYPING" if session.typing else ""),
        str(item.get("question", "")),
    ]
    for i, line in enumerate(lines):
        cv2.putText(picture, line, (12, 25 + i * 25), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (230, 238, 226), 1)
    footer = "Y yes | N no | U unsure | T note + Enter | , . item | [ ] frame | Q save & quit"
    for i, line in enumerate([session.message, footer]):
        y = picture.shape[0] - 30 + i * 22
        cv2.putText(picture, line, (12, y), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (230, 238, 226), 1)
    return picture


def run_verify(sample_path: str, labeller: str | None = None) -> int:
    """`pba label SAMPLE.json --mode verify` (QC_PROTOCOL 3d): the owner's spot-check of QC's verdicts."""
    import json

    from .verify import VerifySession, span

    raw = json.loads(Path(sample_path).read_text(encoding="utf-8-sig"))
    video, run_dir = Path(raw.get("video", "")), raw.get("run")
    if not video.is_file():
        raise FileNotFoundError(f"video not found: {video}")
    if not run_dir:
        raise ValueError("the sample names no run: its ball and players tables draw the strobe QC judged on")
    run_path = Path(run_dir) if Path(run_dir).is_absolute() else Path(sample_path).parent / run_dir
    tables = _tables(str(run_path if run_path.exists() else run_dir))
    missing = [name for name in ("ball", "players") if name not in tables]
    if missing:
        raise ValueError(f"run {run_dir} lacks {', '.join(missing)}: the strobe cannot be drawn")
    info, cfg = probe(str(video)), load_config()
    session = VerifySession(sample_path, labeller, round(cfg.label.verify_max_s * info.fps), info.n_frames)
    window = "PBA Verify"
    cv2.namedWindow(window, cv2.WINDOW_AUTOSIZE)
    capture, frames, shown_item = cv2.VideoCapture(str(video)), {}, None
    try:
        while True:
            first, centre, last = span(session.item)
            if shown_item != session.index:
                frames = {}  # free the previous item's frames before reading the next
                frames = _read_window(capture, centre, info.n_frames, {}, max(centre - first, last - centre))
                shown_item = session.index
            cv2.imshow(window, draw_verify(verify_image(frames, session, tables), session))
            key_code = cv2.waitKeyEx(40)
            if cv2.getWindowProperty(window, cv2.WND_PROP_VISIBLE) < 1:
                session.save()
                break
            key = "\b" if key_code == 8 else chr(key_code) if 0 <= key_code < 128 else ""
            if key and session.key(key) == "quit":
                break
    finally:
        capture.release()
        cv2.destroyWindow(window)
    print(f"verdicts -> {session.path}")
    return 0
