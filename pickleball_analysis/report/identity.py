"""Aggregate assignment evidence into per-rally review confidence."""

import json

import numpy as np


def annotate_identity(rallies, players, tracker, fps: float) -> list[int]:
    ids = sorted({entry.player_id for entry in tracker.proposal.entries})
    needed = []
    for index, rally in rallies.iterrows():
        start, end = float(rally.t_start), float(rally.t_end)
        rows = players[players.t.between(start, end)]
        evidence = {pid: [] for pid in ids}
        for track in tracker.tracklets:
            assignment = tracker.ids.get(track.tid)
            if assignment is None or assignment[0] not in evidence:
                continue
            count = sum(start <= t <= end for t in track.times)
            if count:
                evidence[assignment[0]].append((tracker.confidence[track.tid], count))
        confidence = {}
        for pid in ids:
            samples = evidence[pid]
            margin = np.average([c for c, _ in samples], weights=[n for _, n in samples]) if samples else 0.0
            coverage = min(1.0, int((rows.player_id == pid).sum()) / max(1, round((end - start) * fps) + 1))
            confidence[pid] = float(margin * coverage)
        flags = ["low_identity_conf"] if any(v < tracker.cfg.players.review_conf for v in confidence.values()) else []
        rallies.at[index, "identity_conf"] = json.dumps(confidence, sort_keys=True)
        rallies.at[index, "review_flags"] = json.dumps(flags)
        if flags:
            needed.append(int(rally.rally_id))
    return needed
