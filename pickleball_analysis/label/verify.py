"""`pba label SAMPLE.json --mode verify`: one sampled event or 2-s window at a time, judged Y / N / U (QC_PROTOCOL §3d).

The sample (written by QC) names the video, the run whose ball/players tables draw the strobe, and the items: an event
(`frame`, optionally `u`, `v` for the ring) or a window (`frame0`, `frame1`), each with an `id` and a `question`. Verdicts go
to `verify.json` next to the sample after every Y / N / U; it carries the sample's fingerprint, so the verdicts of another
sample with the same file name are never inherited, and a session resumes at the first unjudged item.
"""

from __future__ import annotations

import hashlib
import json
from datetime import date
from pathlib import Path

from ..io.writers import write_json

VERDICTS = {"y": "Y", "n": "N", "u": "U"}
SCHEMA_VERSION = "1.0"


def load_sample(path: str | Path, max_frames: int) -> dict:
    sample = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    items = sample.get("items")
    if not isinstance(items, list) or not items or "video" not in sample:
        raise ValueError("sample needs a video and a non-empty list of items")
    for item in items:
        if "id" not in item or not ("frame" in item or ("frame0" in item and "frame1" in item)):
            raise ValueError(f"item needs an id and a frame or frame0/frame1: {item}")
        first, _, last = span(item)
        if first + (8 if "frame" in item else 0) < 0 or last < first or last - first > max_frames:
            raise ValueError(f"item {item['id']}: frames must be >= 0, ordered and span at most {max_frames}")
    if len({item["id"] for item in items}) != len(items):
        raise ValueError("item ids must be unique")
    return sample


def span(item: dict) -> tuple[int, int, int]:
    """(first, centre, last) frame of an item: an event is shown +-8 frames, a window whole."""
    if "frame" in item:
        return int(item["frame"]) - 8, int(item["frame"]), int(item["frame"]) + 8
    first, last = int(item["frame0"]), int(item["frame1"])
    return first, (first + last) // 2, last


def fingerprint(sample: dict) -> str:
    keys = [(i["id"], i.get("frame"), i.get("frame0"), i.get("frame1")) for i in sample["items"]]
    return hashlib.sha256(json.dumps([Path(sample["video"]).name, keys]).encode()).hexdigest()[:16]


class VerifySession:
    """Walks the sample; keys Y / N / U judge the current item, T starts a one-word note (Enter ends it)."""

    def __init__(self, sample_path: str | Path, labeller: str | None = None, max_frames: int = 180, n_frames=None):
        self.sample_path = Path(sample_path)
        self.sample = load_sample(self.sample_path, max_frames)
        self.n_frames = n_frames  # the video's frame count, once known: frames are kept inside it
        self.path = self.sample_path.with_name("verify.json")
        self.data = {
            "schema_version": SCHEMA_VERSION,
            "sample": self.sample_path.name,
            "fingerprint": fingerprint(self.sample),
            "labeller": labeller,
            "date": date.today().isoformat(),
            "verdicts": {},
        }
        if self.path.exists():
            saved = json.loads(self.path.read_text(encoding="utf-8-sig"))
            if saved.get("fingerprint") != self.data["fingerprint"]:
                raise ValueError(f"{self.path} holds the verdicts of another sample: move or rename it first")
            self.data = {**saved, "labeller": labeller or saved.get("labeller")}
        ids = [item["id"] for item in self.sample["items"]]
        self.go(self.next_open(-1))
        done = sum(key in self.data["verdicts"] for key in ids)
        self.message = f"{done} of {len(ids)} judged. Y yes, N no, U unsure; T note."

    @property
    def item(self) -> dict:
        return self.sample["items"][self.index]

    @property
    def frame(self) -> int:
        first, centre, last = span(self.item)
        if self.n_frames is not None:
            first, last = max(first, 0), min(last, self.n_frames - 1)
        return min(last, max(first, centre + self.offset))

    def next_open(self, after: int) -> int:
        """The first unjudged item after `after` (wrapping), else the last item."""
        items = self.sample["items"]
        order = list(range(after + 1, len(items))) + list(range(0, after + 1))
        return next((i for i in order if items[i]["id"] not in self.data["verdicts"]), len(items) - 1)

    def save(self) -> Path:
        write_json(self.data, self.path)
        return self.path

    def go(self, index: int) -> None:
        self.index = min(len(self.sample["items"]) - 1, max(0, index))
        self.offset, self.typing = 0, False
        self.note = self.data["verdicts"].get(self.item["id"], {}).get("note", "")

    def key(self, key: str) -> str | None:
        if self.typing:
            if key in ("\r", "\n"):
                self.typing = False
                self.message = f"Note: {self.note or '-'}. Now Y / N / U."
            elif key == "\b":
                self.note = self.note[:-1]
            elif len(key) == 1 and (key.isalnum() or key in "-_"):
                self.note += key
            return None
        if key.lower() in VERDICTS:
            verdict = VERDICTS[key.lower()]
            self.data["verdicts"][self.item["id"]] = {"verdict": verdict, "note": self.note}
            self.save()
            ids = {item["id"] for item in self.sample["items"]}
            done = len(ids & set(self.data["verdicts"]))
            self.message = f"{self.item['id']}: {verdict}. {done} of {len(ids)} judged."
            self.go(self.next_open(self.index))
        elif key.lower() == "t":
            self.typing, self.note = True, ""
            self.message = "Type one word, Enter to keep it."
        elif key in (",", "."):
            self.go(self.index + (1 if key == "." else -1))
        elif key in ("[", "]"):
            before = self.frame
            self.offset += 1 if key == "]" else -1
            if self.frame == before:  # at the edge of the item: do not run the offset past it
                self.offset -= 1 if key == "]" else -1
        elif key.lower() == "q" or key == "\x1b":
            self.save()
            return "quit"
        return None
