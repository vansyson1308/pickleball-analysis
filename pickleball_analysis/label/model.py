"""Frame-exact annotation state, resumable JSON, and sparse sampling."""

from __future__ import annotations

import json
from collections.abc import Sequence
from copy import deepcopy
from datetime import date
from importlib.metadata import version
from pathlib import Path

import numpy as np

from ..io.writers import write_json

KINDS = {"identity": "identity", "rally": "rallies", "hit": "hits", "bounce": "bounces", "ball": "ball"}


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
            "schema_version": "1.0",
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
            for key in ("schema_version", "video", "fps", "image_size", "n_frames"):
                if saved.get(key) != self.data[key]:
                    raise ValueError(f"labels.json belongs to different input: {key}")
            if any(not isinstance(saved.get(kind), list) for kind in KINDS.values()):
                raise ValueError("invalid label collections")
            self.data = saved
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
            value[kind].sort(key=lambda r: (r.get("frame", r.get("start_frame", 0)), r.get("player_id", "")))
        temporary = self.path.with_suffix(self.path.suffix + ".tmp")
        write_json(value, temporary)
        temporary.replace(self.path)
        return self.path


class LabelSession:
    """Keyboard and pointer behavior independent of OpenCV (also used in unit tests)."""

    def __init__(self, labels: Labels, mode: str, samples: list[int], step_s: float):
        self.labels, self.mode, self.samples = labels, mode, samples
        self.frame = samples[0] if mode == "identity" and samples else 0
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

    def key(self, key: str, proposals: Sequence[dict] = ()) -> str | None:
        if key in "123456" and len(key) == 1:
            self.player_id = ["A1", "A2", "B1", "B2", "A3", "B3"][int(key) - 1]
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
        elif key.lower() == "s" and self.mode == "rally":
            self.rally_start = self.frame
            self.message = f"Rally starts at {self.frame}; choose winner A/B and server 1-6, then E."
        elif key.lower() == "e" and self.mode == "rally":
            if self.rally_start is None or self.frame <= self.rally_start:
                self.message = "Set a start frame before the end."
            else:
                self.labels.put(
                    "rally",
                    {
                        "start_frame": self.rally_start,
                        "end_frame": self.frame,
                        "server_id": self.player_id,
                        "winner_team": self.winner,
                        "origin": "keyboard",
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
