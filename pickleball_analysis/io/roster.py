"""Roster JSON and local proposal thumbnails shared by analysis and review."""

import json
import math
import re
from dataclasses import asdict
from numbers import Real
from pathlib import Path

from ..types import Box, MatchMeta, Roster, RosterEntry


def player_id(value: str) -> str:
    if not isinstance(value, str) or not re.fullmatch(r"[AB][1-9]\d*", value):
        raise ValueError("player_id must be A1, A2, B1, B2, A3, ...")
    return value


def numbers(values, size: int) -> list[float]:
    if not isinstance(values, (list, tuple)) or len(values) != size:
        raise ValueError(f"expected {size} coordinates")
    if any(isinstance(v, bool) or not isinstance(v, Real) for v in values):
        raise ValueError("coordinates and times must be numbers")
    result = [float(v) for v in values]
    if not all(math.isfinite(v) for v in result):
        raise ValueError("coordinates must be finite")
    return result


def roster_entry(value: dict) -> RosterEntry:
    if not isinstance(value, dict):
        raise ValueError("roster entry must be an object")
    frame = value["frame"]
    if isinstance(frame, bool) or not isinstance(frame, int) or frame < 0:
        raise ValueError("frame must be a non-negative integer")
    box = numbers(value["box"], 4) if value.get("box") is not None else None
    if box is not None and (box[2] <= box[0] or box[3] <= box[1]):
        raise ValueError("box must have positive width and height")
    foot = tuple(numbers(value["foot_uv"], 2)) if value.get("foot_uv") is not None else None
    if box is None and foot is None:
        raise ValueError("roster entry needs box or foot_uv")
    hand, name = value.get("handedness"), value.get("name")
    if hand not in (None, "left", "right") or (name is not None and not isinstance(name, str)):
        raise ValueError("invalid name or handedness")
    return RosterEntry(player_id(value["player_id"]), frame, Box(*box, 1.0) if box else None, foot, name, hand)


def parse_roster(value: dict) -> Roster:
    if not isinstance(value, dict) or value.get("schema_version", "1.0") != "1.0":
        raise ValueError("unsupported roster schema")
    entries, first = value.get("entries"), value.get("first_server_team")
    if not isinstance(entries, list) or first not in (None, "A", "B"):
        raise ValueError("invalid roster entries or first_server_team")
    return Roster([roster_entry(entry) for entry in entries], first)


def load_roster(path: str | Path) -> Roster:
    return parse_roster(json.loads(Path(path).read_text(encoding="utf-8-sig")))


def meta_dict(meta: MatchMeta) -> dict:
    return {**asdict(meta), "roster": roster_dict(meta.roster) if meta.roster is not None else None}


def parse_meta(value: dict) -> MatchMeta:
    return MatchMeta(**{**value, "roster": parse_roster(value["roster"]) if value.get("roster") is not None else None})


def validate_corrections(ops: list[dict]) -> list[dict]:
    if not isinstance(ops, list):
        raise ValueError("corrections must be an ordered list of operations")
    for op in ops:
        kind = op.get("op") if isinstance(op, dict) else None
        if kind == "tag":
            roster_entry(op)
        elif kind in ("swap", "unknown"):
            t0, t1 = numbers([op["t0"], op["t1"]], 2)
            if not 0 <= t0 < t1:
                raise ValueError("correction window must satisfy 0 <= t0 < t1")
            if kind == "unknown":
                player_id(op["player_id"])
            else:
                ids = op.get("ids")
                if not isinstance(ids, list) or len(ids) != 2:
                    raise ValueError("swap needs two ids")
                a, b = map(player_id, ids)
                if a == b or a[0] != b[0]:
                    raise ValueError("swap requires two different ids of one team")
        elif kind in ("rally", "score"):
            if type(op.get("rally_id")) is not int or op["rally_id"] < 0:
                raise ValueError("rally_id must be a non-negative integer")
            if kind == "rally":
                start, end = numbers([op["t_start"], op["t_end"]], 2)
                if not 0 <= start < end or op.get("winner_team") not in (None, "A", "B"):
                    raise ValueError("invalid rally boundaries or winner")
            else:
                score = op.get("score_after")
                if not isinstance(score, list) or len(score) != 2 or any(type(n) is not int or n < 0 for n in score):
                    raise ValueError("score_after needs two non-negative integers")
        else:
            raise ValueError(f"unknown correction operation: {kind}")
    return ops


def load_corrections(path: str | Path) -> list[dict]:
    value = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    if isinstance(value, dict):
        if value.get("schema_version", "1.0") != "1.0":
            raise ValueError("unsupported corrections schema")
        value = value.get("ops")
    return validate_corrections(value)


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

    if match.metrics.get("calibration", {}).get("status") == "failed":
        previous = out / "roster_proposal.json"
        if previous.exists():
            archive = out / "uncalibrated"
            archive.mkdir(exist_ok=True)
            number = 0
            while (archive / f"roster_proposal-{number}.json").exists():
                number += 1
            previous.rename(archive / f"roster_proposal-{number}.json")
        return None

    proposal = match.info.get("roster_proposal")
    if proposal is None and match.meta.roster is not None:
        proposal = {**roster_dict(match.meta.roster), "proposed": False}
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
