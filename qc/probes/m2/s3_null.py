# ruff: noqa -- QC probe (QC-owned): S3 gate null reference (round 15). Usage, from the checkout under test:
#   python qc/probes/m2/s3_null.py own1a.pkl own1b.pkl   (pickles: (tracklets, ...) as the builder's owncap.py writes them)
# QC: sampling noise of the S3 gate measure. (1) bootstrap the test samples; (2) null: a perfectly calibrated LR
# (synthetic labels drawn from the fitted LR itself on the test distances) measured the same way.
import pickle, sys, os

sys.path[:0] = [os.getcwd()]
import numpy as np
from pickleball_analysis.config import load_config
from pickleball_analysis.track.applr import EmpiricalLR, pairwise_calibration
from pickleball_analysis.track.persons import L2Params, appearance_samples

prm = L2Params.from_config(load_config(None))
rng = np.random.default_rng(1)
for path in sys.argv[1:]:
    a, k = pickle.load(open(path, "rb"))
    trs = sorted(a[0], key=lambda t: (t.start_t, t.tid))
    mid = np.median([t.start_t for t in trs])
    splits = [
        ("parity 0", [t for i, t in enumerate(trs) if i % 2 == 0], [t for i, t in enumerate(trs) if i % 2 != 0]),
        ("parity 1", [t for i, t in enumerate(trs) if i % 2 == 1], [t for i, t in enumerate(trs) if i % 2 != 1]),
        ("time first", [t for t in trs if t.start_t < mid], [t for t in trs if t.start_t >= mid]),
        ("time second", [t for t in trs if t.start_t >= mid], [t for t in trs if t.start_t < mid]),
    ]
    for fold, cal, test in splits:
        s, d = appearance_samples(cal, prm)
        ts, td = map(np.asarray, appearance_samples(test, prm))
        lr = EmpiricalLR.fit(s, d)
        obs = pairwise_calibration(lr(ts), lr(td))["max_err"]
        boot = [
            pairwise_calibration(lr(ts[rng.integers(0, len(ts), len(ts))]), lr(td[rng.integers(0, len(td), len(td))]))[
                "max_err"
            ]
            for _ in range(200)
        ]
        # null: same sizes, distances resampled from the pooled test distances, class drawn so that the LR is exact
        allh = np.r_[ts, td]
        nulls = []
        for _ in range(200):
            # sample h from the mixture, label same with prob sigmoid(llr) (equal priors) until both quotas filled
            hs, hd = [], []
            while len(hs) < len(ts) or len(hd) < len(td):
                h = allh[rng.integers(0, len(allh), 4000)]
                p = 1 / (1 + np.exp(-lr(h)))
                u = rng.random(len(h)) < p
                hs += list(h[u])
                hd += list(h[~u])
            nulls.append(pairwise_calibration(lr(np.array(hs[: len(ts)])), lr(np.array(hd[: len(td)])))["max_err"])
        print(
            os.path.basename(path),
            "fold",
            fold,
            "n test same/diff",
            len(ts),
            len(td),
            "obs",
            obs,
            "boot p5/50/95",
            np.round(np.percentile(boot, [5, 50, 95]), 3),
            "NULL(calibrated) p50/95 and P(>0.1)",
            np.round(np.percentile(nulls, [50, 95]), 3),
            round(float(np.mean(np.array(nulls) > 0.1)), 2),
            flush=True,
        )
