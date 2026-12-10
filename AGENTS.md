# AGENTS.md — instructions for the builder agent (Antigravity from S0-1, DECISIONS D49; Claude Code from M3 round 5, D19; Codex before)

Internal pickleball video-analytics tool for a club's high-performance **doubles** players: one fixed camera ~4 m high behind a
baseline → players, ball, rallies, shots, rules, score, KPIs, technique keyframes, clips, Vietnamese report. Owner: Anh Sơn.
QC: Claude. You build on branch **`v2`** (sub-branches `v2-m<N>` are fine; merge into `v2` at every hand-back).
Forked from sumanblack666/pickleball-analysis (MIT code; shipped Ultralytics models are AGPL — fine, internal use only).

## Read first, every session (in this order, nothing else is required)
1. `docs/CURRENT.md` — state, the current milestone, open QC findings (fix those first), backlog, questions. ≤ 2 pages.
2. `docs/DECISIONS.md` — the owner's decisions. They override every other document.
3. `docs/prompts/BUILD_BRIEF.md` — the build plan A→Z: order of milestones, deliverables, hand-back protocol.
4. `docs/SPEC.md` — architecture, data contracts, thresholds. The spec wins over your own ideas; propose changes in CURRENT › Questions.
5. `docs/ACCEPTANCE.md` — how your work is judged (v2, frozen per milestone). `docs/API_CONTRACT.md` — public names the acceptance tests import.
6. Domain when you touch shots/rules/KPIs: `docs/domain/RULES_DIGEST.md`, `docs/domain/COACHING_DIGEST.md`.
Do **not** read `docs/archive/` unless CURRENT points you to a specific section; it is history (the 17-round M2 story), not instructions.

## Hard rules
- **Do not edit** `docs/ACCEPTANCE.md`, `docs/API_CONTRACT.md`, `docs/DECISIONS.md`, `tests/acceptance/**`, `qc/**`. They belong to QC/owner.
  If a test seems wrong, write it up in `docs/CURRENT.md › Questions` with the evidence and continue with something else.
- Never weaken a check to make a test pass (no skipping, no loosening tolerances, no special-casing simulator seeds or scenario names).
- **One hypothesis per hand-back.** Each hand-back changes one thing you can name and measures it before/after (ACCEPTANCE P3).
- **Real footage first.** Whenever a number can be measured on club footage (`PBA_OWN_DIR`), measure it there; simulation numbers alone
  never justify a parameter. Report both.
- **Complexity budget** (SPEC §5.4 v2): `players:` ≤ 25 keys, identity code ≤ ~900 lines; to add a key, delete one; every threshold in
  metres / seconds / sigmas, in `config/default.yaml`, read through `pickleball_analysis.config`. Delete code and keys that no longer apply.
- **Determinism.** Same inputs → byte-identical tables (seeded randomness only; no dict-order dependence; no wall-clock).
- Core package `pickleball_analysis/` must not import tkinter/customtkinter; GUI lives in `pickleball_analysis/gui/` and is optional.
  The review page (`pba review`) is static HTML + JS served from local files — no server framework, no network.
- SI units internally. World frame and keypoint table: SPEC §3. Do not invent another frame.
- Every model load goes through `pickleball_analysis.safety.verify_checkpoint` first. TensorRT engines (SPEC v2.29) are
  built on the machine from checkpoints that passed it, kept with their record (weights SHA-256, TensorRT, Ultralytics,
  GPU and its UUID, shape, precision, engine SHA-256) in the per-user cache outside the repository and `models/`
  (`%LOCALAPPDATA%\pba\engines`, `~/.cache/pba/engines`), never shipped, copied or downloaded; any mismatch rebuilds.
- Ball 3-D/speed only from the physics fit (SPEC §5.5). Never project an airborne ball through the ground homography.
- Don't commit videos, run outputs (`runs/`), labels of club footage, or weights other than the two upstream models.
- Keep functions small and typed; unit tests in `tests/unit/` for everything you build; delete tests of removed mechanisms and say so.
- Commit in small steps with clear messages. Put the measured numbers in the commit body when a commit changes a number.
- GPU runs happen on the owner's Windows laptop (GTX 1650, 4 GB): keep imgsz/batch modest; FP16 only where the GTX-16 blocklist allows.
- When you are blocked by a decision that is the owner's (ACCEPTANCE P7), write the options in CURRENT › Questions and continue on
  something independent. Do not decide product trade-offs yourself.

## Hand-back protocol (every milestone, and at most every ~2 working days)
1. `ruff check . && ruff format --check .`; `pytest -q` (unit + acceptance; ~15 min on 2 CPUs); the smoke set `pytest -q -m "not slow"
   tests/acceptance/test_m2.py tests/acceptance/test_m2_regression.py` after every identity change; after every ball change
   `pytest -q tests/acceptance/test_m3_ball.py` and `python qc/probes/m3/pub_ball.py <run> qc/fixtures/pub/<id>_ball_gt.json
   qc/fixtures/pub/<id>_timeline.json --windows` on `pirates-orlando-men` and `pirates-daytona`, `python qc/probes/m3/keys.py`.
2. Real footage: `pba analyze` (or `pba reanalyze` from saved detections) on the real-footage sets in `PBA_OWN_DIR` (v1: the D-PUB clips under `pub/`, DECISIONS D16; own1; later D-OWN), `pba qc`, and the
   milestone's [OWN] numbers.
3. Update `docs/CURRENT.md › Builder log`: the hypothesis of the round, what changed, the before/after numbers (sim and real), the
   acceptance list with your PASS/FAIL per AC, known gaps, questions. Keep the whole file ≤ 2 pages; move older entries to `docs/archive/`.
4. Merge into `v2`, push, stop. QC takes over.

## Commands
```bash
pip install -e .[dev]           # Linux/macOS;  Windows: .venv\Scripts\python -m pip install -e .[dev]
pytest -q                       # all tests (unit + acceptance); milestones later than qc/CURRENT_MILESTONE are skipped
PBA_ALL_MILESTONES=1 pytest -q tests/acceptance   # preview later milestones
ruff check . && ruff format --check .
pba analyze VIDEO --out runs/x --roster roster.json --device auto
pba review runs/x               # offline review page → roster.json / corrections.json
pba reanalyze runs/x --roster roster.json --corrections corrections.json
pba report runs/x ; pba clips runs/x ; pba qc runs/x
python qc/probes/m2/probe_scaling.py   # identity stage ≤ 60 s at 108k frames
python qc/probes/m3/pub_ball.py RUN GT.json TIMELINE.json --windows   # is the ball table the match ball (AC-3.0, D-PUB)
```
CPU is fine for tests (they use the synthetic `FrameDetections` seam, not video).

## Layout
```
pickleball_analysis/
  config.py safety.py geometry.py types.py
  io/ (reader, writers, detections.jsonl.gz)   detect/ (court, persons, objects, pose)   calib/
  track/ (tracklets, identity, ball)   physics/ (ball3d)   events/ (hits, bounces, rally, shots, rules, score)
  technique/   metrics/   report/ (html, clips, review, video, trends)   label/ (pba label)   cli.py   pipeline.py   gui/ (optional)
config/default.yaml   schemas/metrics.schema.json   qc/ (QC-owned sim, probes, archive)   tests/{unit,acceptance}
```
