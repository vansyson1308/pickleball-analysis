# Acceptance criteria v2 (QC-owned, 2026-11-08)

A milestone is DONE only when every criterion below for it is marked PASS by QC in `docs/CURRENT.md`.
The builder may not edit this file, `tests/acceptance/`, `qc/sim/`, `qc/fixtures/`, `docs/API_CONTRACT.md`.
Disagreements go to `docs/CURRENT.md › Questions`. Owner decisions in `docs/DECISIONS.md` override this file.

## Process rules (new in v2 — they bind QC as much as the builder)
- **P1 Frozen per milestone.** The criteria and the acceptance tests of the *current* milestone do not change while it is open.
  New situations go to `CURRENT.md › Backlog`; QC may add them only when the milestone closes, with the owner's OK.
- **P2 Real footage is the referee.** Every gate that can be measured on club footage is; simulation is a regression guard and a
  unit-level check of physics/geometry, never the only evidence for a parameter or a verdict.
- **P3 One change per round.** A hand-back contains one hypothesis and its measurement (before/after, by layer where applicable).
- **P4 QC reproduces, does not design.** QC re-runs the builder's numbers, decomposes a failure to the layer where it happens and
  states the evidence. QC does not prescribe formulas or algorithms; design proposals go to the owner as options.
- **P5 Stop rule.** Three consecutive rounds without improvement of the milestone's primary real-footage metric → stop, report to
  the owner, and change approach or scope. No fourth round of the same kind.
- **P6 Complexity budget** (SPEC §5.4 v2): identity keys ≤ 25, identity code ≤ ~900 lines; adding a key means deleting one.
  2026-11-09: the written rationale `docs/IDENTITY_SOLVER.md` is accepted for 1,011 lines; **hard cap 1,050 until M2 closes**, then the
  budget is re-set with M3.
- **P7 Human decisions**: scope of gates, product trade-offs (what stays manual), data collection, stopping a direction,
  KPI definitions. QC and builder propose; the owner decides.

## Datasets
| ID | What | Source | Used for |
|---|---|---|---|
| D-SYN | Synthetic doubles rallies → `FrameDetections` stream + ground truth (players, ball 3-D, hits, bounces, shot types, rally outcomes, camera). Noise, dropouts, false positives, spectators, ID crossings, side switches, end change. Deterministic seeds. | `qc/sim/` (QC-owned) | algorithm regression, physics/geometry accuracy |
| D-REG | 14 frozen club situations as hand-built detection streams (`tests/acceptance/test_m2_regression.py`) | QC-owned | M2 regression (roster mode) |
| D-BCAST | `data/test.mp4` — 640×360 PPA broadcast highlights (cuts, moving camera) | upstream repo | smoke + "must not crash / no absurd values" |
| D-OWN | Club fixed-camera footage **at spec** (camera ~4 m, 1080p, one court in frame, CAMERA_SETUP v2): ≥ 3 sessions × ≥ 20 min, ≥ 1 with a substitution or end change. Interim: `own1` (6 m 20 s, 1276×718, camera 1.48 m — below spec) is a smoke clip only. | owner | real-world accuracy (all [OWN] gates) |
| D-PUB | Public fixed-camera pickleball videos stored under `PBA_OWN_DIR/pub/`; development aid only, never a gate; licence recorded per file; fetched at exactly 1080p; never commit a frame or clip. **State 2026-11-10:** `pirates-orlando-men` (4 people, indoor) and `pirates-daytona` (outdoor, adjacent courts) are kept — both are **corner views from 1.7–2.0 m**, not behind-baseline views, and edited (cuts, captions, cropped frame: principal point off-centre); the automatic court model fails on them, manual calibration works (`qc/fixtures/pub/*_points.json`, approximate). `pirates-women` is **excluded** (far-left corner outside the frame; delete it). The other three candidates are **not approved** (same channel, same view). Rule for any new candidate: the builder shows real frames at 10 % / 50 % / 90 % of the video before approval — a thumbnail is not evidence (QC approved these three from thumbnails; that was QC's mistake). | YouTube (Pickleball Pirates), standard licence — internal R&D only, delete when D-OWN exists | development of M3 ball / M4 rally+shot logic and review-tool trials on real pixels; **not** a substitute for D-OWN |
| D-OWN-GT | Human labels on D-OWN with `pba label`: (a) sparse identity — all visible players every 5 s in rallies (≥ 200 player-frames per session); (b) rally boundaries + winner + server for all rallies; (c) hits (frame, player) and bounces (frame) for ≥ 30 rallies per session; (d) ball centres ≥ 2 000 frames in one session. Labels are made by a person; agents may pre-label, never sign off. | owner + QC | real-world accuracy |

Real-footage criteria are marked **[OWN]** and stay PENDING until D-OWN exists; they do not block starting later milestones,
but no milestone is complete without them. Interim results on own1 are reported as INTERIM, never PASS.

Machines: L = Linux CPU (QC container). W = owner's Windows laptop (i5-11400H, GTX 1650 Max-Q 4 GB, Python 3.10).
**Timing on L is normalised (2026-11-10).** The QC container is not the same hardware every session (the unchanged reference commit
took 57.4 s on 2026-11-09 and 79 s on 2026-11-10). Every L time limit is therefore checked on *normalised* seconds:
`qc/probes/m2/speed_factor.py` runs the 108 000-frame probe on the tag `qc-timing-ref` (353da93) and on HEAD in the same session;
factor = reference today / 57.4 s; normalised = measured / factor. The builder reports W numbers before/after; QC measures L.

## M0 — Foundation & upstream bug fixes (PASS 2026-11-07, unchanged)
- AC-0.1 `pip install -e .[dev]` then `pytest -q` passes on L and W. `ruff check .` clean.
- AC-0.2 `pba analyze data/test.mp4 --out runs/bcast --start 0 --end 60` completes headless on L (CPU) and W (GPU), writes every table of SPEC §4.2 (empty tables allowed where the stage is not built yet, with correct columns) + `metrics.json` valid against schema.
- AC-0.3 Core imports no tkinter/customtkinter (`tests/acceptance/test_m0.py::test_headless_imports`).
- AC-0.4 `safety.verify_checkpoint` accepts both shipped models and rejects a crafted malicious pickle (os.system global) without executing it.
- AC-0.5 Upstream defects SPEC §10 #2, #4, #5, #8, #9 fixed and covered by tests; `--device auto` falls back to CPU.
- AC-0.6 D-BCAST sanity (`pba qc`): no reported player speed > 8 m/s, no ball speed > 35 m/s (ball speeds only from 3-D fit or absent).
- AC-0.7 W throughput on D-BCAST: ≥ 10 processed frames/s (report measured value).

## M1 — Calibration (PASS 2026-11-07, unchanged; AC-1.4 re-run on D-OWN)
- AC-1.1 D-SYN: over ≥ 50 random fixed-camera poses (height 2.5–6 m, 0–8 m behind baseline, lateral offset ±2 m, hFOV 50–100°, 1920×1080), with kp noise σ = 1.5 px: median focal error ≤ 3 %, median reprojection error of 3-D test points (incl. z up to 3 m) ≤ 3 px, ground back-projection error at court points ≤ 0.10 m.
- AC-1.2 Mirrored/flipped kp sets are detected and corrected (D-SYN cases).
- AC-1.3 D-BCAST: on frames with court_ok, mean kp reprojection error ≤ 3 px (640×360).
- AC-1.4 [OWN] On D-OWN: automatic mean reprojection error ≤ 4 px at 1080p; static lock within the first 20 s; no false re-calibration; the NVZ-line offset (outer edge vs keypoint) measured and recorded in `calibration.json` (SPEC §5.7 v2). Fallback `pba calibrate --points` works non-interactively.
- AC-1.5 `calibrate_from_points` on 20 simulated cameras (2.5–6 m, σ = 1 px): focal error ≤ 3 %, median ground error ≤ 0.10 m, median reprojection ≤ 3 px; calib.json save/load round-trip exact.
- **AC-1.6 Calibration is a confirmed input (added 2026-11-10, M2c; `tests/acceptance/test_m2_calibration.py`).**
  `metrics.calibration.status` ∈ locked | manual | unlocked | failed. **failed** = no manual camera and not one sample with an
  acceptable court fit (`n_court_ok` = 0, with or without homography fallbacks): then no table that needs court coordinates is
  emitted (players, events, shots, rallies empty; the identity stage is not run), `pba analyze` still saves `detections.jsonl.gz`,
  prints one line telling the person to calibrate, exits with code 3, and `pba qc` FAILS. The same stream with a manual camera →
  status manual and the roster ids at ≥ 0.9 coverage. Good keypoints → locked, as before.
  **Manual path:** `pba reanalyze DIR --points points.json` (or `--calib calib.json`) solves, prints per-point residuals and
  warnings, stores the camera in `run.json`, and re-analyses without inference. **Review page step "0. Sân"**: a frame at source
  resolution with zoom/magnifier (a click lands within 2 source px), the named court points clicked in a guided order (≥ 6; the
  page shows which point is next on a small court diagram), the court-line model drawn over the frame from the current points
  as they are placed, per-point residual, "Lưu points.json"; it opens first when status is failed/unlocked. When the status is
  locked/manual the same panel shows the projected court lines over a frame — a wrong calibration is visible at a glance (D15).
  **QC check on D-PUB (W + Chrome):** from the failed runs of `pirates-orlando-men` and `pirates-daytona`, QC clicks the points
  in the page (count + minutes, once per camera mount — reported separately from the per-match actions of AC-2.5), re-analyses,
  and gets: status manual, mean residual ≤ 4 px, four court players in the proposal, analyze stage ≤ 0.2 × video duration on W.

## M2 — Players (doubles identity, semi-automatic) — v2
- AC-2.1a D-SYN, both modes (`tests/acceptance/test_m2.py`, scenarios end_change_match and crossings, auto and roster): IDF1 ≥ 0.95;
  ID switches ≤ 1 per 10 rallies; spectators/referee never assigned a player_id; ≤ 2 ids per team. **Roster mode: the output ids are
  the roster ids verbatim** (no re-lettering), in both games of end_change_match.
- AC-2.1b D-REG (`tests/acceptance/test_m2_regression.py`, FROZEN): all 14 families pass in roster mode — R1 2× noise (auto + roster),
  R3 cut-box bystander, R4 static sideline coach, R5 end change via lanes/bench, R6 end change on the same lane, R7 hidden behind a
  bystander, R8 drink break with a pacing coach, R9 box order (I5), R10 drill from behind the far baseline, R11/R11b substitutes
  (own id, same-shirt), R12 no jump across the net, R13 quick end change, R14 stacking in team shirts, R15 corrections exact
  (swap/unknown rows byte-identical outside [t0,t1); a tag changes nothing before its frame); **R15b order-free**: the result of a
  corrections list does not depend on the order in which the person recorded the ops — `[unknown, tag]` ≡ `[tag, unknown]`,
  `[swap, tag]` ≡ `[tag, swap]` (tags are anchors, applied before the row ops; SPEC §5.4 v2).
- AC-2.2 D-SYN: median foot-position error ≤ 0.15 m; speed RMSE ≤ 0.4 m/s; distance error ≤ 5 %.
- AC-2.3 D-BCAST: never more than 2 player_ids per side; no player speed > 8 m/s. Invariants I1–I3 counters = 0 on every run.
- AC-2.4 [OWN] On ≥ 2 D-OWN sessions, roster mode (roster from `roster_proposal.json` confirmed by a person, no other correction):
  (a) ≥ 90 % of in-rally frames have all 4 tagged players (95 % is the v2 target); (b) identity correct ≥ 95 % on the D-OWN-GT
  sparse-identity labels (≥ 200 player-frames per session, labelled by a person, QC checks 50 of them by eye); (c) team correct
  100 %; (d) no non-player holds an id in any rally frame; (e) `tracking.invariants` all 0. Auto mode on the same sessions:
  `roster_proposal.json` names the 4 players correctly (QC reads the thumbnails) in ≥ 90 % of sessions — INFORMATIONAL (D11 trend).
- AC-2.5 Review workflow: `pba review DIR` opens offline; a person can confirm/assign the roster (with handedness), swap/unknown/tag
  identities per rally, and fix rally boundaries/winners; saving yields `roster.json` / `corrections.json`; `pba reanalyze DIR --roster
  --corrections` reproduces the tables with exactly those changes (R15, R15b) in ≤ 60 s for a 20-minute match on L **with 3 tags +
  3 swaps + 3 unknowns** (`qc/probes/m2/probe_scaling.py 36000 --corrections 3`; a replay with corrections must not cost one extra
  identity pass per tag). `pba reanalyze` prints what each op changed (rows added / removed / relabelled) so a person sees a tag that had
  no effect. QC measures the manual
  actions needed per D-OWN match and reports them (target ≤ 2 minutes for a clean match).
- AC-2.6 Scale: identity stage ≤ 60 **normalised** s for 108 000 frames on L (`qc/probes/m2/probe_scaling.py`, `speed_factor.py`); `players:` keys ≤ 25; identity code ≤ 1,050 lines (`qc/probes/m2/keys.py`). The probe has 5 persons per frame *with a locked calibration*; a crowded scene is only bounded because the play-area filter works — which is why AC-1.6 forbids analysing without a calibration.
- Retired from v1 (archived in `qc/archive/`): low-camera (1.48 m) families, warm-up coach families, same-shirt handover 0.5–1 s,
  three-player drill with a pacing coach, P2 calibration gates, the 616-scene sweep as a gate (it may be run as information).

## M3 — Ball, 3-D, hits, bounces
- AC-3.1 D-SYN: bounce F1 ≥ 0.90 (match ±3 frames); bounce landing error median ≤ 0.25 m; hit F1 ≥ 0.90 (±3 frames) with correct player ≥ 95 % of matched hits.
- AC-3.2 D-SYN: launch speed error median ≤ 10 %; apex error median ≤ 0.25 m; net clearance error median ≤ 0.10 m.
- AC-3.3 Ball speed is never computed from ground projection of an airborne ball (code review + test).
- AC-3.4 `pba label` works for all D-OWN-GT label kinds (smoke test, QC uses it to label); `scripts/train_ball.py` runs one epoch on a tiny fixture dataset (smoke) and documents the labelled-frame format.
- AC-3.5 [OWN] vs D-OWN-GT (≥ 30 rallies per session): hit precision ≥ 0.85 & recall ≥ 0.85 (±3 frames); hitter correct ≥ 90 % of matched hits; bounce recall ≥ 0.80; ball detected in ≥ 70 % of in-rally frames (else train the dedicated ball model, M3b).
- AC-3.6 [OWN] audio aid (optional, D7): if implemented, hit timing from audio onsets improves hit F1 on D-OWN-GT; if not, report why.

## M4 — Rallies, shots, rules, score
- AC-4.1 `tests/acceptance/test_score.py` (rule cases from RULES_DIGEST §4 incl. the v2 additions: replay, first server on the right after a side out, configurable game_to/win_by): 100 % pass.
- AC-4.2 D-SYN: rally count exact; rally winner correct ≥ 95 %; shot idx correct ≥ 95 %; shot type accuracy ≥ 85 % (macro over types present); two-bounce faults detected ≥ 90 %; `uncertain` line calls count as in.
- AC-4.3 Score reconstruction on D-SYN full games: final score exact for ≥ 90 % of games; parity check flags injected position errors; first server auto-detected.
- AC-4.4 [OWN] rally count within ±5 % of D-OWN-GT; winner team correct ≥ 85 %; every rally has a clip; score mismatches are flagged in review (not silently fixed).

## M5 — Metrics
- AC-5.1 Every KPI K1–K24 of SPEC §7 v2 implemented (MVP eight first, hand-back allowed after the eight); `tests/acceptance/test_metrics.py` hand-computed fixtures pass (tolerance 1 %).
- AC-5.2 `metrics.json` validates against `schemas/metrics.schema.json`; every rate exposes numerator & denominator; every rally-based KPI exposes the rally ids behind it (for clip links).
- AC-5.3 D-SYN: K3 kitchen_arrival_s error median ≤ 0.2 s; K18 partner distance error ≤ 0.15 m.
- AC-5.4 [OWN] QC hand-computes the MVP KPIs on 10 rallies of one D-OWN session from the clips: agreement within 10 % (rates) / 0.3 s (times) / 0.3 m (distances).

## M6 — Pose & technique
- AC-6.1 Angle/geometry functions unit-tested (QC fixtures).
- AC-6.2 D-SYN with pose: every check of SPEC §5.8 returns the correct verdict on QC scenarios ≥ 90 %; serve legality outputs only FAULT / UNCERTAIN / OK and returns UNCERTAIN when keypoint confidence is low; far-side checks outside the §5.8 v2 list return `uncertain`.
- AC-6.3 [OWN] keyframes exist for ≥ 90 % of near-side shots; QC review of 20 keyframes: skeleton on the correct player ≥ 90 %, caption correct, stroke_side correct ≥ 90 % given handedness.
- AC-6.4 W: pose adds ≤ 50 % to total processing time (pose only in windows).

## M7 — Report, clips, review, trends
- AC-7.0 M7-lite (ships with M4): `clips/` for every rally + `clips/index.json`; **overlay variant of each clip** (ball trail, landing marks, player ids, score, minimap — D15) alongside the plain clip; `report.html` with the rally list and clip links; `pba review` roster + identity fixes (AC-2.5). QC checks 10 overlay clips by eye: ball trail on the ball, ids on the right players, landing marks where the ball lands.
- AC-7.1 `pba report` produces a single offline-viewable `report.html` (no external network requests), Vietnamese labels, all sections of SPEC §5.10 v2 in that order, "3 điều cần sửa" with evidence clips; QC screenshot review at 1440 px and 390 px widths shows no broken layout.
- AC-7.2 `annotated.mp4` plays, overlays correct IDs/score (QC frame review) — lowest priority, after AC-7.1.
- AC-7.3 `pba trends` over ≥ 2 match dirs produces `trends.html` + `trends.csv`.
- AC-7.4 W end-to-end on a 20-minute 1080p30 clip: total time ≤ 3× video duration (report measured).
- AC-7.5 [OWN] Coach review: the owner/coach reads the report of one D-OWN match and answers QC's 5-question form (QC_PROTOCOL §5); any KPI the coach cannot interpret or does not trust is a finding.

## Global
- AC-G.1 All acceptance + unit tests pass on L and W; ruff clean.
- AC-G.2 README (Vietnamese quick start for the club: record → analyze → review → report) + `docs/CAMERA_SETUP.md` up to date.
- AC-G.3 No secrets, no videos > 20 MB committed besides upstream `data/test.mp4`.
- AC-G.4 Determinism: `pba reanalyze` twice on the same inputs gives identical tables (hash compare).

## QC procedure (per milestone) — details in `docs/QC_PROTOCOL.md`
1. Builder hands back on branch `v2` (or `v2-m<N>` merged into `v2`) with `docs/CURRENT.md › Builder log` updated: what changed, measured numbers, known gaps, the one hypothesis of the round.
2. QC runs: `pytest -q`, acceptance tests, `pba qc` on D-BCAST and D-OWN, the D-OWN gates with human labels, GPU run on W, code review (independent reviewer when high-stakes), the manual-action count of the review workflow.
3. QC writes the verdict per AC in `docs/CURRENT.md`. Failing items return with a concrete repro. P5 applies.
