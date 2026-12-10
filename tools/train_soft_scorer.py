"""Train the soft continuous contact scorer (`rally.decoder: soft`, WP1) leave-one-clip-out with detection noise.

Usage:
  python tools/train_soft_scorer.py RUN_ROOT --train CLIP [CLIP ...] --out MODEL.json
         [--aug-root runs/r2_wp1_train_aug] [--sim-root runs/m4r2/simcorpus]
         [--kind lr|trees] [--poly2] [--temperature 1.0] [--eval CLIP ...]
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]

import train_contact_scorer as TCS  # noqa: E402

from pickleball_analysis.config import load_config  # noqa: E402
from pickleball_analysis.events import soft_scorer  # noqa: E402
from pickleball_analysis.io.detections import DETECTIONS_FILE, load_detections  # noqa: E402

LAMBDAS = (0.3, 1.0, 3.0, 10.0, 30.0, 100.0, 300.0)
POSE_WEIGHT = 0.5


def _clip_soft_features(run: Path, cfg) -> tuple[pd.DataFrame, np.ndarray, pd.DataFrame]:
    contacts = pd.read_parquet(run / "contacts.parquet").sort_values(["t", "contact_id"]).reset_index(drop=True)
    players = pd.read_parquet(run / "players.parquet")
    ball = pd.read_parquet(run / "ball.parquet")
    stream = sorted(load_detections(run / DETECTIONS_FILE), key=lambda fd: fd.frame)
    x = soft_scorer.features(contacts, players, cfg, ball, stream)
    return contacts, x, players


def _mask_pose(x: np.ndarray) -> np.ndarray:
    out = x.copy()
    for col in soft_scorer.POSE_COLS:
        out[:, soft_scorer.SOFT_FEATURES.index(col)] = np.nan
    out[:, soft_scorer.SOFT_FEATURES.index("pose_missing")] = 1.0
    return out


def _fit_head(
    name: str,
    x: np.ndarray,
    y: np.ndarray,
    groups: np.ndarray,
    k: int,
    prep,
    seed: int,
    kind: str,
    poly2: bool,
    rw: np.ndarray,
    sim: np.ndarray,
) -> dict:
    rng = np.random.default_rng(seed)
    blocks = np.unique(groups)
    fold_of = dict(zip(blocks, rng.permutation(len(blocks)) % 5, strict=True))
    folds = np.array([fold_of[g] for g in groups])

    params = LAMBDAS if kind == "lr" else (50, 100, 200)
    totals = dict.fromkeys(params, 0.0)
    for f in range(5):
        tr, te = folds != f, folds == f
        if not te.any() or len(np.unique(y[tr])) < max(k, 2):
            continue
        xt_raw = prep(np.vstack([x[tr], _mask_pose(x[tr])]))
        xe_raw = prep(x[te])
        xt = soft_scorer._expand(xt_raw, poly2) if kind == "lr" else xt_raw
        xe = soft_scorer._expand(xe_raw, poly2) if kind == "lr" else xe_raw
        wt = np.r_[rw[tr], POSE_WEIGHT * rw[tr]]
        yt = np.r_[y[tr], y[tr]]
        st = np.r_[sim[tr], sim[tr]]
        parts = TCS.boost_heads(xt, yt, wt, k, max(params), st) if kind == "trees" else None
        for p_val in params:
            if kind == "lr":
                coef, bias = TCS.fit(xt, yt, wt, k, p_val)
                probs = TCS.predict(coef, bias, xe, k)
            else:
                probs = TCS.boost_predict(parts, xe, k, p_val, sim[te])
            totals[p_val] += TCS.log_loss(probs, y[te], k, rw[te]) * rw[te].sum()

    best = min(params, key=lambda q: totals[q])
    cv = round(totals[best] / rw.sum(), 4)
    xa_raw = prep(np.vstack([x, _mask_pose(x)]))
    xa = soft_scorer._expand(xa_raw, poly2) if kind == "lr" else xa_raw
    ya = np.r_[y, y]
    wa = np.r_[rw, POSE_WEIGHT * rw]
    print(f"  {name}: {len(y)} rows, chosen {best} (CV log-loss {cv:.4f})", flush=True)
    if kind == "trees":
        parts = TCS.boost_heads(xa, ya, wa, k, best, np.r_[sim, sim])
        return dict(heads=parts, rounds=best, cv_log_loss=cv) if k > 1 else dict(**parts[0], rounds=best, cv_log_loss=cv)
    coef, bias = TCS.fit(xa, ya, wa, k, best)
    return dict(
        coef=coef.tolist() if k > 1 else coef[0].tolist(),
        intercept=bias.tolist() if k > 1 else float(bias[0]),
        l2=best,
        cv_log_loss=cv,
    )


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("run_root", type=Path)
    ap.add_argument("--train", nargs="+", required=True)
    ap.add_argument("--eval", nargs="*", default=[])
    ap.add_argument("--aug-root", type=Path, default=None, help="dir of seed_*/CLIP noise-augmented training tables")
    ap.add_argument("--sim-root", type=Path, default=None)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--kind", choices=("lr", "trees"), default="lr")
    ap.add_argument("--poly2", action="store_true")
    ap.add_argument("--temperature", type=float, default=1.0)
    ap.add_argument("--seed", type=int, default=20261211)
    args = ap.parse_args()

    if TCS.WOMEN in args.train:
        raise SystemExit("women never trains")

    cfg = load_config()
    items = TCS.corpus_items()
    rows, kept = [], []

    for clip in sorted({*args.train, *args.eval}):
        mine = [it for it in items if it["clip"] == clip]
        # Clean copy
        contacts, x, _players = _clip_soft_features(args.run_root / clip, cfg)
        pairs, _stats = TCS.match(mine, contacts)
        for i, item in pairs:
            rows.append(
                dict(
                    clip=clip,
                    domain="pub",
                    aug=0,
                    block=f"{clip}:{int(contacts.t[i] // 120)}",
                    type=item["type"],
                    play=item["play"],
                )
            )
            kept.append(x[i])

        # Detection-noise augmented copies (training clips only, seeds disjoint from 1-3!)
        if clip in args.train and args.aug_root and args.aug_root.is_dir():
            for sdir in sorted(args.aug_root.glob("seed_*")):
                cdir = sdir / clip
                if not (cdir / "contacts.parquet").is_file():
                    continue
                acontacts, ax, _aplayers = _clip_soft_features(cdir, cfg)
                apairs, _ = TCS.match(mine, acontacts)
                for i, item in apairs:
                    rows.append(
                        dict(
                            clip=clip,
                            domain="pub",
                            aug=1,
                            block=f"{clip}:{int(acontacts.t[i] // 120)}",
                            type=item["type"],
                            play=item["play"],
                        )
                    )
                    kept.append(ax[i])

    if args.sim_root and args.sim_root.is_dir():
        for name in sorted(p.name for p in args.sim_root.iterdir() if (p / "truth.json").exists()):
            scontacts, xs, _ = _clip_soft_features(args.sim_root / name, cfg)
            truth = json.loads((args.sim_root / name / "truth.json").read_text(encoding="utf-8"))
            for lab in TCS.sim_labels(scontacts, truth):
                i = lab["index"]
                rows.append(
                    dict(
                        clip=name,
                        domain="sim",
                        aug=0,
                        block=f"{name}:{int(scontacts.t[i] // 120)}",
                        type=lab["type"],
                        play=lab["play"],
                    )
                )
                kept.append(xs[i])

    table = pd.DataFrame(rows)
    x_all = np.asarray(kept, dtype=float)
    sim_mask = (table["domain"] == "sim").to_numpy()
    train_mask = table["clip"].isin(args.train).to_numpy() | sim_mask
    pub_mask = train_mask & ~sim_mask

    impute = np.nanmedian(x_all[pub_mask], axis=0)
    impute = np.where(np.isnan(impute), 0.0, impute)
    filled = np.where(np.isnan(x_all[pub_mask]), impute, x_all[pub_mask])
    mean = filled.mean(axis=0)
    scale = filled.std(axis=0)
    scale = np.where(scale > 1e-9, scale, 1.0)

    model: dict = dict(
        version=1,
        kind=args.kind,
        poly2=bool(args.poly2),
        temperature=float(args.temperature),
        features=list(soft_scorer.SOFT_FEATURES),
        caps=soft_scorer.CAPS,
        impute=impute.tolist(),
        mean=mean.tolist(),
        scale=scale.tolist(),
        trained_on=sorted(args.train),
        seed=int(args.seed),
    )

    def prep(m: np.ndarray) -> np.ndarray:
        return soft_scorer.standardise(model, m)

    ty = table["type"].map({t: k for k, t in enumerate(soft_scorer.TYPES)})
    t_rows = train_mask & ty.notna().to_numpy()
    p_rows = train_mask & table["play"].notna().to_numpy()
    blocks = table["block"].to_numpy()
    domains = table["domain"].to_numpy()

    def weights_for(mask: np.ndarray) -> np.ndarray:
        dom = domains[mask]
        aug = table["aug"].to_numpy()[mask]
        base_w = np.where(aug == 1, 0.7, 1.0)
        sim_b = dom == "sim"
        pub_sum = base_w[~sim_b].sum()
        sim_sum = max(base_w[sim_b].sum(), 1e-9)
        return np.where(sim_b, base_w * (pub_sum / sim_sum), base_w)

    print(f"Training soft scorer ({args.kind}, poly2={args.poly2}) on {args.train}...", flush=True)
    model["type"] = _fit_head(
        "type",
        x_all[t_rows],
        ty[t_rows].astype(int).to_numpy(),
        blocks[t_rows],
        3,
        prep,
        args.seed,
        args.kind,
        args.poly2,
        weights_for(t_rows),
        domains[t_rows] == "sim",
    )
    model["type"]["classes"] = list(soft_scorer.TYPES)
    model["play"] = _fit_head(
        "play",
        x_all[p_rows],
        table["play"][p_rows].astype(int).to_numpy(),
        blocks[p_rows],
        1,
        prep,
        args.seed,
        args.kind,
        args.poly2,
        weights_for(p_rows),
        domains[p_rows] == "sim",
    )

    g = float(np.log(cfg.hits.min_contact_conf / (1.0 - cfg.hits.min_contact_conf)))
    model["transitions"] = dict(miss=g / 2.0, start=g, end=g / 2.0, serve_fault=g, prior=0.0)
    model["corpus_rows"] = int(train_mask.sum())
    model["corpus_sha"] = hashlib.sha256(
        table[train_mask].to_csv(index=False, lineterminator="\n").encode("utf-8")
    ).hexdigest()[:16]

    p_type, p_play = soft_scorer.probabilities(TCS.rounded(model), x_all)
    for clip in args.eval:
        ev = table["clip"].eq(clip).to_numpy() & (table["aug"].to_numpy() == 0)
        te, pe = ev & ty.notna().to_numpy(), ev & table["play"].notna().to_numpy()
        if te.any():
            acc = float((p_type[te].argmax(axis=1) == ty[te].astype(int).to_numpy()).mean())
            tll = TCS.log_loss(p_type[te], ty[te].astype(int).to_numpy(), 3)
            pll = TCS.log_loss(p_play[pe], table["play"][pe].astype(int).to_numpy(), 1) if pe.any() else np.nan
            print(f"  held-out {clip}: type_acc={acc:.3f} type_ll={tll:.4f} play_ll={pll:.4f}", flush=True)

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_bytes(
        (json.dumps(TCS.rounded(model), separators=(",", ":"), allow_nan=False) + "\n").encode("utf-8")
    )
    print(f"wrote {args.out} ({args.out.stat().st_size} bytes)", flush=True)


if __name__ == "__main__":
    main()
