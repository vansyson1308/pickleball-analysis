# ruff: noqa  -- QC probe (QC-owned; ACCEPTANCE v2 "Timing on L"): normalise L timings to the reference machine.
"""Usage (repo root): python qc/probes/m2/speed_factor.py [--runs 2]

The QC container ("L") is not the same hardware every session: on 2026-11-10 the unchanged commit 353da93 took
76.8-82.5 s for `probe_scaling.py 108000` where it took 58.5 / 56.3 s on 2026-11-09. Absolute seconds on L are
therefore not a gate. This probe checks out the reference commit 353da93 into a temporary worktree,
runs the 108 000-frame probe alternately on the reference and on HEAD, and prints

    factor = median(reference today) / 57.4 s        (57.4 s = mean of the two reference-day runs)
    normalised(HEAD) = median(HEAD today) / factor    -> compare with the limits in ACCEPTANCE (60 s)

Every other L timing of the same session (e.g. `probe_scaling.py 36000 --corrections 3`) is divided by the same factor."""

import re, statistics, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
REF_TAG, REF_SECONDS = "353da93299ae53e8de530102a7f1cab682a3b7bf", 57.4  # reference commit (353da93)
runs = int(sys.argv[sys.argv.index("--runs") + 1]) if "--runs" in sys.argv else 2


def probe(root: Path) -> float:
    out = subprocess.run(
        [sys.executable, "qc/probes/m2/probe_scaling.py", "108000"],
        cwd=root,
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    return float(re.search(r"analyze ([\d.]+) s", out).group(1))


with tempfile.TemporaryDirectory() as tmp:
    ref_root = Path(tmp) / "ref"
    subprocess.run(["git", "worktree", "add", "-q", "--detach", str(ref_root), REF_TAG], cwd=ROOT, check=True)
    try:
        probe(ref_root)  # warm-up (numba cache, page cache); not counted
        ref, head = [], []
        for _ in range(runs):
            ref.append(probe(ref_root))
            head.append(probe(ROOT))
    finally:
        subprocess.run(["git", "worktree", "remove", "--force", str(ref_root)], cwd=ROOT, check=False)
factor = statistics.median(ref) / REF_SECONDS
print(f"reference {REF_TAG}: {ref} s -> factor {factor:.3f} (1.0 = the 2026-11-09 container)")
print(f"HEAD: {head} s -> normalised {statistics.median(head) / factor:.1f} s (AC-2.6 limit 60 s)")
