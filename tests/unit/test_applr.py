"""S3 (F-M2-54): the empirical appearance LR is monotone, capped by the sample, and calibrated on held-out samples."""

import numpy as np

from pickleball_analysis.track.applr import EmpiricalLR, pairwise_calibration


def _samples(rng, n_s, n_d):
    return rng.normal(0.28, 0.08, n_s).clip(0, 1), rng.normal(0.62, 0.15, n_d).clip(0, 1)


def test_llr_is_non_increasing_and_capped_by_the_scarce_side() -> None:
    rng = np.random.default_rng(1)
    s, d = _samples(rng, 400, 30)
    lr = EmpiricalLR.fit(s, d)
    h = np.linspace(0, 1, 201)
    v = lr(h)
    assert np.all(np.diff(v) <= 1e-12)
    assert lr.cap == np.log(30)
    assert v.max() <= lr.cap + 1e-12 and v.min() >= -lr.cap - 1e-12
    assert lr(0.1) > 2.0 and lr(0.9) < -2.0


def test_held_out_pairwise_calibration_is_within_0_1() -> None:
    rng = np.random.default_rng(2)
    s, d = _samples(rng, 600, 200)
    lr = EmpiricalLR.fit(s, d)
    ts, td = _samples(rng, 600, 200)
    res = pairwise_calibration(lr(ts), lr(td))
    assert res["bins"] and res["max_err"] <= 0.1


def test_matches_the_true_log_lr_where_samples_are_dense() -> None:
    rng = np.random.default_rng(3)
    s, d = _samples(rng, 4000, 4000)
    lr = EmpiricalLR.fit(s, d)

    def true(h):
        ls = -0.5 * ((h - 0.28) / 0.08) ** 2 - np.log(0.08)
        ld = -0.5 * ((h - 0.62) / 0.15) ** 2 - np.log(0.15)
        return ls - ld

    for h in (0.35, 0.42, 0.48):
        assert abs(lr(h) - true(h)) < 0.6


def test_a_miscalibrated_llr_fails_the_measure() -> None:
    rng = np.random.default_rng(4)
    s, d = _samples(rng, 600, 200)
    lr = EmpiricalLR.fit(s, d)
    res = pairwise_calibration(3.0 * lr(s), 3.0 * lr(d))  # over-confident by a factor 3
    assert res["max_err"] > 0.1


def _tracklet(tid, t0, t1, x, desc):
    from pickleball_analysis.track.tracklets import Tracklet

    t = np.arange(t0, t1, 1 / 30)
    tr = Tracklet(tid, np.zeros(4), np.eye(4), t[-1])
    for tk in t:
        tr.frames.append(int(round(tk * 30)))
        tr.times.append(float(tk))
        tr.xy.append((x, 3.0))
        tr.uv.append((0.0, 0.0))
        tr.conf.append(1.0)
        tr.cov.append(np.eye(2) * 0.01)
        tr.apps.append(desc)
        tr.cuts.append(False)
        tr.widths.append(50.0)
        tr.depths.append(np.nan)
        tr.rays.append(None)
        tr.covpx.append(None)
    return tr


def test_samples_use_short_unambiguous_links_and_every_concurrent_block() -> None:
    from pickleball_analysis.config import load_config
    from pickleball_analysis.track.persons import L2Params, appearance_samples

    prm = L2Params.from_config(load_config(None))
    red, blue = np.r_[np.ones(8), np.zeros(8)] / 8, np.r_[np.zeros(8), np.ones(8)] / 8
    a = _tracklet(1, 0.0, 10.0, 1.0, red)
    b = _tracklet(2, 10.3, 20.0, 1.05, red)  # continues a 0.3 s later, only candidate
    c = _tracklet(3, 0.0, 20.0, 4.0, blue)  # someone else, seen together with a and b
    same, diff = appearance_samples([a, b, c], prm)
    n_blocks = int(10.0 * 30) // prm.head_n
    assert min(diff) > 0.9 and len(diff) >= 2 * n_blocks - 2  # one sample per concurrent block, not one per pair
    assert len(same) > 0 and max(same) < 1e-9
