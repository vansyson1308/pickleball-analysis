"""Court keypoint label symmetries (SPEC §3, AC-1.2).

A detector may swap left/right ("lr", reflection X -> W - X) and/or near/far ("tb", reflection Y -> L - Y) labels.
Each permutation is derived from the world table, so it always matches `COURT_KEYPOINTS_WORLD`:
`perm[i]` is the index of the keypoint at the mirrored world position of keypoint i. All are involutions, so
`kps[perm]` both applies and undoes the relabelling.
"""

from __future__ import annotations

import numpy as np

from ..geometry import COURT_KEYPOINTS_WORLD, COURT_LENGTH_M, COURT_WIDTH_M


def _perm_for(mirror_x: bool, mirror_y: bool) -> np.ndarray:
    w = COURT_KEYPOINTS_WORLD[:, :2].copy()
    if mirror_x:
        w[:, 0] = COURT_WIDTH_M - w[:, 0]
    if mirror_y:
        w[:, 1] = COURT_LENGTH_M - w[:, 1]
    d = np.linalg.norm(w[:, None, :] - COURT_KEYPOINTS_WORLD[None, :, :2], axis=2)
    perm = np.argmin(d, axis=1)
    assert np.allclose(d[np.arange(len(perm)), perm], 0.0) and len(set(perm.tolist())) == len(perm)
    return perm


LABEL_PERMS: dict[str, np.ndarray] = {
    "none": np.arange(len(COURT_KEYPOINTS_WORLD)),
    "lr": _perm_for(True, False),
    "tb": _perm_for(False, True),
    "both": _perm_for(True, True),
}


def relabel(kps: np.ndarray, mode: str) -> np.ndarray:
    """Apply (= undo) the label symmetry `mode` to a (14, 3) keypoint array."""
    return np.asarray(kps)[LABEL_PERMS[mode]]
