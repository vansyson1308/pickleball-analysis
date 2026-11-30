"""Simulator truth as the contact scorer's second domain (ACCEPTANCE M4 round 2 A, Answer 33).

usage (repo root): python tools/sim_corpus.py OUT_ROOT [NAME ...] [--truth-only]   (default: every scenario)

Each scenario is a QC simulator generator (`qc/sim/scenarios.py`) at a seed >= 1000: every seed a test in
`tests/acceptance/**` uses is < 1000, so none of these streams is a gate's. The product analyses the detection stream
(`analyze_detections`, fully automatic) and this tool keeps what the scorer's training reads,
OUT_ROOT/<name>/{contacts,players,ball}.parquet and detections.jsonl.gz, plus truth.json:
- the true hits and bounces (frame, t);
- each rally's serve and last event times.
`tools/train_contact_scorer.py --sim-root OUT_ROOT` labels the candidates from it, and the model lists SCENARIOS. The
candidate layer does not depend on the scorer, so the corpus is the same whichever model analyses the streams.
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT)]
from pickleball_analysis import analyze_detections  # noqa: E402
from pickleball_analysis.io.detections import DETECTIONS_FILE, save_detections  # noqa: E402
from pickleball_analysis.io.writers import write_table  # noqa: E402
from qc.sim import scenarios as S  # noqa: E402
from qc.sim.rally import SimConfig  # noqa: E402

# name -> (generator, seed, detector changes[, simulator changes]): the generators of the gated M3 / M4 rally, score,
# fault, parity and crossing tests (not basic_game, high_fps, singles_game), seeds >= 1000, and one weaker detector.
# Generator "simconfig" is QC's `make` on a SimConfig with the given simulator changes (M5 round 2 a3: one-shot serve
# faults oversampled, F-v2-60; the gated scenes serve 5 % faults).
SCENARIOS = {
    "ecm1001": ("end_change_match", 1001, {}),
    "full1002": ("full_game", 1002, {}),
    "twob1003": ("two_bounce_faults", 1003, {}),
    "nvz1004": ("nvz_faults", 1004, {}),
    "parity1005": ("parity_errors", 1005, {}),
    "cross1006": ("crossings", 1006, {}),
    "weak1007": (
        "end_change_match",
        1007,
        dict(ball_drop_p=0.15, ball_drop_near_player_p=0.4, ball_fp_rate=0.3, ball_sigma_px=2.0),
    ),  # fmt: skip
    "pose1008": ("technique_cases", 1008, {}),
    "serve1009": ("simconfig", 1009, {}, dict(max_rallies=40, p_serve_error=0.4)),
    "serve1010": ("simconfig", 1010, {}, dict(max_rallies=40, p_serve_error=0.4, p_stack=0.15, p_poach=0.25)),
}
assert all(spec[1] >= 1000 for spec in SCENARIOS.values()), "simulator seeds below 1000 belong to the gates"


def scenario(name: str):
    generator, seed, noise, *sim = SCENARIOS[name]
    if generator == "simconfig":
        sc = S.make(f"simconfig[{seed}]", SimConfig(seed=seed, **sim[0]))
    else:
        sc = getattr(S, generator)(seed)
    return S.with_noise(sc, **noise) if noise else sc


def truth(sc) -> dict:
    """The true contacts and each rally's span: from its serve to its last hit or bounce, or its recorded end if later."""
    ev = sc.gt.events
    rallies = []
    for r in sc.gt.rallies.itertuples():
        mine = ev[ev.type.isin(["hit", "bounce"]) & ev["attrs"].str.contains(f'"rally_id": {int(r.rally_id)}[,}}]')]
        last = float(mine.t.max()) if len(mine) else float(r.t_end)
        rallies.append(dict(rally_id=int(r.rally_id), t_start=float(r.t_start), t_last=max(last, float(r.t_end))))
    pick = lambda kind: [dict(frame=int(e.frame), t=float(e.t)) for e in ev[ev.type == kind].itertuples()]  # noqa: E731
    return dict(fps=float(sc.fps), hits=pick("hit"), bounces=pick("bounce"), rallies=rallies)


def main() -> None:
    args = [a for a in sys.argv[1:] if a != "--truth-only"]
    out, names = Path(args[0]), args[1:] or list(SCENARIOS)
    for name in names:
        t0 = time.time()
        sc = scenario(name)
        if "--truth-only" in sys.argv:  # the tables are there: rewrite truth.json only
            (out / name / "truth.json").write_text(json.dumps(dict(truth(sc), scenario=list(SCENARIOS[name]))))
            continue
        stream = list(sc.stream())
        md = analyze_detections(stream, sc.fps, sc.image_size, None, sc.match_meta())
        d = out / name
        d.mkdir(parents=True, exist_ok=True)
        for table in ("contacts", "players", "ball"):
            write_table(getattr(md, table), table, d)
        save_detections(stream, d / DETECTIONS_FILE)
        (d / "truth.json").write_text(json.dumps(dict(truth(sc), scenario=list(SCENARIOS[name]))), encoding="utf-8")
        print(
            f"{name}: {len(md.contacts)} candidates, {len(sc.gt.rallies)} rallies, {time.time() - t0:.0f} s", flush=True
        )


if __name__ == "__main__":
    main()
