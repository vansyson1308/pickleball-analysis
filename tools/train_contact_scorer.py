"""Train the contact scorer (DECISIONS D23, ACCEPTANCE M3 round 10) on the verified corpus; leave-one-clip-out by design.

usage (repo root): python tools/train_contact_scorer.py RUN_ROOT --train CLIP [CLIP ...] --out MODEL.json
                   [--log LOG] [--eval CLIP ...] [--seed 20261121] [--corpus-csv CSV]

RUN_ROOT holds one directory per clip with the candidate layer's tables (contacts.parquet, players.parquet, ball.parquet,
detections.jsonl.gz) — the builder's frozen round-9 runs, or QC's reproduction of them on L. The corpus is rebuilt here
from committed sources only: QC's audits (rounds 3–9: their events, and their blind re-judgements of builder items, which override the
builder's verdict; an item QC found unclear leaves), the builder's judged samples and miss-check windows of rounds 7–8
(docs/M3_BUILDER_SAMPLES_R7_R8.jsonl) and round 9 (docs/M3_ROUND9_AUDIT.jsonl). Each item is matched to the nearest
candidate within ±3 frames; unclear verdicts, items without a label and unmatched items are left out (counted in the
log). Women (pirates-women)
never trains. Both heads are boosted depth-2 trees (default; one vs rest for the type) or logistic regressions (--kind lr),
their size (or L2 strength) chosen by grouped cross-validation inside the training clips; every training row also enters
once with its pose masked (the simulator and some clips have none). The model records the input tables' and the corpus'
hashes; floats are rounded to 9 significant digits, so the same inputs and numpy give the same file.

The same file holds the decoder's transition constants (missed contact, rally start, rally end) and the in-play prior
correction, fitted by maximum likelihood on the training clips' corpus under the decoder (tools/fit_transitions.py;
ACCEPTANCE M4 round 1 A). Their emissions come from heads of the chosen sizes that did not see the candidate's 120-s
block (five folds of the blocks, seed + 1), and the model records every configuration value the features and the decoder
read (`scorer.CONFIG`). The fit starts from round 10's hand-set constants (start = the log-odds of hits.min_contact_conf,
miss = end = half of it, a serve's own end = start, prior 0). It is always run and recorded (`transitions_fit`);
`--transitions round10` keeps round 10's constants in use (`transitions`): on this corpus the fit drives the
unexplained-end cost to its bound 0, lowers the start cost and trades dead time for retention (docs/M4_ROUND1_EVIDENCE.md,
CURRENT Question 33). The serve-fault constant (the serve -> end path, M5 Answer 48) is then fitted alone by maximum
likelihood on the same corpus, with miss, start, end at round 10's values and both domains' priors at the product's 0
(the label noise of each domain fitted with it) and recorded (`transitions_fit.serve_fault`); `--transitions
round10_serve_fault` puts it in use with round 10's other constants, `round10` keeps round 10's serve-fault cost (the
start's), and `fit` uses the full fit's. M5 round 3 measured the fitted constant and kept round 10's: on Daytona it
breaks points into one-shot rallies (docs/M5_ROUND3_EVIDENCE.md).

Simulator truth is a second domain (ACCEPTANCE M4 round 2 A, Answer 33): `--sim-root` names the clips
tools/sim_corpus.py wrote (seeds >= 1000; the model lists their scenarios and seeds).
- **Labels:** every candidate of a simulator clip is labelled from truth (`sim_labels`).
- **Training:** the simulator clips train every model, the LOCO ones included; they are never evaluated as D-PUB.
- **Weights:** each domain enters with the same total weight, so a simulator row weighs (D-PUB rows) / (simulator rows)
  of the training set (per head; in the fit per labelled candidate).
- **Imputation and scale** come from the D-PUB rows only: the product's missing evidence is filled as on real footage.
- **The fit:** it gives each domain its own in-play prior and label noise; the model keeps the D-PUB prior, the one
  the product uses everywhere.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.optimize import minimize

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
import fit_transitions as FT  # noqa: E402

from pickleball_analysis.config import load_config  # noqa: E402
from pickleball_analysis.events import rally_decode as R  # noqa: E402
from pickleball_analysis.events import scorer  # noqa: E402
from pickleball_analysis.io.detections import DETECTIONS_FILE, load_detections  # noqa: E402

AUDITS = [f"m3_round{r}_events_audit.json" for r in ("3", "4", "4b", "5", "6", "7", "8", "9", "10")]
# the builder's verified samples (QC re-judges a part blind each round) -> the round an item without its own `round` belongs to
LEDGERS = {"docs/M3_ROUND9_AUDIT.jsonl": "r9", "docs/M3_BUILDER_SAMPLES_R7_R8.jsonl": "r7", "docs/M3_ROUND10_AUDIT.jsonl": "r10",
           "docs/M4_ROUND1_AUDIT.jsonl": "m4r1"}  # fmt: skip
WOMEN = "pirates-women"
DEAD_WORDS = ("dead time", "dribble", "pre-serve", "rolling", "picks", "picked", "scooped", "tossed", "dropped", "fed back",
              "walking", "caught", "carried", "dead ball", "dead-time", "before the serve")  # fmt: skip
NEGATIONS = ("no contact", "no paddle", "ring with no", "not a contact", "no ball", "no player", "no deflection",
             "another court", "court behind")  # fmt: skip
NONE_WORDS = ("in the hand", "by hand", "in his hand", "hand,", "hand)", "hand ", "tossed", "released", "caught", "catch",
              "carried", "mid-flight", "in flight", "middle of a flight", "lying still", "at rest", "rolling")  # fmt: skip
PADDLE = re.compile(r"paddle contact|scoop|\btaps?\b|on the paddle")
# a false event's note that shows the ball in play
IN_FLIGHT = ("mid-flight", "in flight", "middle of a flight", "play on", "plays it after")
LAMBDAS = (0.1, 0.3, 1.0, 3.0, 10.0, 30.0, 100.0, 300.0)  # L2 strength per training row
TOL = 3  # frames: an item matches the nearest candidate this close
POSE_WEIGHT = 0.5  # weight of a training row's pose-masked copy
ROUNDS = (50, 100, 200)  # boosted trees: ensemble sizes the CV chooses from
RATE, LEAF_L2 = 0.1, 1.0  # boosting shrinkage; L2 on a leaf's Newton step
QUANTILES = (0.1, 0.25, 0.5, 0.75, 0.9)  # candidate thresholds of a split, per feature within its node


def true_type(note: str) -> str | None:
    """The contact a false or dead-time verdict's note names (ordered rules; None: the note does not say)."""
    n = note.lower()
    if "typed hit" in n and any(w in n for w in ("floor", "bounce", "dribble")):
        return "floor"
    if "typed bounce" in n and "paddle" in n:
        return "paddle"
    if any(w in n for w in NEGATIONS):  # "no paddle contact", "net tape ... no contact": not a contact
        return "none"
    if PADDLE.search(n):
        return "paddle"
    if any(w in n for w in NONE_WORDS):
        return "none"
    if any(w in n for w in ("dribble", "bounce", "floor contact", "drop")):
        return "floor"
    return None


def emitted(kind: str) -> str:
    return "paddle" if kind == "hit" else "floor"


def labelled(item_type: str, verdict: str, dead: bool, note: str) -> tuple[str | None, int | None, str]:
    """(type label, in-play label, rule) of one judged event."""
    if verdict in ("correct", "true"):
        return emitted(item_type), (0 if dead else 1), "verdict"
    if dead:
        return true_type(note), 0, "dead"
    kind = true_type(note)  # not a contact of its type, not dead time: in play when the note shows play
    live = kind in ("paddle", "floor") or any(w in note.lower() for w in IN_FLIGHT)
    return kind, (1 if live else None), "note"


QC_VERDICT = {"Y": "true", "correct": "true", "N": "false", "false": "false", "U": "unclear", "unclear": "unclear",
              "dead_time": "dead"}  # fmt: skip


def rejudged() -> dict[str, tuple[str, str]]:
    """QC's blind re-judgements of builder items: item id -> (verdict, note), never by clip and frame (Question 30 b);
    rounds 7-8 name an item by its key within the round's sample (id = round + key), later rounds by its id. QC's
    verdict wins, unless QC's note lets the builder's verdict stand. Later audits replace earlier ones."""
    out = {}
    for name in AUDITS:
        for r in json.loads((ROOT / "qc" / "audits" / name).read_text(encoding="utf-8")).get("builder_rejudge", []):
            if "verdict stands" not in r.get("qc_note", "").lower():
                key = r.get("builder_id") or f"{name[len('m3_round') : -len('_events_audit.json')]}{r['builder_key']}"
                out[key] = (QC_VERDICT[r["qc"]], r.get("qc_note", ""))
    return out


def corpus_items() -> list[dict]:
    """Every judged item of the committed sources: clip, frame, source and labels (type / play may be None)."""
    out: list[dict] = []
    qc = rejudged()
    for name in AUDITS:
        audit = json.loads((ROOT / "qc" / "audits" / name).read_text(encoding="utf-8"))
        legacy = name[8:10] not in ("8_",)
        for e in audit.get("events", []):
            if e["verdict"] == "unclear":
                continue
            note = e.get("note", "")
            dead = bool(e.get("dead_time")) or (
                e["verdict"] == "false" and legacy and any(w in note.lower() for w in DEAD_WORDS)
            )
            kind, play, rule = labelled(e["type"], e["verdict"], dead, note)
            out.append(dict(clip=e["video_id"], frame=int(e["frame"]), source=f"qc:{name[3:-18]}", type=kind, play=play,
                            rule=rule, window=None))  # fmt: skip
    for ledger, default_round in LEDGERS.items():
        for line in (ROOT / ledger).read_text(encoding="utf-8").splitlines():
            x = json.loads(line)
            src = f"builder:{x.get('round', default_round)}"
            verdict, note = qc.get(x.get("id"), (x.get("verdict"), x.get("note", "")))
            if x["sample"] == "precision" and verdict != "unclear":
                dead = verdict == "dead" or (verdict == x["verdict"] and bool(x.get("dead_time")))
                dead = dead or (verdict == "false" and any(w in note.lower() for w in DEAD_WORDS))
                kind, play, rule = labelled(x["type"], verdict, dead, note)
                out.append(dict(clip=x["clip"], frame=int(x["frame"]), source=src, type=kind, play=play, rule=rule,
                                window=None))  # fmt: skip
            elif x["sample"] == "miss_check":
                out.extend(window_items(x, src))
    return out


def _frame(f) -> int:
    return int(f["frame"]) if isinstance(f, dict) else int(f)


def window_items(x: dict, src: str) -> list[dict]:
    """Contacts a judged window names (typed in round 9), and the window itself for its other candidates."""
    span = (int(x["start"]), int(x["end"]))
    base = dict(clip=x["clip"], source=f"{src}:window", rule="window", window=None, live=None)
    if x["where"] == "outside":  # judged dead time: every candidate inside is not in play
        return [dict(base, frame=-1, type=None, play=0, rule="outside", window=span)]
    played = [(_frame(f), kind) for key, kind in (("found_hits", "paddle"), ("missed_hits", "paddle"),
              ("found_bounces", "floor"), ("missed_bounces", "floor")) for f in x.get(key, [])]  # fmt: skip
    # round 8: contacts missed in play, type not recorded
    played += [(int(f), None) for f in x.get("missed_frames", [])]
    all_real = not x.get("false") and x.get("found") == len(x.get("emitted", []))  # rounds 7–8: every ring a contact
    if "found_hits" not in x and all_real:
        played += [(int(e["frame"]), None) for e in x.get("emitted", [])]
    items = [dict(base, frame=f, type=kind, play=1) for f, kind in played]
    # between two contacts of play a second apart the ball is in play: a non-contact there is labelled in play
    live = (min(f for f, _ in played), max(f for f, _ in played)) if len(played) > 1 else None
    for f in map(_frame, x.get("false_emissions", [])):
        items.append(dict(base, frame=f, type="none", play=1 if live and live[0] <= f <= live[1] else None))
    if "found_hits" in x and not x.get("unclear"):  # fully listed: any other candidate in the window is no contact
        items.append(dict(base, frame=-1, type="none", play=None, rule="unlisted", window=span, live=live))
    return items


USED = {"contacts.parquet": ["frame", "t", "kind", "player_id", "u", "v", "conf", "evidence"],
        "players.parquet": ["frame", "t", "player_id", "team", "x", "y", "speed"],
        "ball.parquet": ["frame", "t", "u", "v", "source"]}  # fmt: skip


def sha(path: Path) -> str:
    """16 hex of the sha256 of what the scorer reads: the used columns as CSV (parquet bytes carry the writer's version),
    the detections file as it is (a frozen input)."""
    if path.name in USED:
        data = pd.read_parquet(path, columns=USED[path.name]).to_csv(index=False, lineterminator="\n").encode()
    else:
        data = path.read_bytes()
    return hashlib.sha256(data).hexdigest()[:16]


def rounded(x):
    """Floats to 9 significant digits (lists and dicts walked); refuses NaN and infinity."""
    if isinstance(x, float):
        if not np.isfinite(x):
            raise ValueError("a non-finite number in the model")
        return float(f"{x:.9g}")
    if isinstance(x, dict):
        return {k: rounded(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [rounded(v) for v in x]
    return x


def clip_tables(run: Path, cfg) -> tuple[pd.DataFrame, np.ndarray, pd.DataFrame]:
    contacts = pd.read_parquet(run / "contacts.parquet").sort_values(["t", "contact_id"]).reset_index(drop=True)
    players, ball = pd.read_parquet(run / "players.parquet"), pd.read_parquet(run / "ball.parquet")
    stream = sorted(load_detections(run / DETECTIONS_FILE), key=lambda fd: fd.frame)
    return contacts, scorer.features(contacts, players, cfg, ball, stream), players


def match(items: list[dict], contacts: pd.DataFrame) -> tuple[list[tuple[int, dict]], dict]:
    """(candidate index, labels) pairs. Each label (type, play) of a candidate comes from the first item that gives it
    (QC audits come first); a later item only fills a label left open, its disagreements are counted. An item without
    a label claims nothing (counted). A window item labels its candidates in play inside its `live` span. A row keeps
    the source and rule of its first item."""
    frames, taken = contacts.frame.to_numpy(), {}
    stats = {"unmatched": 0, "duplicate": 0, "disagree": 0, "unlabelled": 0}
    for item in items:
        if item["type"] is None and item["play"] is None:
            stats["unlabelled"] += 1
            continue
        if item["window"] is not None:
            a, b = item["window"]
            idx = np.flatnonzero((frames >= a) & (frames <= b))
            named = {int(o["frame"]) for o in items if o["window"] is None and o["source"] == item["source"]
                     and a <= o["frame"] <= b}  # fmt: skip
            idx = [i for i in idx if not any(abs(frames[i] - f) <= TOL for f in named)]
        else:
            near = np.flatnonzero(np.abs(frames - item["frame"]) <= TOL)
            idx = [near[np.argmin(np.abs(frames[near] - item["frame"]))]] if len(near) else []
            stats["unmatched"] += not idx
        for i in idx:
            live = item.get("live")
            mine = dict(item, play=1) if live is not None and live[0] <= frames[i] <= live[1] else item
            if i not in taken:
                taken[i] = mine
                continue
            first = taken[i]
            stats["duplicate"] += 1
            stats["disagree"] += any(None not in (first[k], mine[k]) and first[k] != mine[k] for k in ("type", "play"))
            taken[i] = {**first, **{k: mine[k] for k in ("type", "play") if first[k] is None}}
    return [(int(i), item) for i, item in taken.items()], stats


def fit(x: np.ndarray, y: np.ndarray, w: np.ndarray, k: int, lam: float) -> tuple[np.ndarray, np.ndarray]:
    """L2-regularised logistic regression (k = 1 binary, else multinomial) by L-BFGS; deterministic."""
    n, d = x.shape
    cols = max(k, 1)
    target = np.eye(k)[y] if k > 1 else y[:, None].astype(float)

    def loss(theta):
        coef, bias = theta[: d * cols].reshape(cols, d), theta[d * cols :]
        z = x @ coef.T + bias
        if k > 1:
            z = z - z.max(axis=1, keepdims=True)
            logp = z - np.log(np.exp(z).sum(axis=1, keepdims=True))
            p = np.exp(logp)
            nll = -(w[:, None] * target * logp).sum()
            grad_z = w[:, None] * (p - target)
        else:
            nll = (w * (np.logaddexp(0, z[:, 0]) - target[:, 0] * z[:, 0])).sum()
            grad_z = (w * (1 / (1 + np.exp(-z[:, 0])) - target[:, 0]))[:, None]
        value = nll / w.sum() + lam / 2 * (coef**2).sum() / w.sum() * len(w) / n
        grad = np.r_[(grad_z.T @ x / w.sum() + lam * coef / n * len(w) / w.sum()).ravel(), grad_z.sum(axis=0) / w.sum()]
        return value, grad

    res = minimize(loss, np.zeros(d * cols + cols), jac=True, method="L-BFGS-B", options=dict(maxiter=2000))
    return res.x[: d * cols].reshape(cols, d), res.x[d * cols :]


def predict(coef: np.ndarray, bias: np.ndarray, x: np.ndarray, k: int) -> np.ndarray:
    z = x @ coef.T + bias
    if k > 1:
        z = z - z.max(axis=1, keepdims=True)
        return np.exp(z) / np.exp(z).sum(axis=1, keepdims=True)
    return 1 / (1 + np.exp(-z[:, 0]))


def log_loss(p: np.ndarray, y: np.ndarray, k: int, w: np.ndarray | None = None) -> float:
    p = np.clip(p, 1e-6, 1 - 1e-6)
    each = np.log(p[np.arange(len(y)), y]) if k > 1 else y * np.log(p) + (1 - y) * np.log(1 - p)
    return float(-np.average(each, weights=w))


def _leaf(g: np.ndarray, h: np.ndarray, w: np.ndarray) -> float:
    return float(-(g * w).sum() / ((h * w).sum() + LEAF_L2))


def _split(z, g, h, w, idx):
    """The best (feature, threshold) of a node by the Newton gain; None when no split helps."""
    best, gw, hw = (1e-9, None), g[idx] * w[idx], h[idx] * w[idx]
    big_g, big_h = gw.sum(), hw.sum() + LEAF_L2
    for j in range(z.shape[1]):
        v = z[idx, j]
        for q in np.unique(np.quantile(v, QUANTILES)):
            left = v <= q
            if left.all() or not left.any():
                continue
            gl, hl = gw[left].sum(), hw[left].sum() + LEAF_L2
            gain = gl * gl / hl + (big_g - gl) ** 2 / (big_h - hl + LEAF_L2) - big_g * big_g / big_h
            if gain > best[0]:  # the threshold sits midway between the values it separates: robust to rounding
                best = (gain, (j, float((v[left].max() + v[~left].min()) / 2)))
    return best[1]


def _tree(z, g, h, w) -> list:
    """One depth-2 tree in `scorer.boosted`'s format."""
    root = np.arange(len(z))
    split = _split(z, g, h, w, root)
    if split is None:
        v = _leaf(g, h, w)
        return [0, 1e30, [-1, 0.0, v, v], [-1, 0.0, v, v]]
    j, q = split
    sides = []
    for idx in (root[z[:, j] <= q], root[z[:, j] > q]):
        s = _split(z, g, h, w, idx) if len(idx) > 10 else None
        if s is None:
            v = _leaf(g[idx], h[idx], w[idx])
            sides.append([-1, 0.0, v, v])
        else:
            lo, hi = idx[z[idx, s[0]] <= s[1]], idx[z[idx, s[0]] > s[1]]
            sides.append([s[0], s[1], _leaf(g[lo], h[lo], w[lo]), _leaf(g[hi], h[hi], w[hi])])
    return [j, q, *sides]


def _logit_mean(y: np.ndarray, w: np.ndarray) -> float:
    p0 = np.clip((y * w).sum() / max(w.sum(), 1e-12), 1e-3, 1 - 1e-3)
    return float(np.log(p0 / (1 - p0)))


def boost(z: np.ndarray, y: np.ndarray, w: np.ndarray, rounds: int, sim: np.ndarray | None = None) -> dict:
    """Boosted depth-2 trees on the logistic loss (binary y). With `sim` (the simulator rows) each domain starts from
    its own base log-odds, so the trees learn what the domains share; the head keeps D-PUB's base (the product's) and
    records the simulator's (`domain_base`, training only)."""
    sim = np.zeros(len(y), dtype=bool) if sim is None else sim
    head = dict(base=_logit_mean(y[~sim], w[~sim]), rate=RATE, trees=[])
    if sim.any():
        head["domain_base"] = dict(sim=_logit_mean(y[sim], w[sim]))
    f = np.where(sim, head.get("domain_base", {}).get("sim", head["base"]), head["base"])
    for _ in range(rounds):
        p = 1 / (1 + np.exp(-f))
        tree = _tree(z, p - y, p * (1 - p), w)
        head["trees"].append(tree)
        f += RATE * (scorer.boosted(dict(base=0.0, rate=1.0, trees=[tree]), z))
    return head


def boost_predict(parts: list[dict], z: np.ndarray, k: int, rounds: int, sim: np.ndarray | None = None) -> np.ndarray:
    """The heads' probabilities; simulator rows (`sim`) from their own base, as in training (cross-validation only)."""
    sim = np.zeros(len(z), dtype=bool) if sim is None else sim
    shift = [np.where(sim, h.get("domain_base", {}).get("sim", h["base"]) - h["base"], 0.0) for h in parts]
    logit = np.column_stack(
        [scorer.boosted({**h, "trees": h["trees"][:rounds]}, z) + s for h, s in zip(parts, shift, strict=True)]
    )
    p = 1 / (1 + np.exp(-logit))
    return p / p.sum(axis=1, keepdims=True) if k > 1 else p[:, 0]


def boost_heads(z: np.ndarray, y: np.ndarray, w: np.ndarray, k: int, rounds: int, sim=None) -> list[dict]:
    return (
        [boost(z, (y == c).astype(float), w, rounds, sim) for c in range(k)]
        if k > 1
        else [boost(z, y.astype(float), w, rounds, sim)]
    )


def masked(x: np.ndarray) -> np.ndarray:
    out = x.copy()
    for name in scorer.POSE:
        out[:, scorer.FEATURES.index(name)] = np.nan
    out[:, scorer.FEATURES.index("pose_missing")] = 1.0
    return out


def sim_labels(contacts: pd.DataFrame, truth: dict) -> list[dict]:
    """Every candidate of a simulator clip labelled from truth.
    - The nearest candidate within +-TOL frames of a true hit is a paddle contact, of a true bounce a floor contact
      (a hit's wins a candidate both claim); every other candidate is none.
    - In play from a rally's serve to its last hit or bounce (+-TOL frames).
    - The state before a rally's first candidate is dead time, before its later ones play."""
    frames, times = contacts.frame.to_numpy(), contacts.t.to_numpy(float)
    kind = np.full(len(frames), "none", dtype=object)
    for key, label in (("bounces", "floor"), ("hits", "paddle")):
        for e in truth[key]:
            near = np.flatnonzero(np.abs(frames - e["frame"]) <= TOL)
            if len(near):
                kind[near[np.argmin(np.abs(frames[near] - e["frame"]))]] = label
    play, before, slack = np.zeros(len(times), dtype=int), [None] * len(times), TOL / truth["fps"]
    for r in truth["rallies"]:
        inside = np.flatnonzero((times >= r["t_start"] - slack) & (times <= r["t_last"] + slack))
        play[inside] = 1
        for n, i in enumerate(inside):
            before[i] = "live" if n else "dead"
    return [dict(index=i, type=str(kind[i]), play=int(play[i]), before=before[i]) for i in range(len(times))]


def one_shot(contacts: pd.DataFrame, truth: dict) -> np.ndarray:
    """The simulator candidates inside a rally with one true hit (a serve fault or an ace), serve to last event +-TOL."""
    times, hits, slack = contacts.t.to_numpy(float), np.array([e["t"] for e in truth["hits"]]), TOL / truth["fps"]
    out = np.zeros(len(times), dtype=bool)
    for r in truth["rallies"]:
        a, b = r["t_start"] - slack, r["t_last"] + slack
        if ((hits >= a) & (hits <= b)).sum() == 1:
            out |= (times >= a) & (times <= b)
    return out


def domain_weights(domains: np.ndarray) -> np.ndarray:
    """Row weights giving each domain the same total: a simulator row weighs (D-PUB rows) / (simulator rows)."""
    sim = domains == "sim"
    return np.where(sim, (~sim).sum() / max(sim.sum(), 1), 1.0)


def head(name: str, x: np.ndarray, y: np.ndarray, groups: np.ndarray, k: int, prep, seed: int, log, kind: str,
         rw: np.ndarray, sim: np.ndarray | None = None) -> dict:  # fmt: skip
    """Choose the L2 strength (lr) or the ensemble size (trees) by 5-fold grouped CV inside the training rows (log-loss
    weighted by the row weights `rw`), then fit on all of them."""
    rng = np.random.default_rng(seed)
    blocks = np.unique(groups)
    fold_of = dict(zip(blocks, rng.permutation(len(blocks)) % 5, strict=True))
    folds = np.array([fold_of[g] for g in groups])
    log(f"  {name}: {len(y)} rows, classes {np.bincount(y, minlength=max(k, 2)).tolist()}, {len(blocks)} time blocks")
    params = LAMBDAS if kind == "lr" else ROUNDS
    total = dict.fromkeys(params, 0.0)
    for f in range(5):
        tr, te = folds != f, folds == f
        if not te.any() or len(np.unique(y[tr])) < max(k, 2):
            continue
        xt, wt = prep(np.vstack([x[tr], masked(x[tr])])), np.r_[rw[tr], POSE_WEIGHT * rw[tr]]
        yt, ze = np.r_[y[tr], y[tr]], prep(x[te])
        st = None if sim is None else np.r_[sim[tr], sim[tr]]
        parts = boost_heads(xt, yt, wt, k, max(ROUNDS), st) if kind == "trees" else None
        for param in params:
            if kind == "lr":
                p = predict(*fit(xt, yt, wt, k, param), ze, k)
            else:
                p = boost_predict(parts, ze, k, param, None if sim is None else sim[te])
            total[param] += log_loss(p, y[te], k, rw[te]) * rw[te].sum()
    for param in params:
        log(f"    {'lambda' if kind == 'lr' else 'trees'} {param:6.2f}: CV log-loss {total[param] / rw.sum():.4f}")
    best = min(params, key=lambda q: total[q])
    cv = round(total[best] / rw.sum(), 4)
    xa, ya = prep(np.vstack([x, masked(x)])), np.r_[y, y]
    wa = np.r_[rw, POSE_WEIGHT * rw]
    log(f"    chosen {'lambda' if kind == 'lr' else 'trees'} {best} (CV log-loss {cv:.4f})")
    if kind == "trees":
        parts = boost_heads(xa, ya, wa, k, best, None if sim is None else np.r_[sim, sim])
        return (
            dict(heads=parts, rounds=best, cv_log_loss=cv) if k > 1 else dict(**parts[0], rounds=best, cv_log_loss=cv)
        )
    coef, bias = fit(xa, ya, wa, k, best)
    return dict(coef=coef.tolist() if k > 1 else coef[0].tolist(), intercept=bias.tolist() if k > 1 else float(bias[0]),
                l2=best, cv_log_loss=cv)  # fmt: skip


def fold_heads(model: dict, x: np.ndarray, y_type: np.ndarray, y_play: np.ndarray, kind: str, domains) -> dict:
    """The model with both heads refitted at their chosen sizes on these rows (each also once with its pose masked)."""
    out = dict(model)
    for name, y, k in (("type", y_type, 3), ("play", y_play, 1)):
        rows, labels = x[~np.isnan(y)], y[~np.isnan(y)].astype(int)
        z = scorer.standardise(model, np.vstack([rows, masked(rows)]))
        rw = domain_weights(domains[~np.isnan(y)])
        yy, ww = np.r_[labels, labels], np.r_[rw, POSE_WEIGHT * rw]
        if kind == "trees":
            sim = domains[~np.isnan(y)] == "sim"
            parts = boost_heads(z, yy, ww, k, model[name]["rounds"], np.r_[sim, sim])
            out[name] = dict(heads=parts) if k > 1 else parts[0]
        else:
            coef, bias = fit(z, yy, ww, k, model[name]["l2"])
            out[name] = dict(coef=coef.tolist() if k > 1 else coef[0].tolist(),
                             intercept=bias.tolist() if k > 1 else float(bias[0]))  # fmt: skip
    return out


def out_of_fold(model: dict, kind: str, rows: dict, clips: dict, seed: int) -> dict:
    """P(type) and P(play) of every candidate of the training clips from heads that did not see its 120-s block (five
    folds of the blocks of all their candidates)."""
    every = sorted({b for c in clips.values() for b in c["blocks"]})
    fold_of = dict(zip(every, np.random.default_rng(seed + 1).permutation(len(every)) % 5, strict=True))
    row_fold = np.array([fold_of[b] for b in rows["blocks"]])
    out = {name: (np.zeros((len(c["x"]), 3)), np.zeros(len(c["x"]))) for name, c in clips.items()}
    for f in range(5):
        keep = row_fold != f
        part = fold_heads(model, rows["x"][keep], rows["type"][keep], rows["play"][keep], kind, rows["domain"][keep])
        for name, c in clips.items():
            mine = np.array([fold_of[b] == f for b in c["blocks"]])
            if mine.any():
                out[name][0][mine], out[name][1][mine] = scorer.probabilities(part, c["x"][mine])
    return out


def round10(cfg) -> np.ndarray:
    """Round 10's hand-set constants (miss, start, end, serve fault, prior, logit eps): the fit's start. A serve's own end
    cost a start until M5 Answer 48."""
    g = float(np.log(cfg.hits.min_contact_conf / (1 - cfg.hits.min_contact_conf)))
    return np.array([g / 2, g, g / 2, g, 0.0, np.log(0.05 / 0.95)])


def transitions_fit(cfg, table: pd.DataFrame, clips: dict, oof: dict, log) -> tuple[dict, dict]:
    """The decoder's constants and the in-play prior by maximum likelihood on the training clips' corpus (D-PUB and,
    when given, the simulator: each domain with its own prior and label noise, and the same total weight)."""
    data = []
    for name, c in sorted(clips.items()):
        costs = scorer.costs_from(*oof[name])
        candidates, times, _, groups, relaxed = R.prepared(c["contacts"], c["players"], cfg, costs)
        steps = R.steps_of(candidates, times, cfg, groups, relaxed)
        masks, before, skipped = {}, {}, 0
        for r in table[table["clip"] == name].itertuples():
            kind, play = (r.type if isinstance(r.type, str) else None), (None if pd.isna(r.play) else int(r.play))
            mask = FT.admissible(candidates[r.index][0], len(steps[0].fix), kind, play)
            skipped += mask is None
            if mask is not None:
                masks[int(r.index)] = mask
                if isinstance(r.before, str):
                    before[int(r.index)] = r.before
        log(f"  {name}: {len(steps)} candidates, {len(masks)} labelled ({skipped} labels no cell of theirs can take)")
        data.append(FT.Clip(name, steps, [cost for _, cost in candidates], masks, c.get("domain", "pub"), 1.0, before))
    n_pub, n_sim = (sum(len(d.masks) for d in data if d.domain == dom) for dom in ("pub", "sim"))
    for d in data:
        d.weight = n_pub / n_sim if d.domain == "sim" else 1.0
    if n_sim:
        log(f"  domain weights: D-PUB 1, simulator {n_pub / n_sim:.4f} ({n_pub} / {n_sim} labelled candidates)")
    start = np.r_[round10(cfg), 0.0, np.log(0.05 / 0.95)]
    log(f"  start (round 10's constants): {np.round(start, 4).tolist()}")
    params, loglik, ended = FT.fit(data, start, log)
    names = (*scorer.TRANSITIONS, "prior")
    pub, sim = FT.DOMAIN["pub"], FT.DOMAIN["sim"]
    eps, eps_sim = (float(1 / (1 + np.exp(-params[k + 1]))) for k in (pub, sim))
    log("  fitted: " + ", ".join(f"{k} {v:.4f}" for k, v in zip(names, params, strict=False))
        + f"; label noise eps {eps:.4f}; simulator prior {params[sim]:.4f} eps {eps_sim:.4f}; log-likelihood {loglik:.3f}")  # fmt: skip
    info = dict(
        log_likelihood=loglik,
        optimiser=ended,
        label_noise=eps,
        labelled=n_pub,
        simulator=dict(
            prior=float(params[sim]), label_noise=eps_sim, labelled=n_sim, weight=n_pub / n_sim if n_sim else None
        ),
    )
    held = dict(enumerate(round10(cfg)[:3])) | {pub: 0.0, sim: 0.0}  # M5 Answer 48: no other constant moves
    log(
        f"  the serve-fault constant alone (held: miss, start, end {np.round(round10(cfg)[:3], 4).tolist()}, priors 0):"
    )
    alone, loglik_alone, ended_alone = FT.fit(data, start, log, held)
    k = scorer.TRANSITIONS.index("serve_fault")
    info["serve_fault"] = dict(
        value=float(alone[k]),
        log_likelihood=loglik_alone,
        optimiser=ended_alone,
        label_noise=float(1 / (1 + np.exp(-alone[pub + 1]))),
        simulator_label_noise=float(1 / (1 + np.exp(-alone[sim + 1]))),
        held=dict(zip(scorer.TRANSITIONS[:3], map(float, round10(cfg)[:3]), strict=True))
        | dict(prior=0.0, simulator_prior=0.0),
    )
    log(f"  serve fault {alone[k]:.4f} (round 10: {round10(cfg)[k]:.4f}); log-likelihood {loglik_alone:.3f}")
    return dict(zip(names, map(float, params), strict=False)), info


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("run_root", type=Path)
    ap.add_argument("--train", nargs="+", required=True)
    ap.add_argument("--eval", nargs="*", default=[])
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--log", type=Path)
    ap.add_argument("--seed", type=int, default=20261121)
    ap.add_argument("--corpus-csv", type=Path)
    ap.add_argument("--kind", choices=("trees", "lr"), default="trees")
    ap.add_argument(
        "--transitions", choices=("fit", "round10", "round10_serve_fault", "none"), default="fit"
    )  # none: no fit
    ap.add_argument("--sim-root", type=Path, help="tools/sim_corpus.py's output: simulator truth as a second domain")
    ap.add_argument(
        "--sim-one-shot-copies",
        type=int,
        default=1,
        help="each simulator candidate of a one-shot rally (a serve fault or an ace) enters this many times",
    )
    args = ap.parse_args()
    if WOMEN in args.train:
        raise SystemExit("women never trains (ACCEPTANCE M3 round 10)")
    lines: list[str] = []

    def log(text: str) -> None:
        print(text, flush=True)
        lines.append(text)

    cfg, items = load_config(), corpus_items()
    log(f"contact scorer: train {args.train}, eval {args.eval}, seed {args.seed}, run root {args.run_root.as_posix()}")
    rows, kept, clips = [], [], {}
    for clip in sorted({*args.train, *args.eval}):
        contacts, x, players = clip_tables(args.run_root / clip, cfg)
        if clip in args.train:
            blocks = [f"{clip}:{int(t // 120)}" for t in contacts.t]
            clips[clip] = dict(contacts=contacts, x=x, players=players, blocks=blocks)
        mine = [i for i in items if i["clip"] == clip]
        pairs, stats = match(mine, contacts)
        log(f"{clip}: {len(contacts)} candidates, {len(mine)} corpus items ({stats['unlabelled']} without a label), "
            f"matched {len(pairs)} candidate labels, unmatched items {stats['unmatched']}, second items on a candidate "
            f"{stats['duplicate']} ({stats['disagree']} disagreeing with the first)")  # fmt: skip
        for i, item in pairs:
            rows.append(dict(clip=clip, index=i, frame=int(contacts.frame[i]), kind=contacts.kind[i],
                             source=item["source"],
                             rule=item["rule"], type=item["type"], play=item["play"],
                             block=f"{clip}:{int(contacts.t[i] // 120)}"))  # fmt: skip
            kept.append(x[i])
    sim_info = {}
    for name in sorted(p.name for p in args.sim_root.iterdir() if (p / "truth.json").exists()) if args.sim_root else []:
        contacts, xs, players = clip_tables(args.sim_root / name, cfg)
        truth = json.loads((args.sim_root / name / "truth.json").read_text(encoding="utf-8"))
        blocks = [f"{name}:{int(t // 120)}" for t in contacts.t]
        clips[name] = dict(contacts=contacts, x=xs, players=players, blocks=blocks, domain="sim")
        labels, short = sim_labels(contacts, truth), one_shot(contacts, truth)
        for lab in labels:
            i = lab["index"]
            for _ in range(args.sim_one_shot_copies if short[i] else 1):  # oversampled: one-shot rallies (M5 a3)
                rows.append(dict(clip=name, index=i, frame=int(contacts.frame[i]), kind=contacts.kind[i], source="sim",
                                 rule="truth", type=lab["type"], play=lab["play"], block=blocks[i], domain="sim",
                                 before=lab["before"]))  # fmt: skip
                kept.append(xs[i])
        generator, seed, noise, *changes = truth["scenario"]
        assert seed >= 1000, f"{name}: simulator seeds below 1000 belong to the gates"
        sim_info[name] = dict(generator=generator, seed=seed, detector=noise, candidates=len(contacts),
                              **(dict(simulator=changes[0]) if changes else {}),
                              rallies=len(truth["rallies"]),
                              **(dict(one_shot_candidates=int(short.sum())) if args.sim_one_shot_copies != 1 else {}),
                              inputs={n: sha(args.sim_root / name / n) for n in
                              ("contacts.parquet", "players.parquet", "ball.parquet", DETECTIONS_FILE)})  # fmt: skip
        log(f"{name} (simulator, {generator} seed {seed}): {len(contacts)} candidates, {len(truth['rallies'])} rallies")
    table, x = pd.DataFrame(rows), np.array(kept)
    table["domain"] = table["domain"].fillna("pub") if "domain" in table else "pub"
    table["before"] = table["before"] if "before" in table else None
    if args.corpus_csv:
        table.to_csv(args.corpus_csv, index=False)
    for clip, part in table.groupby("clip"):
        log(f"  {clip}: type {part.type.value_counts().to_dict()}, play {part.play.value_counts().to_dict()}, "
            f"rules {part.rule.value_counts().to_dict()}")  # fmt: skip
    sim = (table["domain"] == "sim").to_numpy()
    train = table["clip"].isin(args.train).to_numpy() | sim
    pub = train & ~sim  # imputation and scale from D-PUB rows only
    impute = np.nanmedian(x[pub], axis=0)
    impute = np.where(np.isnan(impute), 0.0, impute)
    filled = np.where(np.isnan(x[pub]), impute, x[pub])
    mean, scale = filled.mean(axis=0), filled.std(axis=0)
    scale = np.where(scale > 1e-9, scale, 1.0)
    model = dict(features=list(scorer.FEATURES), caps=scorer.CAPS, impute=impute.tolist(), mean=mean.tolist(),
                 scale=scale.tolist())  # fmt: skip

    def prep(m: np.ndarray) -> np.ndarray:
        return scorer.standardise(model, m)

    ty = table.type.map({t: k for k, t in enumerate(scorer.TYPES)})
    t_rows, p_rows = train & ty.notna().to_numpy(), train & table.play.notna().to_numpy()
    blocks = table.block.to_numpy()
    log("type head (paddle / floor / none):")
    y_type = ty[t_rows].astype(int).to_numpy()
    domains = table["domain"].to_numpy()
    model["type"] = head("type", x[t_rows], y_type, blocks[t_rows], 3, prep, args.seed, log, args.kind,
                         domain_weights(domains[t_rows]), domains[t_rows] == "sim")  # fmt: skip
    model["type"]["classes"] = list(scorer.TYPES)
    log("in-play head:")
    y_play = table.play[p_rows].astype(int).to_numpy()
    model["play"] = head("play", x[p_rows], y_play, blocks[p_rows], 1, prep, args.seed, log, args.kind,
                         domain_weights(domains[p_rows]), domains[p_rows] == "sim")  # fmt: skip
    log("transitions (maximum likelihood on the training clips' corpus, out-of-fold emissions):")
    labelled = dict(x=x[train], blocks=blocks[train], type=ty[train].to_numpy(float),
                    play=table.play[train].to_numpy(float), domain=domains[train])  # fmt: skip
    if args.transitions == "none":
        fitted, info = None, dict(skipped=True)
    else:
        oof = out_of_fold(model, args.kind, labelled, clips, args.seed)
        fitted, info = transitions_fit(cfg, table[train], clips, oof, log)
    keep = dict(zip((*scorer.TRANSITIONS, "prior"), map(float, round10(cfg)), strict=False))
    if args.transitions == "round10_serve_fault":  # round 10's constants, the serve-fault one fitted alone (Answer 48)
        keep["serve_fault"] = info["serve_fault"]["value"]
    model["transitions"] = fitted if args.transitions == "fit" else keep
    model["transitions_fit"] = dict(info, fitted=fitted, used=args.transitions)
    log(f"  in use: {args.transitions} {model['transitions']}")
    model["config"], model["config_exempt"] = scorer.config_values(cfg), list(scorer.MODES)
    inputs = {
        f"{c}/{n}": sha(args.run_root / c / n)
        for c in sorted(args.train)
        for n in ("contacts.parquet", "players.parquet", "ball.parquet", DETECTIONS_FILE)
    }
    corpus = hashlib.sha256(table[train].to_csv(index=False, lineterminator="\n").encode()).hexdigest()[:16]
    model.update(kind=args.kind, trained_on=sorted(args.train), seed=args.seed, corpus_rows=int(train.sum()),
                 corpus_sha=corpus, inputs=inputs, sim_domain=sim_info,
                 **(dict(sim_one_shot_copies=args.sim_one_shot_copies) if args.sim_one_shot_copies != 1 else {}))  # fmt: skip
    p_type, p_play = scorer.probabilities(rounded(model), x)  # the file as written
    for clip in args.eval:  # held out: reported, never used to choose anything
        ev = table["clip"].eq(clip).to_numpy()
        te, pe = ev & ty.notna().to_numpy(), ev & table.play.notna().to_numpy()
        acc = (p_type[te].argmax(axis=1) == ty[te].astype(int).to_numpy()).mean() if te.any() else np.nan
        log(f"held out {clip}: type log-loss {log_loss(p_type[te], ty[te].astype(int).to_numpy(), 3):.4f} "
            f"accuracy {acc:.3f} ({te.sum()}); play log-loss "
            f"{log_loss(p_play[pe], table.play[pe].astype(int).to_numpy(), 1):.4f} ({pe.sum()})")  # fmt: skip
    for name, part in (("type", model["type"]), ("play", model["play"])):
        if args.kind == "lr":
            weight = np.abs(np.atleast_2d(part["coef"])).max(axis=0)
        else:  # splits per feature over the ensemble(s)
            weight = np.zeros(len(scorer.FEATURES))
            for h in part.get("heads", [part]):
                for j, _, *sides in h["trees"]:
                    weight[int(j)] += 1
                    for j2, *_ in sides:
                        weight[int(j2)] += j2 >= 0
        top = np.argsort(-weight)[:12]
        log(f"{name} head, {'largest standardised weights' if args.kind == 'lr' else 'splits per feature'}: "
            + ", ".join(f"{scorer.FEATURES[i]} {weight[i]:.2f}" for i in top))  # fmt: skip
    args.out.write_bytes((json.dumps(rounded(model), separators=(",", ":"), allow_nan=False) + "\n").encode("utf-8"))
    log(f"wrote {args.out.as_posix()} ({args.out.stat().st_size} bytes)")
    if args.log:
        args.log.write_bytes(("\n".join(lines) + "\n").encode("utf-8"))


if __name__ == "__main__":
    main()
