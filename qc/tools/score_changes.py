# ruff: noqa: E501  -- QC tool (QC-owned): times at which the video's score display changes, for qc/probes/m3/pub_score.py.
"""Usage (repo root): python qc/tools/score_changes.py VIDEO CLIP_ID X Y W H > qc/fixtures/pub/<clip>_score.json

The edited D-PUB videos show the score (and, side-out scoring, the server's dot) in an overlay that the editor updates when
a rally ends: one change per rally (2026-11-20, QC: the change sits within ~2 s of the decoded rally end in 31/40 Daytona and
25/37 women changes; the next decoded start follows ~10 s later). This tool samples the overlay crop (X Y W H, pixels of the
1080p frame) at 2 fps, compares frames 2 s apart on the white text pixels only (> 200 grey), keeps peaks >= 30 changed
pixels, >= 3 s apart, and times each change to 0.1 s on 10-fps frames around it. Changes inside the timeline's inserts / overlays / outro are dropped by the probe, not here.
The product must never read this overlay (club footage has none): it is a referee for QC, like the timeline fixtures."""

import json
import subprocess
import sys

import numpy as np

video, clip = sys.argv[1], sys.argv[2]
x, y, w, h = (int(v) for v in sys.argv[3:7])
raw = subprocess.run(
    [
        "ffmpeg",
        "-loglevel",
        "error",
        "-i",
        video,
        "-vf",
        f"fps=2,crop={w}:{h}:{x}:{y},format=gray",
        "-f",
        "rawvideo",
        "-",
    ],
    capture_output=True,
    check=True,
).stdout
a = np.frombuffer(raw, np.uint8).reshape(-1, h, w).astype(np.int16)
n = len(a)
score = np.zeros(n)
for t in range(2, n - 2):
    b, c = a[t - 2], a[t + 2]
    m = (b > 200) | (c > 200)
    score[t] = int((np.abs(c - b)[m] > 80).sum())
peaks = []
for t in np.argsort(-score):
    if score[t] < 30:
        break
    if all(abs(t - p) > 6 for p in peaks):
        peaks.append(int(t))


def refine(
    t,
):  # the change to 0.1 s: first frame (10 fps, +-2.5 s) whose text differs from the state before by half the change
    raw = subprocess.run(
        [
            "ffmpeg",
            "-loglevel",
            "error",
            "-ss",
            f"{max(t / 2 - 2.5, 0):.2f}",
            "-t",
            "5",
            "-i",
            video,
            "-vf",
            f"fps=10,crop={w}:{h}:{x}:{y},format=gray",
            "-f",
            "rawvideo",
            "-",
        ],
        capture_output=True,
        check=True,
    ).stdout
    f = np.frombuffer(raw, np.uint8).reshape(-1, h, w).astype(np.int16)
    m = (f[0] > 200) | (f[-1] > 200)
    d = np.array([int((np.abs(g - f[0])[m] > 80).sum()) for g in f])
    k = int(np.argmax(d >= 0.5 * d[-1])) if d[-1] > 0 else len(f) // 2
    return round(max(t / 2 - 2.5, 0) + k / 10, 1)


out = {
    "video_id": clip,
    "source": "qc/tools/score_changes.py on the score overlay crop "
    + f"{x},{y},{w},{h} (2 fps, text pixels, timed at 10 fps); QC checked the before/after crops, 2026-11-20",
    "changes_s": [refine(p) for p in sorted(peaks)],
}
print(json.dumps(out, indent=1))
