"""Roster JSON and local proposal thumbnails shared by analysis and review."""

from dataclasses import asdict
from pathlib import Path

from ..types import Roster


def roster_dict(roster: Roster) -> dict:
    entries = []
    for entry in roster.entries:
        value = asdict(entry)
        if entry.box is not None:
            value["box"] = [entry.box.x1, entry.box.y1, entry.box.x2, entry.box.y2]
        entries.append(value)
    return {"schema_version": "1.0", "entries": entries, "first_server_team": roster.first_server_team}


def write_proposal(match, out: Path) -> Path | None:
    import cv2

    from .writers import write_json

    proposal = match.info.get("roster_proposal")
    if proposal is None:
        return None
    proposal = {**proposal, "video": match.info.get("video"), "entries": [dict(e) for e in proposal["entries"]]}
    video = match.info.get("video")
    cap = cv2.VideoCapture(str(video)) if video and Path(video).is_file() else None
    for index, entry in enumerate(proposal["entries"]):
        entry["thumb"] = None
        if cap is None or entry["box"] is None:
            continue
        cap.set(cv2.CAP_PROP_POS_FRAMES, entry["frame"])
        ok, frame = cap.read()
        if not ok:
            continue
        h, w = frame.shape[:2]
        x1, y1, x2, y2 = entry["box"]
        crop = frame[max(0, int(y1)) : min(h, int(y2)), max(0, int(x1)) : min(w, int(x2))]
        if crop.size:
            relative = f"roster/entry-{index}.jpg"
            (out / "roster").mkdir(parents=True, exist_ok=True)
            if cv2.imwrite(str(out / relative), crop):
                entry["thumb"] = relative
    if cap is not None:
        cap.release()
    return write_json(proposal, out / "roster_proposal.json")
