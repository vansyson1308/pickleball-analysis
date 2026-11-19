"""`pba eval-events`: emitted hits/bounces and contact candidates against human contact labels (AC-3.4)."""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from ..io.writers import read_table

TOLERANCE_FRAMES = 3
CONTACT_KINDS = ("paddle", "hand", "floor", "none", "foreign")
UNLABELLED, NO_CANDIDATE = "unlabelled", "no candidate"


def match_frames(emitted: list[int], labelled: list[int], tol: int = TOLERANCE_FRAMES) -> list[tuple[int, int]]:
    """One-to-one (emitted index, label index) pairs: increasing |difference|, then label frame, then emitted frame."""
    pairs = sorted(
        (abs(e - g), g, e, i, j) for i, e in enumerate(emitted) for j, g in enumerate(labelled) if abs(e - g) <= tol
    )
    used_e, used_g, out = set(), set(), []
    for _, _, _, i, j in pairs:
        if i not in used_e and j not in used_g:
            used_e.add(i)
            used_g.add(j)
            out.append((i, j))
    return sorted(out, key=lambda p: (labelled[p[1]], emitted[p[0]]))


def _ratio(num: int, den: int) -> float | None:
    return num / den if den else None


def _inside(frames: pd.Series, rallies: list[tuple[int, int]]) -> pd.Series:
    mask = pd.Series(False, index=frames.index)
    for start, end in rallies:
        mask |= frames.between(start, end)
    return mask


def _confusion(candidates: pd.DataFrame, labelled: list[dict], tol: int) -> dict[str, dict[str, int]]:
    """Rows: run candidate kind (+ 'no candidate'); columns: label kind (+ 'unlabelled')."""
    kinds = list(CONTACT_KINDS) + sorted(set(candidates.kind.astype(str)) - set(CONTACT_KINDS))
    table = {row: dict.fromkeys(kinds + [UNLABELLED], 0) for row in kinds + [NO_CANDIDATE]}
    run_kinds, run_frames = candidates.kind.astype(str).tolist(), candidates.frame.astype(int).tolist()
    pairs = match_frames(run_frames, [r["frame"] for r in labelled], tol)
    for i, j in pairs:
        table[run_kinds[i]][labelled[j]["kind"]] += 1
    for i in set(range(len(run_frames))) - {i for i, _ in pairs}:
        table[run_kinds[i]][UNLABELLED] += 1
    for j in set(range(len(labelled))) - {j for _, j in pairs}:
        table[NO_CANDIDATE][labelled[j]["kind"]] += 1
    return table


def _merged(rallies: list[tuple[int, int]]) -> list[tuple[int, int]]:
    """Union of rally intervals (a rally re-started with S is a second record with an overlapping interval)."""
    out: list[tuple[int, int]] = []
    for start, end in sorted(rallies):
        if out and start <= out[-1][1]:
            out[-1] = (out[-1][0], max(out[-1][1], end))
        else:
            out.append((start, end))
    return out


def _labels_inside(labels: dict, rallies: list[tuple[int, int]], kind: str) -> list[dict]:
    rows = (c for c in labels.get("contacts", []) if any(s <= c["frame"] <= e for s, e in rallies))
    return sorted((c for c in rows if kind == "any" or c["kind"] == kind), key=lambda c: c["frame"])


def _recall(events: pd.DataFrame, labels: dict, rallies: list[tuple[int, int]], kind: str, tol: int) -> dict:
    """Recall of one label kind inside the given (complete) rallies; an event may lie up to `tol` frames outside."""
    widened = [(start - tol, end + tol) for start, end in rallies]
    emitted = events[(events.type == {"paddle": "hit", "floor": "bounce"}[kind]) & _inside(events.frame, widened)]
    truth = _labels_inside(labels, rallies, kind)
    pairs = match_frames(emitted.frame.astype(int).tolist(), [c["frame"] for c in truth], tol)
    return dict(emitted=len(emitted), labelled=len(truth), matched=len(pairs), recall=_ratio(len(pairs), len(truth)))


def evaluate_events(labels: dict, run_dir: str | Path, tol: int = TOLERANCE_FRAMES) -> dict:
    """Score RUN/events (+ RUN/contacts when present) against human contact labels; rally frames inclusive.

    Precision, hitter and the candidates' types: inside every labelled rally (every candidate there has a verdict).
    Recall and bounce recall: only inside rallies marked `contacts_complete` (every contact there is labelled)."""
    every = _merged([(int(r["start_frame"]), int(r["end_frame"])) for r in labels.get("rallies", [])])
    if not every:
        raise ValueError("labels have no rallies: nothing evaluated (label rallies with S/E first)")
    complete = _merged(
        [(int(r["start_frame"]), int(r["end_frame"])) for r in labels["rallies"] if r.get("contacts_complete")]
    )
    run = Path(run_dir)
    _check_input(labels, run)
    table = read_table(run, "events").sort_values(["frame", "event_id"])
    events = table[_inside(table.frame, every)]
    contacts = _labels_inside(labels, every, "any")
    hits, paddle = events[events.type == "hit"], _labels_inside(labels, every, "paddle")
    hit_pairs = match_frames(hits.frame.astype(int).tolist(), [c["frame"] for c in paddle], tol)
    hitters = hits.player_id.tolist()
    correct = sum(hitters[i] is not None and hitters[i] == paddle[j]["player_id"] for i, j in hit_pairs)
    hit_recall, bounce_recall = (_recall(table, labels, complete, kind, tol) for kind in ("paddle", "floor"))
    # Emitted hits with no verdict of any kind nearby count against precision: the labeller left them blank.
    judged = match_frames(hits.frame.astype(int).tolist(), [c["frame"] for c in contacts], tol)
    result = {
        "tolerance_frames": tol,
        "rallies": len(every),
        "rally_frames": sum(e - s + 1 for s, e in every),
        "complete_rallies": len(complete),
        "complete_frames": sum(e - s + 1 for s, e in complete),
        "label_contacts": len(contacts),
        "hits": {
            "emitted": len(hits),
            "labelled": len(paddle),
            "matched": len(hit_pairs),
            "precision": _ratio(len(hit_pairs), len(hits)),
            "hitter_correct": int(correct),
            "hitter_share": _ratio(int(correct), len(hit_pairs)),
            "without_verdict": len(hits) - len(judged),
            "recall": hit_recall,
        },
        "bounces": {"recall": bounce_recall},
        "confusion": None,
    }
    if (run / "contacts.parquet").exists():
        candidates = pd.read_parquet(run / "contacts.parquet")
        candidates = candidates[_inside(candidates.frame, every)].sort_values(["frame", "contact_id"])
        result["run_candidates"] = len(candidates)
        result["confusion"] = _confusion(candidates, contacts, tol)
    return result


def _fmt(value: float | None) -> str:
    return "n/a" if value is None else f"{value:.3f}"


def format_report(result: dict) -> str:
    hits, hit_recall, bounce_recall = result["hits"], result["hits"]["recall"], result["bounces"]["recall"]
    every = f"[{result['rallies']} labelled rallies, {result['rally_frames']} frames]"
    complete = f"[{result['complete_rallies']} complete rallies, {result['complete_frames']} frames]"
    lines = [
        f"Rallies labelled: {result['rallies']} ({result['rally_frames']} frames), of which contacts complete: "
        f"{result['complete_rallies']} ({result['complete_frames']} frames); label contacts inside: "
        f"{result['label_contacts']}; tolerance +-{result['tolerance_frames']} frames",
        f"Hit precision:  {hits['matched']}/{hits['emitted']} = {_fmt(hits['precision'])}  {every}; "
        f"{hits['without_verdict']} of the emitted hits have no label within the tolerance (counted as wrong)",
        f"Hitter correct: {hits['hitter_correct']}/{hits['matched']} = {_fmt(hits['hitter_share'])}  {every}",
        f"Hit recall:     {hit_recall['matched']}/{hit_recall['labelled']} = {_fmt(hit_recall['recall'])}  {complete}",
        f"Bounce recall:  {bounce_recall['matched']}/{bounce_recall['labelled']} = {_fmt(bounce_recall['recall'])}"
        f"  {complete}",
    ]
    if not result["complete_rallies"]:
        lines.append("Recall needs rallies marked complete (key C in contact mode, once every contact is labelled).")
    confusion = result["confusion"]
    if confusion is None:
        lines.append("Confusion table unavailable: run has no contacts.parquet (older run).")
        return "\n".join(lines)
    columns = list(next(iter(confusion.values())))
    width = max(len(name) for name in list(confusion) + columns) + 1
    lines.append(
        f"Candidates inside labelled rallies: {result['run_candidates']}. Rows = run kind, columns = label kind {every}:"
    )
    lines.append("".rjust(width) + "".join(c.rjust(width) for c in columns))
    lines += [
        row.rjust(width) + "".join(str(n).rjust(width) for n in cells.values()) for row, cells in confusion.items()
    ]
    return "\n".join(lines)


def _check_input(labels: dict, run: Path) -> None:
    """Labels of another video (or another frame rate) must not be scored against this run."""
    info = run / "run.json"
    if not info.exists() or "fps" not in labels:
        return
    fps = json.loads(info.read_text(encoding="utf-8")).get("fps_source")
    if fps is not None and abs(float(fps) - float(labels["fps"])) > 1e-3 * float(fps):
        raise ValueError(f"labels are at {labels['fps']} fps, the run at {fps} fps: not the same video")


def load_labels(path: str | Path) -> dict:
    labels = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    if labels.get("schema_version") not in ("1.0", "1.1"):
        raise ValueError(f"unsupported labels.json schema_version: {labels.get('schema_version')}")
    return labels
