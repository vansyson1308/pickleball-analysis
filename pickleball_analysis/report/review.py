"""Static, local-file review bundle. No server, remote assets, or model inference."""

from __future__ import annotations

import json
from pathlib import Path

import cv2
import numpy as np

from ..io.detections import DETECTIONS_FILE, load_detections
from ..io.roster import roster_dict
from ..io.writers import read_table, sanitize_json, write_json
from ..types import FrameDetections, MatchData


def _video_path(value: str | None, out: Path) -> Path | None:
    if not value:
        return None
    source = Path(value)
    for path in (source, out / source):
        if path.is_file():
            return path.resolve()
    return None


def _images(source: Path | None, frames: list[int], review: Path, *, full_size: bool = False) -> dict[int, str | None]:
    result = dict.fromkeys(frames)
    if source is None:
        return result
    stamp = {"source": str(source), "size": source.stat().st_size, "mtime_ns": source.stat().st_mtime_ns}
    manifest = review / "media.json"
    cached = json.loads(manifest.read_text(encoding="utf-8")) == stamp if manifest.exists() else False
    cap = cv2.VideoCapture(str(source))
    try:
        for number in frames:
            name = f"{'court-' if full_size else ''}frame-{number:08d}.jpg"
            path = review / name
            if not cached or not path.exists():
                cap.set(cv2.CAP_PROP_POS_FRAMES, number)
                ok, image = cap.read()
                if not ok:
                    continue
                height, width = image.shape[:2]
                if width > 960 and not full_size:
                    image = cv2.resize(image, (960, round(height * 960 / width)), interpolation=cv2.INTER_AREA)
                if not cv2.imwrite(str(path), image):
                    continue
            result[number] = name
    finally:
        cap.release()
    write_json(stamp, manifest)
    return result


def write_review(out: Path, *, frames: list[FrameDetections] | None = None, match: MatchData | None = None) -> Path:
    """Write review/index.html and six real frame thumbnails per rally, reusing unchanged media."""
    out = Path(out).resolve()
    run = json.loads((out / "run.json").read_text(encoding="utf-8"))
    proposal_file = out / "roster_proposal.json"
    proposal = (
        json.loads(proposal_file.read_text(encoding="utf-8"))
        if proposal_file.exists()
        else {
            "schema_version": "1.0",
            "entries": [],
            "first_server_team": None,
            "proposed": True,
        }
    )
    if match is not None and match.meta.roster is not None:
        proposal = {**proposal, **roster_dict(match.meta.roster), "proposed": False}
    detections = list(load_detections(out / DETECTIONS_FILE)) if frames is None else frames
    by_frame = {fd.frame: fd for fd in detections}
    available = np.array(sorted(by_frame), dtype=int)
    fps = float(run["fps_source"])
    players = read_table(out, "players") if match is None else match.players
    rallies = read_table(out, "rallies") if match is None else match.rallies
    wanted = {entry["frame"] for entry in proposal["entries"]}
    if not wanted and len(available):
        wanted.add(int(available[0]))
    records = []
    for rally in rallies.itertuples():
        confidence = json.loads(rally.identity_conf) if isinstance(rally.identity_conf, str) else {}
        sample = []
        for t in np.linspace(rally.t_start, rally.t_end, 6):
            if len(available):
                index = min(int(np.searchsorted(available, round(t * fps))), len(available) - 1)
                sample.append(int(available[index]))
        wanted.update(sample)
        records.append(
            {
                "id": int(rally.rally_id),
                "t0": float(rally.t_start),
                "t1": float(rally.t_end),
                "winner_team": rally.winner_team,
                "server_id": rally.server_id,
                "confidence": confidence,
                "minimum": min(confidence.values(), default=0),
                "frames": sample,
            }
        )
    records.sort(key=lambda r: (r["minimum"], r["t0"], r["id"]))
    review = out / "review"
    review.mkdir(parents=True, exist_ok=True)
    source = _video_path(run.get("video"), out)
    images = _images(source, sorted(wanted), review)
    rows = {int(f): group for f, group in players[players.frame.isin(wanted)].groupby("frame")}
    frame_data = {}
    for number in sorted(wanted):
        fd = by_frame.get(number)
        frame_data[str(number)] = {
            "frame": number,
            "t": fd.t if fd else number / fps,
            "image": images[number],
            "boxes": [[b.x1, b.y1, b.x2, b.y2] for b in fd.persons] if fd else [],
            "players": [{"id": row.player_id, "u": row.u, "v": row.v} for row in rows[number].itertuples()]
            if number in rows
            else [],
        }
    data = sanitize_json(
        {
            "video": Path(run.get("video") or "video").name,
            "size": run["image_size"],
            "fps": fps,
            "proposal": proposal,
            "frames": frame_data,
            "rallies": records,
            "corrections": run.get("corrections", []),
            "source_available": source is not None,
        }
    )
    from .court import court_data

    data["calibration"] = sanitize_json(court_data(run, detections, source, review, match, _images))
    template = Path(__file__).with_name("review.html").read_text(encoding="utf-8")
    template = template.replace("__COURT_PANEL__", Path(__file__).with_name("court.html").read_text(encoding="utf-8"))
    template = template.replace("__COURT_SCRIPT__", Path(__file__).with_name("court.js").read_text(encoding="utf-8"))
    payload = json.dumps(data, ensure_ascii=False, allow_nan=False).replace("<", "\\u003c")
    page = review / "index.html"
    page.write_text(template.replace("__REVIEW_DATA__", payload), encoding="utf-8")
    return page
