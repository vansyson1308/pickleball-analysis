"""Metric scale and metric 3-D tracking primitives re-implemented from two December-2026 papers whose code is not
released (spec, equation numbers and our own choices: docs/METRIC3D.md):

* MAGE — He et al., "Metric Agentic Geometry Estimation using Accidental Rulers", arXiv:2612.17342
  → ``rulers``: global log-scale posterior from objects of known size (Eqs. 1–5, S1, S2).
* WildTrack3D — "Metric 3D Tracking in the Wild", arXiv:2612.12963
  → ``lift``: depth-anchored 3-D centre (Eq. 4); ``smooth``: constant-velocity Kalman + Rauch–Tung–Striebel smoother
  with Mahalanobis noise inflation (pseudo-label pipeline, §3); ``temporal``: centre jitter and the relative-motion
  error at strides {1, 2, 4} (Eq. 6, Tab. 3).

Pure numpy; no learned weights (the papers' networks are not released).
"""

from .lift import depth_anchor_center, erode_mask, plane_depth, unproject
from .rulers import Ruler, ScaleEstimate, estimate_scale, sample_stats, segment_spans_object
from .smooth import SmoothResult, rts_smooth
from .temporal import center_jitter, relative_motion_error

__all__ = [
    "Ruler",
    "ScaleEstimate",
    "estimate_scale",
    "sample_stats",
    "segment_spans_object",
    "depth_anchor_center",
    "erode_mask",
    "plane_depth",
    "unproject",
    "SmoothResult",
    "rts_smooth",
    "center_jitter",
    "relative_motion_error",
]
