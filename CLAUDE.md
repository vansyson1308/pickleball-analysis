# CLAUDE.md — instructions for Claude Code (builder)

Internal pickleball video-analytics tool for a club's high-performance **doubles** players, fixed court camera first.
Forked from sumanblack666/pickleball-analysis (MIT code; shipped Ultralytics models are AGPL — fine, internal use only).

## Read first, every session
1. `docs/STATUS.md` — current milestone, open QC findings (fix those first).
2. `docs/SPEC.md` — architecture, data contracts, thresholds. The spec wins over your own ideas; propose changes in STATUS › Questions.
3. `docs/ACCEPTANCE.md` — how your work will be judged.
4. `docs/prompts/M<N>.md` — the task brief for the milestone you are on.
5. `docs/API_CONTRACT.md` — public names the acceptance tests import (QC-owned, do not edit).
6. Domain: `docs/domain/RULES_DIGEST.md`, `docs/domain/COACHING_DIGEST.md`.

## Hard rules
- **Do not edit** `docs/ACCEPTANCE.md`, `docs/API_CONTRACT.md`, `tests/acceptance/**`, `qc/sim/**`, `qc/fixtures/**`. They belong to QC. If a test seems wrong, write it up in STATUS › Questions and continue with something else.
- Never weaken a check to make a test pass (no skipping, no loosening tolerances, no special-casing simulator seeds).
- Core package `pickleball_analysis/` must not import tkinter/customtkinter; GUI lives in `pickleball_analysis/gui/` and is optional.
- SI units internally. World frame and keypoint table: SPEC §3. Do not invent another frame.
- All thresholds in `config/default.yaml`, read through `pickleball_analysis.config`.
- Every model load goes through `pickleball_analysis.safety.verify_checkpoint` first.
- Ball 3-D/speed only from the physics fit (SPEC §5.5). Never project an airborne ball through the ground homography.
- Don't commit videos, run outputs (`runs/`), or weights other than the two upstream models. `runs/`, `.venv/`, `*.mp4` outside `data/` are git-ignored.
- Keep functions small and typed; add/extend unit tests in `tests/unit/` for everything you build.
- Commit in small steps with clear messages on the milestone branch. Update `docs/STATUS.md › Builder log` at the end of each session: what changed, what you believe passes, measured numbers, known gaps.

## Commands
```bash
pip install -e .[dev]           # Linux/macOS;  Windows: .venv\Scripts\python -m pip install -e .[dev]
pytest -q                       # all tests (unit + acceptance)
pytest -q tests/acceptance -k m0
ruff check . && ruff format --check .
pba analyze data/test.mp4 --out runs/bcast --start 0 --end 60 --device auto
pba qc runs/bcast
```
CPU is fine for tests (they use the synthetic `FrameDetections` seam, not video). GPU runs happen on the owner's Windows laptop (GTX 1650, 4 GB): keep imgsz/batch modest and do not assume > 4 GB VRAM.

## Layout (target)
```
pickleball_analysis/
  config.py safety.py geometry.py types.py
  io/ (reader, writers)   detect/ (court, persons, objects, pose)   calib/
  track/ (players, ball)  physics/ (ball3d)   events/ (hits, bounces, rally, shots, rules, score)
  technique/   metrics/   report/ (html, video, trends)   cli.py   pipeline.py   gui/ (optional)
config/default.yaml   schemas/metrics.schema.json   qc/ (QC-owned sim + checks)   tests/{unit,acceptance}
```
