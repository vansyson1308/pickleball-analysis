# ruff: noqa -- QC probe (QC-owned): process rule P2 on labelled simulator pairs, for the L2 link evidence.
"""P2 check on real pipeline pairs instead of a hand-made generator.

Runs a qc.sim scenario (optionally with foot noise, `name@px`) through `analyze_detections`, records every L2 edge the
builder evaluates (`persons.edge_cost`, round-8 API: edge_cost(a, b, app, prm, model, ctx) -> (cost, ...) | None) and
labels it with the ground truth: same = the person owning a's last 15 samples owns b's first 15 samples.

Reports, per gap class (short < 1 s, mid 1-5 s, long >= 5 s):
- ordering: for every b whose immediate true predecessor (latest-ending same-person tracklet) was evaluated and has a
  competitor from another person, the share where the true edge has the lowest total cost (and the lowest motion term
  alone, `persons._meet`); the gap class is the true edge's gap;
- pairwise calibration of the total cost and of the motion term: for each b, d = cost(other person's a) - cost(true a)
  is the claimed log-LR "true vs other"; symmetrised pairs (d, 1), (-d, 0) binned by d, empirical share vs sigmoid(d)
  (P2: within 0.1 in every bin with >= 10 pairs). This tests p(b | a) itself; the "new person" term cancels.
- null_p95 (round 15): the 95 % point of the same max error for a perfectly calibrated term at this sample size
  (labels drawn from sigmoid(d)). Gate: max_err <= max(0.1, null_p95).

Usage: python qc/probes/m2/p2_terms.py end_change_match@8 crossings@8 [...]
Prints one `P2 {json}` line per scenario.
"""

import json
import sys
from collections import Counter
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

import pickleball_analysis as pa  # noqa: E402
import pickleball_analysis.track.persons as PS  # noqa: E402
from qc.sim import scenarios as S  # noqa: E402

EDGES: list[tuple] = []
_ec = PS.edge_cost


def _spy(a, b, app, prm, model, ctx=None):
    r = _ec(a, b, app, prm, model, ctx)
    if r is not None:
        g = b.t0 - a.t1
        dist, crosses = PS.walk_distance(a.p1, b.p0, a.s1, b.s0, prm)
        mot = PS._meet(a, b, g, prm, dist if crosses else None) if g > 0 else np.nan
        EDGES.append((a.tr, b.tr, float(r[0]), float(mot), float(g)))
    return r


PS.edge_cost = _spy


def _owner_fn(sc):
    mm = sc.match
    t = np.arange(mm.n_frames) / mm.fps
    pos = {p: mm.tracks[p].eval(t)[0] for p in mm.persons}

    def owner(tr, sl):
        c = Counter()
        for f, xy in list(zip(tr.frames, tr.xy))[sl]:
            d = {k: float(np.hypot(*(np.asarray(xy) - pos[k][f]))) for k in pos}
            k = min(d, key=d.get)
            c[k if d[k] < 0.8 else "none"] += 1
        return c.most_common(1)[0][0]

    return owner


def run(key: str) -> dict:
    name, _, px = key.partition("@")
    sc = S.ALL[name]()
    if px:
        sc = S.with_noise(sc, person_sigma_px=float(px))
    EDGES.clear()
    pa.analyze_detections(sc.stream(), sc.fps, sc.image_size, None, sc.match_meta())
    owner = _owner_fn(sc)
    last, first = {}, {}
    rows = []
    for a, b, cost, mot, g in EDGES:
        if a.tid not in last:
            last[a.tid] = owner(a, slice(-15, None))
        if b.tid not in first:
            first[b.tid] = owner(b, slice(0, 15))
        la, fb = last[a.tid], first[b.tid]
        if "none" in (la, fb):
            continue
        rows.append((b.tid, a.tid, la == fb, cost, mot, g))
    # immediate true predecessor of b = the latest-ending evaluated a owned by the same person
    by_b: dict[int, list] = {}
    for r in rows:
        by_b.setdefault(r[0], []).append(r)
    true_gap = {}
    for bt, rs in by_b.items():
        same = [r for r in rs if r[2]]
        if same:
            true_gap[bt] = min(r[5] for r in same)
    out = {}
    for cls, lo, hi in (("short", 0.0, 1.0), ("mid", 1.0, 5.0), ("long", 5.0, 1e9)):
        sel = [r for r in rows if lo <= r[5] < hi]
        n = tot = mot = 0
        for bt, rs in by_b.items():
            if bt not in true_gap or not (lo <= true_gap[bt] < hi) or len(rs) < 2:
                continue
            # competitors: every evaluated predecessor that is not the same person
            cand = [r for r in rs if not r[2] or r[5] == true_gap[bt]]
            if len(cand) < 2:
                continue
            n += 1
            tot += min(cand, key=lambda r: r[3])[2]
            mot += min(cand, key=lambda r: np.nan_to_num(r[4], nan=1e9))[2]
        # pairwise calibration (P2 ii): for each (true, other-person) predecessor pair of the same b,
        # d = cost(other) - cost(true) is the claimed log-LR "true vs other". Calibrated: among pairs with claimed d,
        # the true one is the more likely in sigmoid(d) of them. Symmetrised: (d, 1) and (-d, 0).
        cal = {}
        for term, j in (("total", 3), ("motion", 4)):
            ds = []
            for bt, rs in by_b.items():
                if bt not in true_gap or not (lo <= true_gap[bt] < hi):
                    continue
                tr_ = [r for r in rs if r[2] and r[5] == true_gap[bt]]
                if not tr_ or not np.isfinite(tr_[0][j]):
                    continue
                ds += [r[j] - tr_[0][j] for r in rs if not r[2] and np.isfinite(r[j])]
            d = np.clip(np.asarray(ds, float), -50, 50)
            x = np.r_[d, -d]
            y = np.r_[np.ones(len(d)), np.zeros(len(d))]
            rows_ = []
            edges_ = np.array([-np.inf, -4, -2, -1, 0, 1, 2, 4, np.inf])
            for lo_, hi_ in zip(edges_, edges_[1:]):
                m = (x >= lo_) & (x < hi_)
                if m.sum() >= 10:
                    rows_.append(
                        {
                            "bin": [float(lo_), float(hi_)],
                            "n": int(m.sum()),
                            "pred": round(float(np.mean(1 / (1 + np.exp(-x[m])))), 3),
                            "emp": round(float(y[m].mean()), 3),
                        }
                    )
            # null reference (round 15): the same measure on labels drawn from the claimed probabilities, i.e. what a
            # perfectly calibrated term would score at this sample size. A bin error is significant only above it.
            rng = np.random.default_rng(0)
            nulls = []
            for _ in range(500 if len(d) else 0):
                ys = (rng.random(len(d)) < 1 / (1 + np.exp(-d))).astype(float)
                yn = np.r_[ys, 1 - ys]
                errs = [
                    abs(float(np.mean(1 / (1 + np.exp(-x[m])))) - float(yn[m].mean()))
                    for lo_, hi_ in zip(edges_, edges_[1:])
                    if (m := (x >= lo_) & (x < hi_)).sum() >= 10
                ]
                nulls.append(max(errs, default=0.0))
            cal[term] = {
                "null_p95": round(float(np.percentile(nulls, 95)), 3) if nulls else 0.0,
                "pairs": len(d),
                "share_true_cheaper": round(float(np.mean(d > 0)), 3) if len(d) else None,
                "bins": rows_,
                "max_err": round(max((abs(r["pred"] - r["emp"]) for r in rows_), default=0.0), 3),
            }
        out[cls] = {
            "pairs": len(sel),
            "same": int(sum(r[2] for r in sel)),
            "b_with_choice": n,
            "order_total": round(tot / n, 3) if n else None,
            "order_motion": round(mot / n, 3) if n else None,
            "cal_total_max_err": cal["total"]["max_err"],
            "cal_motion_max_err": cal["motion"]["max_err"],
            "cal_total_null_p95": cal["total"]["null_p95"],
            "cal_motion_null_p95": cal["motion"]["null_p95"],
            "pairs_true_cheaper_total": cal["total"]["share_true_cheaper"],
            "calibration": cal,
        }
    return out


if __name__ == "__main__":
    for key in sys.argv[1:] or ["end_change_match@8", "crossings@8"]:
        res = run(key)
        for cls, v in res.items():
            print(key, cls, {k: v[k] for k in v if k != "calibration"}, flush=True)
        print("P2", json.dumps({key: res}, sort_keys=True), flush=True)
