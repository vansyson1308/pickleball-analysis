"""Frame-exact annotation state, resumable JSON, and sparse sampling."""

from __future__ import annotations

import json
from bisect import bisect_left, bisect_right
from collections.abc import Sequence
from copy import deepcopy
from datetime import date
from importlib.metadata import version
from pathlib import Path

import numpy as np

from ..io.writers import write_json

KINDS = {
    "identity": "identity",
    "rally": "rallies",
    "hit": "hits",
    "bounce": "bounces",
    "ball": "ball",
    "contact": "contacts",
}
SCHEMA_VERSION, READABLE_VERSIONS = "1.1", ("1.0", "1.1")
PLAYER_KEYS = ["A1", "A2", "B1", "B2", "A3", "B3"]
CONTACT_KEYS = {"h": "hand", "f": "floor", "n": "none", "o": "foreign"}
CANDIDATE_TOLERANCE = 3  # frames: a verdict key labels the run's candidate this close to the current frame


def sample_frames(n_frames: int, fps: float, interval_s: float, rallies: list[dict]) -> list[int]:
    if n_frames <= 0 or fps <= 0 or not np.isfinite(fps):
        raise ValueError("video needs a positive frame count and finite fps")
    if interval_s <= 0 or not np.isfinite(interval_s):
        raise ValueError("label interval must be positive and finite")
    intervals = [(r["t_start"], r["t_end"]) for r in rallies] if rallies else [(0, n_frames / fps)]
    return sorted(
        {
            min(n_frames - 1, max(0, round(t * fps)))
            for start, end in intervals
            for t in np.arange(start, end, interval_s)
        }
    )


class Labels:
    """Draft human annotations. Automated proposals are never signed off as ground truth."""

    def __init__(
        self, video: str, fps: float, size: tuple[int, int], n_frames: int, path: Path, labeller: str | None = None
    ):
        self.path = Path(path)
        self.data = {
            "schema_version": SCHEMA_VERSION,
            "video": str(Path(video).resolve()),
            "fps": float(fps),
            "image_size": list(size),
            "n_frames": int(n_frames),
            "review_status": "draft",
            "reviewed_by": None,
            "labeller": labeller,
            "date": date.today().isoformat(),
            "tool_version": version("pickleball-analysis"),
            **{kind: [] for kind in KINDS.values()},
        }
        self.history: list[tuple[str, int, dict | None]] = []
        if self.path.exists():
            saved = json.loads(self.path.read_text(encoding="utf-8-sig"))
            if saved.get("schema_version") not in READABLE_VERSIONS:
                raise ValueError(f"unsupported labels.json schema_version: {saved.get('schema_version')}")
            for key in ("video", "fps", "image_size", "n_frames"):
                if saved.get(key) != self.data[key]:
                    raise ValueError(f"labels.json belongs to different input: {key}")
            if saved["schema_version"] == "1.0":  # 1.0 predates contact labels; upgraded to 1.1 on save
                saved.setdefault("contacts", [])
            if any(not isinstance(saved.get(kind), list) for kind in KINDS.values()):
                raise ValueError("invalid label collections")
            # A rally's contacts count for recall only once a person marked it complete (key C, contact mode).
            saved["rallies"] = [
                {**rally, "contacts_complete": bool(rally.get("contacts_complete", False))}
                for rally in saved["rallies"]
            ]
            self.data = {**saved, "schema_version": SCHEMA_VERSION}
            if labeller is not None:
                self.data["labeller"] = labeller

    def put(self, mode: str, record: dict) -> None:
        kind = KINDS[mode]
        rows = self.data[kind]

        def key(row):
            return (
                (row["start_frame"],)
                if mode == "rally"
                else (row["frame"], row.get("player_id") if mode == "identity" else None)
            )

        index = next((i for i, row in enumerate(rows) if key(row) == key(record)), len(rows))
        previous = deepcopy(rows[index]) if index < len(rows) else None
        self.history.append((kind, index, previous))
        if previous is None:
            rows.append(record)
        else:
            rows[index] = record
        self.data.update(review_status="draft", reviewed_by=None)

    def undo(self) -> bool:
        if not self.history:
            return False
        kind, index, previous = self.history.pop()
        if previous is None:
            self.data[kind].pop(index)
        else:
            self.data[kind][index] = previous
        self.data.update(review_status="draft", reviewed_by=None)
        return True

    def save(self) -> Path:
        self.data.update(review_status="draft", reviewed_by=None)
        value = deepcopy(self.data)
        for kind in KINDS.values():
            value[kind].sort(key=lambda r: (r.get("frame", r.get("start_frame", 0)), r.get("player_id") or ""))
        temporary = self.path.with_suffix(self.path.suffix + ".tmp")
        write_json(value, temporary)
        temporary.replace(self.path)
        return self.path


class LabelSession:
    """Keyboard and pointer behavior independent of OpenCV (also used in unit tests)."""

    def __init__(self, labels: Labels, mode: str, samples: list[int], step_s: float, candidates: Sequence[int] = ()):
        self.labels, self.mode, self.samples = labels, mode, samples
        self.candidates = sorted({int(f) for f in candidates})
        self.frame = samples[0] if mode == "identity" and samples else 0
        if mode == "contact" and self.candidates:
            self.frame = self.candidates[0]
        self.cursor, self.adding, self.server = 0, False, None
        self.player_id, self.winner, self.rally_start = "A1", None, None
        self.step_frames = max(1, round(labels.data["fps"] * step_s))
        self.message, self.playing = "Ready. Labels are drafts until QC review.", False

    def move(self, amount: int, sparse: bool = False) -> None:
        if sparse and self.mode == "identity" and self.samples:
            candidates = [f for f in self.samples if (f > self.frame if amount > 0 else f < self.frame)]
            if candidates:
                self.frame = min(candidates) if amount > 0 else max(candidates)
        else:
            self.frame = min(self.labels.data["n_frames"] - 1, max(0, self.frame + amount))

    def click(self, u: float, v: float) -> None:
        if self.mode not in ("identity", "ball"):
            return
        width, height = self.labels.data["image_size"]
        if not (0 <= u < width and 0 <= v < height):
            return
        record = {"frame": self.frame, "u": round(u, 3), "v": round(v, 3), "origin": "click"}
        if self.mode == "identity":
            record["player_id"] = self.player_id
        self.labels.put(self.mode, record)
        self.message = f"Marked {self.mode} at frame {self.frame}."

    def go_candidate(self, cursor: int) -> None:
        if self.candidates:
            self.cursor = min(len(self.candidates) - 1, max(0, cursor))
            self.frame = self.candidates[self.cursor]

    def candidate_here(self) -> int | None:
        """Index of the run's candidate nearest the current frame, if one is within CANDIDATE_TOLERANCE frames."""
        if not self.candidates:
            return None
        i = bisect_left(self.candidates, self.frame)
        near = [k for k in (i - 1, i) if 0 <= k < len(self.candidates)]
        best = min(near, key=lambda k: (abs(self.candidates[k] - self.frame), self.candidates[k]))
        return best if abs(self.candidates[best] - self.frame) <= CANDIDATE_TOLERANCE else None

    def rally_here(self) -> dict | None:
        """The labelled rally that contains the current frame (the latest start when rallies overlap)."""
        inside = [r for r in self.labels.data["rallies"] if r["start_frame"] <= self.frame <= r["end_frame"]]
        return max(inside, key=lambda r: r["start_frame"]) if inside else None

    def tick(self) -> None:
        """One playback step; in contact mode playback pauses on each run candidate so it gets a verdict."""
        last = self.frame
        self.move(1)
        if self.frame == last:
            self.playing = False
        elif self.mode == "contact" and self.frame in self.candidates:
            self.playing, self.cursor = False, self.candidates.index(self.frame)
            self.message = f"Candidate {self.cursor + 1}/{len(self.candidates)}: 1-6/H/F/N/O, Space plays on."

    def verdict(self, kind: str, player_id: str | None = None) -> bool:
        """Contact mode: label the candidate at the current frame (or, after M, the current frame itself).

        The frame stays where it is, so stepping on through the rally cannot skip a contact the run missed.
        A candidate a few frames away that already has a verdict is never overwritten from here (use M)."""
        here = self.candidate_here()
        done = {r["frame"] for r in self.labels.data["contacts"]}
        if self.adding:
            frame, origin = self.frame, "added"
        elif here is not None and (self.candidates[here] == self.frame or self.candidates[here] not in done):
            frame, origin, self.cursor = self.candidates[here], "candidate", here
        else:
            where = f"candidate {self.candidates[here]} is already labelled" if here is not None else "no candidate"
            self.message = f"Frame {self.frame}: {where} within {CANDIDATE_TOLERANCE} frames; press M to add a contact."
            return False
        self.labels.put("contact", {"frame": frame, "kind": kind, "player_id": player_id, "origin": origin})
        self.adding = False
        who = f" {player_id}" if player_id else ""
        self.message = f"Contact {kind}{who} at {frame} ({origin}). Space / ] go on, . next candidate."
        return True

    def toggle_complete(self) -> None:
        """Key C: every contact of the rally at the current frame is labelled (or no longer is)."""
        rally = self.rally_here()
        if rally is None:
            self.message = f"No labelled rally contains frame {self.frame}: mark it with S ... E first."
            return
        done = not rally.get("contacts_complete", False)
        self.labels.put("rally", {**rally, "contacts_complete": done})
        state = "complete: counts for recall" if done else "not complete"
        self.message = f"Rally {rally['start_frame']}-{rally['end_frame']} {state}."

    def contact_key(self, key: str) -> bool:
        """Handle a contact-mode key; False lets the shared keys (rally, undo, save) handle it."""
        if len(key) == 1 and key in "123456":
            self.player_id = PLAYER_KEYS[int(key) - 1]
            if self.verdict("paddle", self.player_id) and self.rally_start is not None and self.server is None:
                self.server = self.player_id  # the first paddle contact after S is the serve
        elif key.lower() in CONTACT_KEYS:
            self.verdict(CONTACT_KEYS[key.lower()])
        elif key.lower() == "c":
            self.toggle_complete()
        elif key.lower() == "m":
            self.adding = not self.adding
            self.message = f"Add contact at frame {self.frame}: press 1-6/H/F/N/O." if self.adding else "Add cancelled."
        elif key in (",", "."):
            if key == ",":
                self.go_candidate(bisect_left(self.candidates, self.frame) - 1)
            else:
                self.go_candidate(bisect_right(self.candidates, self.frame))
            self.message = (
                f"Candidate {self.cursor + 1}/{len(self.candidates)}" if self.candidates else "No candidates."
            )
        else:
            return False
        return True

    def key(self, key: str, proposals: Sequence[dict] = ()) -> str | None:
        if self.mode == "contact" and self.contact_key(key):
            return None
        if key in "123456" and len(key) == 1:
            self.player_id = PLAYER_KEYS[int(key) - 1]
        elif key in ("[", "]"):
            self.move(-1 if key == "[" else 1)
        elif key in (",", "."):
            self.move(-self.step_frames if key == "," else self.step_frames, sparse=True)
        elif key == " ":
            self.playing = not self.playing
        elif key.lower() == "u":
            self.message = "Undone." if self.labels.undo() else "Nothing to undo."
        elif key.lower() in ("a", "b"):
            self.winner = key.upper()
        elif key.lower() == "s" and self.mode in ("rally", "contact"):
            self.rally_start = self.frame
            if self.mode == "contact":  # the server is the first paddle verdict after S; nothing carries over
                self.server = self.winner = None
            self.message = f"Rally starts at {self.frame}; choose winner A/B and server 1-6, then E."
        elif key.lower() == "e" and self.mode in ("rally", "contact"):
            if self.rally_start is None or self.frame <= self.rally_start:
                self.message = "Set a start frame before the end."
            else:
                same = next((r for r in self.labels.data["rallies"] if r["start_frame"] == self.rally_start), {})
                server = self.server if self.mode == "contact" else self.player_id
                self.labels.put(
                    "rally",
                    {
                        "start_frame": self.rally_start,
                        "end_frame": self.frame,
                        "server_id": server if server is not None else same.get("server_id"),
                        "winner_team": self.winner if self.winner is not None else same.get("winner_team"),
                        "origin": "keyboard",
                        "contacts_complete": bool(same.get("contacts_complete", False)),
                    },
                )
                self.rally_start = None
                self.message = "Rally recorded."
        elif key in ("\r", "\n"):
            if self.mode in ("hit", "bounce"):
                record = {"frame": self.frame, "origin": "keyboard"}
                if self.mode == "hit":
                    record["player_id"] = self.player_id
                self.labels.put(self.mode, record)
            else:
                for record in proposals:
                    self.labels.put(self.mode, {**record, "origin": "proposal"})
            self.message = "Recorded. Use U to undo; W to save."
        elif key.lower() == "w":
            self.labels.save()
            self.message = f"Saved {self.labels.path.name} (draft)."
        elif key.lower() == "q":
            self.labels.save()
            return "quit"
        elif key == "\x1b":
            return "quit"
        return None
