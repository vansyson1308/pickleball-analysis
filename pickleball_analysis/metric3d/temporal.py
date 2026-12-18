"""WildTrack3D (arXiv:2612.12963) temporal metrics.

* Centre jitter (Tab. 3): RMS of the box-centre acceleration over three consecutive frames, divided by the box
  diagonal; with a reference track, the RMS of the acceleration ERROR. Formula as given in words; the second
  difference c[t+1] − 2 c[t] + c[t−1] is our reading of "acceleration over three consecutive frames" (per frame², not
  per s², so it does not depend on the frame rate).
* Relative-motion error (Eq. 6): (1/N') Σ_{k∈{1,2,4}} Σ_t ‖Δᵏp_t − Δᵏp*_t‖₁, Δᵏp_t = p_{t+k} − p_t.
"""

from __future__ import annotations

import numpy as np


def _acc(c: np.ndarray) -> np.ndarray:
    c = np.asarray(c, float)
    return c[2:] - 2 * c[1:-1] + c[:-2]


def center_jitter(c: np.ndarray, diag, ref: np.ndarray | None = None) -> float:
    """c (n, d) centres; diag scalar or (n,) box diagonal; ref optional reference centres (n, d)."""
    a = _acc(c)
    if ref is not None:
        a = a - _acc(ref)
    dg = np.broadcast_to(np.asarray(diag, float), (len(np.asarray(c)),))[1:-1]
    e = np.linalg.norm(a, axis=-1) / dg
    e = e[np.isfinite(e)]
    return float(np.sqrt(np.mean(e**2))) if len(e) else float("nan")


def relative_motion_error(p: np.ndarray, p_ref: np.ndarray, strides=(1, 2, 4)) -> float:
    """Eq. 6, N' = number of finite difference terms."""
    p, p_ref = np.asarray(p, float), np.asarray(p_ref, float)
    if p.ndim == 1:
        p, p_ref = p[:, None], p_ref[:, None]
    tot, cnt = 0.0, 0
    for k in strides:
        if len(p) <= k:
            continue
        d = np.abs((p[k:] - p[:-k]) - (p_ref[k:] - p_ref[:-k])).sum(axis=1)
        d = d[np.isfinite(d)]
        tot += float(d.sum())
        cnt += len(d)
    return tot / cnt if cnt else float("nan")
