# Acceptance criteria v2 (QC-owned, 2026-11-08; M3 gates set 2026-11-11)

A milestone is DONE only when every criterion below for it is marked PASS by QC in `docs/CURRENT.md`.
The builder may not edit this file, `tests/acceptance/`, `qc/sim/`, `qc/fixtures/`, `docs/API_CONTRACT.md`.
Disagreements go to `docs/CURRENT.md › Questions`. Owner decisions in `docs/DECISIONS.md` override this file.

## Process rules (new in v2 — they bind QC as much as the builder)
- **P1 Frozen per milestone.** The criteria and the acceptance tests of the *current* milestone do not change while it is open.
  New situations go to `CURRENT.md › Backlog`; QC may add them only when the milestone closes, with the owner's OK.
- **P2 Real footage is the referee.** Every gate that can be measured on real footage is; simulation is a regression guard and a
  unit-level check of physics/geometry, never the only evidence for a parameter or a verdict. **For v1 the real footage is D-PUB
  (DECISIONS D16)**; D-OWN re-runs the same criteria when it exists.
- **P3 One change per round.** A hand-back contains one hypothesis and its measurement (before/after, by layer where applicable).
- **P4 QC reproduces, does not design.** QC re-runs the builder's numbers, decomposes a failure to the layer where it happens and
  states the evidence. QC does not prescribe formulas or algorithms; design proposals go to the owner as options.
- **P5 Stop rule.** Three consecutive rounds without improvement of the milestone's primary real-footage metric → stop, report to
  the owner, and change approach or scope. No fourth round of the same kind.
- **P6 Complexity budget** (SPEC §5.4 v2): identity keys ≤ 25, identity code ≤ ~900 lines; adding a key means deleting one.
  2026-11-09: the written rationale `docs/IDENTITY_SOLVER.md` is accepted for 1,011 lines; **hard cap 1,050 until M2 closes**, then the
  budget is re-set with M3. **M3 budget (2026-11-11, `qc/probes/m3/keys.py`):** `ball:` + `hits:` + `bounces:` ≤ 28 keys from round 4 (24 before; +4 for the 3-D fit only; `ball:` ≤ 14); ball + event code (`track/ball*.py`, `physics/`, `events/hits*.py`, `events/bounces*.py`) ≤ 1,200 lines, of which
  the 2-D tracker ≤ 350. The identity budget stays 25 keys / 1,050 lines.
- **P7 Human decisions**: scope of gates, product trade-offs (what stays manual), data collection, stopping a direction,
  KPI definitions. QC and builder propose; the owner decides.

## Datasets
| ID | What | Source | Used for |
|---|---|---|---|
| D-SYN | Synthetic doubles rallies → `FrameDetections` stream + ground truth (players, ball 3-D, hits, bounces, shot types, rally outcomes, camera). Noise, dropouts, false positives, spectators, ID crossings, side switches, end change. Deterministic seeds. | `qc/sim/` (QC-owned) | algorithm regression, physics/geometry accuracy |
| D-REG | 14 frozen club situations as hand-built detection streams (`tests/acceptance/test_m2_regression.py`) | QC-owned | M2 regression (roster mode) |
| D-BCAST | `data/test.mp4` — 640×360 PPA broadcast highlights (cuts, moving camera) | upstream repo | smoke + "must not crash / no absurd values" |
| D-OWN | Club fixed-camera footage **at spec** (camera ~4 m, 1080p, one court in frame, CAMERA_SETUP v2): ≥ 3 sessions × ≥ 20 min, ≥ 1 with a substitution or end change. Interim: `own1` (6 m 20 s, 1276×718, camera 1.48 m — below spec) is a smoke clip only. | owner | real-world accuracy (all [OWN] gates) |
| D-PUB | **The v1 referee (D16).** Public fixed-camera videos under `PBA_OWN_DIR/pub/`, fetched at exactly 1080p, licence recorded per file, never a frame or clip in the repo: `pirates-orlando-men` (indoor, 4 people), `pirates-daytona` (outdoor, adjacent courts, spectators), `pirates-women` (indoor, shared surface, far-left corner outside the frame — the hard case; reported, not gated). All are corner views from 1.7–2.0 m, edited (intro with captions, cuts, burned-in scoreboard, cropped frame). The automatic court model fails on them; calibration is manual (AC-1.6). The burned-in scoreboard is never an input to the pipeline. New clips need real frames at 10 % / 50 % / 90 % before approval. | YouTube (Pickleball Pirates), standard licence — internal R&D only | real-world accuracy for v1 |
| D-PUB-GT | Labels on D-PUB: (a) rally list + score after each rally, read from the burned-in scoreboard and the cuts (objective, independent of the pipeline); (b) sparse identity — the four players every 5 s in rallies, ≥ 200 player-frames per clip; (c) hits / bounces for ≥ 30 rallies and ball centres ≥ 2 000 frames in one clip (M3; state 2026-11-12: `<id>_ball_gt.json`, 477 + 519 centres, interim). QC pre-labels from the frames; **the owner signs off** a sample (contact sheets, ~10 minutes per clip). | QC + owner | the gates of v1 |
| D-OWN-GT | Human labels on D-OWN with `pba label`: (a) sparse identity — all visible players every 5 s in rallies (≥ 200 player-frames per session); (b) rally boundaries + winner + server for all rallies; (c) hits (frame, player) and bounces (frame) for ≥ 30 rallies per session; (d) ball centres ≥ 2 000 frames in one session. Labels are made by a person; agents may pre-label, never sign off. | owner + QC | real-world accuracy |

Real-footage criteria are marked **[OWN]**. **v1 (D16, 2026-11-10): they are measured on D-PUB against D-PUB-GT**, clip by clip,
and a milestone is complete when they pass there; the D-OWN run is repeated later and is not a condition of v1. Because the D-PUB
cameras are low corner views (D17), a threshold that depends on what the camera can see is applied **relative to the view's
ceiling**: QC's ledger measures the share of in-rally frames in which the detector offers a candidate for all four players
(layer L1), and the criterion is "≥ 0.95 × that ceiling" where the text says an absolute coverage; identity-correctness, team,
non-player and invariant criteria stay absolute. Results on own1 remain INTERIM.

Machines: L = Linux CPU (QC container). W = owner's Windows laptop (i5-11400H, GTX 1650 Max-Q 4 GB, Python 3.10).
**Timing on L is normalised (2026-11-10).** The QC container is not the same hardware every session (the unchanged reference commit
took 57.4 s on 2026-11-09 and 79 s on 2026-11-10). Every L time limit is therefore checked on *normalised* seconds:
`qc/probes/m2/speed_factor.py` runs the 108 000-frame probe on the reference commit 353da93 and on HEAD in the same session;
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
- **AC-1.7 A manual camera explains the clicks (added 2026-11-11; `test_m2_calibration.py::test_ac_1_7_*`).** On a 1.9 m corner
  view with the principal point 200 px off-centre (a cropped video, as all D-PUB clips are) and 1 px click noise:
  `calibrate_from_points` with 7 points (5 ground points of the near half + both post tops) and with 9 points gives mean residual
  ≤ 2 px and ground error ≤ 0.08 m (worst seed 0.15) on the near half, ≤ 0.25 m (0.45) on the far half; the centred view stays as
  good. One click 150 px off → `CalibrationError` naming that point, no camera. **D-PUB check (QC):** `pba reanalyze --points
  qc/fixtures/pub/<id>_points.json` on the three clips → status manual with mean residual ≤ 4 px (women's clip: 24 px on `4005df1`).
  Panel 0 (QC, Chrome on W, 2026-11-11: 7 points placed in 17 actions, preview and download work, court lines of the camera in
  use are drawn): the controls (next point, skip, undo, save) stay visible next to the magnifier on a 1536 × 680 viewport; the
  court diagram does not stack an off-ground point on its ground twin; the page says that the camera is solved at re-analysis.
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
- **AC-2.4 on D-PUB (v1 referee, D16) — QC's fixtures and probes, 2026-11-11.** Roster = `qc/fixtures/pub/<id>_roster.json`,
  calibration = `<id>_points.json`. (b) identity: `qc/probes/m2/pub_identity.py` against `<id>_identity_gt.json` (QC pre-labels:
  130 player-frames in 39 frames / 55 in 18; owner's sign-off pending) ≥ 0.99, no wrong id inside a rally. (a) coverage, until
  rally labels exist: `qc/probes/m2/pub_coverage.py` — share of the frames in which the detector offers ≥ 4 people in the tracking
  area that have all four ids ≥ 0.82 (`pirates-orlando-men`) and ≥ 0.90 (`pirates-daytona`), ≥ 3 ids ≥ 0.98 (QC experiment: 0.846 / 0.919); (e) invariants 0.
  **Regression family R16** (`test_r16_…`): a roster player keeps his rows 2 m behind a baseline and 1.5 m outside a sideline.
  State on `4005df1`: identity 0.992 / 1.000 PASS; coverage 0.599 / 0.740 FAIL (row filter, SPEC §5.4 "Rows [v2.3]").
  **State on `3c85327` (M2c round 2, QC on L): identity 129/130 = 0.992 and 55/55 = 1.000 (the one error is in dead time); coverage
  0.852 / 0.904, ≥ 3 ids 0.988 / 0.995; invariants 0 → PASS on QC's pre-labels. The owner signed off the labels on 2026-11-12 (contact
  sheets of all 39 + 18 labelled frames) → AC-2.4 PASS on D-PUB, M2 closed for v1. Still QC's work, with the rally list of M4:
  the label count (≥ 200 player-frames per clip).**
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
M3 is built in rounds, one hypothesis each (P3); each round has its own gate and keeps the earlier ones green:
**round 1** the 2-D track is the match ball (AC-3.0a — ACCEPTED 2026-11-12, `1b70f6c`) → **round 2** the track sees the whole
flight (AC-3.0c — ACCEPTED 2026-11-12, `1c347c5`) → **round 3** contacts: bounces, hits, hitter, whose ball (AC-3.0b, AC-3.1 —
ACCEPTED on these gates 2026-11-13, `4e4f85c`) → **round 4** depth: the 3-D fit (AC-3.2, AC-3.3, AC-3.5a — `e278744` RETURNED
2026-11-16: the fit is kept, but it withholds half of the real contacts, and the code crashes under pandas copy-on-write) →
**round 4b** recall with depth (AC-3.5b, AC-3.5 audit, env gate, runtime — `db8da2a`: part A ACCEPTED, part B RETURNED
2026-11-16) → **round 5** candidates + evidence + events labelling tool (SPEC §5.6 v2.9; AC-3.5b, AC-3.5c, AC-3.4) → the
owner's labels (≥ 30 rallies of `pirates-orlando-men` and of `pirates-daytona`) → **round 6** typing fitted on the labels,
AC-3.5 measured on them (held-out clip) → M3 closes → detector (M3b) only if the ledger says so. Sim gates run in auto mode and, for the hitter, also in roster mode.
- **Environment (all milestones, added 2026-11-16):** `tests/acceptance/test_env.py` — a complete analysis runs with pandas
  copy-on-write (the default of pandas ≥ 3; `pyproject.toml` allows `pandas>=2.0`). QC's L: Python 3.13, numpy 2.3.5, pandas 3.0.5.
- **Runtime of the ball + event stage (M3, from round 4b):** `run.json › ball_events_seconds` ≤ 3 × the round-3 value on the
  same machine — L: 38.7 / 62.2 / 21.4 s (orlando / daytona / women) → ≤ 116 / 187 / 64 s; W: 61.8 / 101.6 / 43.9 s → ≤ 185 /
  305 / 132 s. (`e278744` on W: 1,001 / 783 / 616 s; L, with the copy-on-write fix: 633 s for orlando.) D18 still holds for the
  detector and the whole run; this budget is for the stage QC re-runs at every verdict.
- **AC-3.0 The `ball` table is the match ball** (added 2026-11-11 from D-PUB: the M0 tracker was on the ball in 0.46 / 0.32 of the
  labelled frames and somewhere else in 0.54 / 0.67). One row per frame at most. D-SYN: `tests/acceptance/test_m3_ball.py`,
  radius 6 px. D-PUB: `qc/probes/m3/pub_ball.py` against `qc/fixtures/pub/<id>_ball_gt.json`, radius 15 px, read by window kind
  (`flight`, `near_camera`, `second_ball`); both clips: rows on a `static_candidates` place ≤ 0.01, no `det` row on a box > 130 px.
  - **AC-3.0a (round 1, closed)** D-SYN on `end_change_match` and `high_fps`: recall ≥ 0.95 of the frames in which the ball is in
    play and inside the image; wrong place ≤ 0.02; rows on frames with no ball in play ≤ 0.02 of the rows — and the same three
    numbers with a `static` fixture and with a `graphic`. D-PUB on the sample of that day (236 / 136 frames, all windows):
    correct ≥ 0.92 / 0.70, wrong ≤ 0.03 / 0.25 → 0.992 / 0.000 and 0.750 / 0.228.
  - **AC-3.0c (round 2, closed; stays the regression gate)** D-SYN: a 74-minute session keeps the numbers of AC-3.0a in every
    game; `weak_detector`: recall ≥ 0.90, wrong ≤ 0.035, stray ≤ 0.06. `detections.jsonl.gz` stores ball boxes ≥ 0.03. D-PUB on
    the `flight` windows: `pirates-orlando-men` correct ≥ 0.92, wrong ≤ 0.03; `pirates-daytona` correct ≥ 0.93, wrong ≤ 0.04;
    correct ≥ what the stored detections offer − 0.02. *Verdict `1c347c5`: published sample 0.942 / 0.006 and 0.959 / 0.021;
    fresh held-out windows (14 windows, 349 frames) 0.877 / 0.000 (flights 0.991, the near-lens window 0 of 15) and 0.982 / 0.018;
    whole sample now, `flight`: 0.991 / 0.002 and 0.970 / 0.020.*
  - **AC-3.0b (round 3) whose ball it is.** D-SYN: the `second_ball` variant passes the three numbers of AC-3.0a (it was `xfail`
    in rounds 1–2). D-PUB on `flight` + `second_ball` windows: `pirates-daytona` correct ≥ 0.90 and wrong place ≤ 0.05
    (`1c347c5`: 0.861 / 0.123 — in the two `second_ball` windows the track is on another court's ball in 55 of 58 frames);
    `pirates-orlando-men` as AC-3.0c. (2026-11-11 this read "all windows ≥ 0.75": with 461 flight frames now in the sample that
    number no longer says anything; the binding condition, wrong ≤ 0.05, is unchanged.)
  - **`near_camera` (reported; a detector limit):** the ball at a player's legs next to the lens is offered by the detector in
    0.31 of 36 labelled frames (0.08 at confidence 0.25; image sizes 480–1280 tried, none helps) and tracked in 0.11. It decides
    whether the near-corner server's contact is seen: measured with the hits in round 3, then M3b (dedicated ball model) or not.
  - Reported, not gated here: rows inside `insert` / `outro` of the timeline fixtures (F-v2-19, gated with the rallies in M4).
  - **Labels (QC_PROTOCOL §3a).** Each verdict is measured on the published sample AND on windows labelled fresh for that
    verdict on a new time grid (held-out); afterwards they are published and the next gate applies to the grown sample. State
    2026-11-12: 477 + 519 centres in 18 + 20 windows; ≥ 2 000 in one clip (D-PUB-GT c) and the owner's sign-off of a contact
    sheet before M3 closes. `pirates-women` (30 fps) has no ball labels yet (QC's path search does not finish on its composites).
    Correction 2026-11-12: four windows of the first sample were one frame late (`ffmpeg -ss T` returns frame round(T·fps)).
- AC-3.1 (round 3) D-SYN `tests/acceptance/test_m3.py`, both scenarios, auto and roster mode: bounce F1 ≥ 0.90 (match ±3 frames); bounce landing error median ≤ 0.25 m; hit F1 ≥ 0.90 (±3 frames) with correct player ≥ 95 % of matched hits (auto mode through the id mapping; **roster mode: the tagged id itself**). No 3-D is needed for these.
- **AC-3.1b (round 4b) D-SYN, depth must not cost hits** — `tests/acceptance/test_m3.py::test_ac_3_1b_hit_recall_and_precision` on `end_change_match` (293 hits, ±3 frames): clean stream recall ≥ 0.92 and precision ≥ 0.92; `weak_detector` stream (test_m3_ball.py) recall ≥ 0.80 and precision ≥ 0.90. QC on L: `4e4f85c` .925 / .922 and .819 / .842; `e278744` .857 / .977 and **.700** / .976.
- AC-3.2 (round 4) D-SYN `tests/acceptance/test_m3.py`: launch speed error median ≤ 10 %; apex error median ≤ 0.25 m; net clearance error median ≤ 0.10 m; `shots` has one row per hit (the test fails, no longer skips, on an empty table).
- AC-3.3 (round 4) Ball speed is never computed from ground projection of an airborne ball: wherever the ball has x, y, z above 0.5 m, height error median ≤ 0.3 m and ground position error median ≤ 0.5 m; no speed above 35 m/s (the test fails, no longer skips, without 3-D rows).
- AC-3.4 `pba label` works for all D-OWN-GT label kinds (smoke test, QC uses it to label); `scripts/train_ball.py` runs one epoch on a tiny fixture dataset (smoke) and documents the labelled-frame format.
- AC-3.5 [OWN] vs D-OWN-GT (≥ 30 rallies per session) — **v1: on D-PUB.** Hit precision ≥ 0.85 & recall ≥ 0.85 (±3 frames); hitter correct ≥ 90 % of matched hits; bounce recall ≥ 0.80; ball detected in ≥ 70 % of in-rally frames (else train the dedicated ball model, M3b).
  - **How it is measured until the owner's labels exist (QC_PROTOCOL §3b):** *precision* by QC's audit of emitted events (a sample fixed before looking, 20 hits + 10 bounces per labelled clip, each judged on a tile; log in `qc/audits/`); *recall* only on anchors (kinks of QC's own labelled ball paths — clean flights, so an upper bound) and from the builder's own stretch reviews. The formal gate needs ≥ 30 rallies of one clip labelled by a person with the events review tool (AC-3.4) and signed off by the owner.
  - **State `4e4f85c` (audit 2026-11-13, 78 events):** hit precision **0.84** (Orlando, 16/19) · **0.61** (Daytona, 11/18) · 0.38 (women, 3/8); hitter correct in 26 of 26 decidable true hits of the two roster clips; bounce precision 8/8 · 7/8. The 15 false hits: 6 ball handling in dead time (ball in the hand, bounced on the floor or caught before a serve), 8 the ball of another court, 1 contact 8 frames off. Anchors: event within 3 frames for 12 of 13 flight kinks, 0 of 2 near the lens (F-v2-25). → not met.
  - **AC-3.5a (round 4), label-free, every clip — `qc/probes/m3/pub_events.py`:** hits farther than 2.0 m (in the image, at the hitter's depth) from the hitter's body axis ≤ 0.02; hits without a players row ≤ 0.02; **hits whose ball is behind the hitter (box size < 0.5 × the size of a 74 mm ball at the hitter's depth) ≤ 0.03** (`4e4f85c`: 0.004 · 0.004 · **0.204** on women); no event inside an insert.
  - **Round-4 verdict on real footage:** a fresh QC audit of the same design — hit precision ≥ 0.85 on `pirates-orlando-men` and on `pirates-daytona`, no audited event on another court's ball in either; `pirates-women` is judged by AC-3.5a and its audit is reported (QC's tiles are noisy on its green court). Ball handling before a serve that is a real paddle contact counts as correct here (the rally stage, M4, decides what is a shot — superseded from round 6: dead-time contacts are false, QC_PROTOCOL 3b); a floor bounce or a ball in the hand typed `hit` does not.
  - **State `e278744` (audit 2026-11-16, 78 events, `qc/audits/m3_round4_events_audit.json`):** hit precision **0.71** (Orlando, 12/17) · **0.70** (Daytona, 14/20) · 1.00 (women, 11/11); hitter correct in 25 of 25 decidable true hits; bounce precision 9/9 · 8/8 · 4/4; no audited event on another court's ball. **All 11 false hits are a ball in the hand** (released for a drop serve, tossed, caught). Of the 30 true hits of the round-3 audit, 14 are still emitted (orlando 6/16, daytona 6/11, women 2/3); of its 17 true bounces 15. → not met.
- **AC-3.5b (round 4b) every crossing of the net is explained by a hit — label-free recall, `qc/probes/m3/pub_crossings.py`:** two consecutive bounces on opposite sides (≤ 4 s apart, outside intro, inserts, outros, overlays and end changes, not across a jump cut — corrected 2026-11-16) need a hit between them by a player of the first bounce's side. From 2026-11-19 an unexplained crossing is left out when a player of the hitting side has no players row in at least half its frames (reported as "hitter side unseen"). Explained ≥ **0.85** in `pirates-orlando-men` and `pirates-daytona`, ≥ **0.70** in `pirates-women` (from round 5: ≥ 0.53, see below). On the simulator's truth 1.000; `4e4f85c` 0.798 / 0.703 / 0.559; **`e278744` 0.327 / 0.425 / 0.161**; QC judged 12 of 12 unexplained crossings of the two roster clips on a strobe: each one a missed paddle contact, 49 of 74 / 44 of 69 by a far-side player (not the near-lens limit F-v2-25). A hit may not be emitted *because* two bounces lie on opposite sides: the probe measures; QC audits frame and hitter.
- **Round-4b verdict on real footage:** a fresh QC audit — hit precision ≥ 0.85 on `pirates-orlando-men` and on `pirates-daytona`, no audited event on another court's ball, hitter correct ≥ 0.90 of the decidable true hits; AC-3.5a and AC-3.5b in all three clips.
  - **State `db8da2a` (QC 2026-11-16, `qc/audits/m3_round4b_events_audit.json`, 58 fresh events + 24 crossings):** part A ACCEPTED
    (pandas 3 on L: reanalyze exits 0; stage 90.8 / 78.9 / 46.8 s ≤ 116 / 187 / 64; players hashes unchanged). Part B RETURNED:
    crossings explained **.842 / .626 / .531** (probe corrected for overlays, end changes and jump cuts; `4e4f85c` on the same probe
    .797 / .703 / .545); hit precision **7/13 · 5/10 · 3/5** decided (3 / 6 / 5 unclear); the 13 false hits: 8 a ball in the hand
    or at the feet in dead time, 2 floor bounces typed hit, 2 rings with no contact, 1 another player's contact; no other court's
    ball in the sample (but 6 of round-3's foreign-ball events are emitted again). Unexplained crossings (24 judged): 13 a missed
    contact that is visible, 2 hitter out of frame or occluded, 6 a false bounce (net 4, overlay 1, other court 1), 3 unclear.
    Daytona: for 16 crossings round 3 had a hit between the bounces and round 4b has no event at all. Paddle boxes are no
    evidence: a box within 40 px of the ball at 2 of 67 verified hits. Shots with a speed: 94 / 114 / 40 of 503 / 406 / 363 hits.
- **Round 5 (SPEC §5.6 v2.9: candidates, typing, evidence; the labelling tool) — gates:**
  - **AC-3.5b (candidates)** explained ≥ 0.85 in `pirates-orlando-men` and in `pirates-daytona`; `pirates-women` ≥ **0.53** (no
    regression — the 0.70 of round 4b moves to the M3b detector ledger: the match ball is tracked in a median 0.47 of the frames
    between two bounces there, 0.99 / 0.86 in the roster clips). Each of the 16 Daytona crossings in the audit's
    `daytona_lost_r3_hits` is explained, or the evidence names the reason for that crossing.
  - **AC-3.5c (typing, fresh QC audit of the same design, 16 hits per roster clip):** among emitted `hit`s no floor bounce, no ring
    without a contact, no other court's ball — together ≤ 1 per clip; hit precision counting everything but a ball in the hand in
    dead time ≥ 0.90; overall hit precision reported, not below round 4b (formal gate: round 6); hitter ≥ 0.90 of the decidable
    true hits; of the verified true hits of the round-3, 4 and 4b audits ≥ 95 % still emitted as `hit`; every candidate is in
    `contacts.parquet` with its type and `evidence`. Shots with a speed per hit: reported.
  - **AC-3.4 (events labelling)** `pba label VIDEO --mode contact --run RUN` walks the run's candidates (a strobe of ±8 frames
    around each), one key per verdict: paddle by player 1–6, hand, floor, no contact, other court; and marks a contact the run
    missed at the current frame. `labels.json` 1.1 adds `contacts` `[{"frame", "kind", "player_id"|null, "origin"}]` (1.0 files
    still load). `pba eval-events LABELS RUN` prints, inside the labelled rallies: hit precision, recall (± 3 frames), hitter
    correct, bounce recall, and the candidates' types against the labels. Smoke test on a fixture; QC labels one rally of
    `pirates-orlando-men` with it and the eval reproduces QC's count.
  - Kept green: AC-3.0b/c, 3.1, 3.1b, 3.2, 3.3, 3.5a, env, runtime budget, identity / players hashes; budgets 28 keys (`ball:`
    ≤ 14), ball + event + contact code ≤ 1,350 lines (1,200 until 2026-11-16).
  - **QC of the work in progress (2026-11-19, `qc/audits/m3_round5_wip_audit.json`; the owner's PC working tree, re-run on L:
    identical numbers).** Crossings .808 / .706 / .562 on the timelines with the 9 promo overlays QC had missed (`db8da2a` on
    the same probe .856 / .633 / .548); of 32 unexplained crossings judged on strobes: 17 a visible missed contact (mostly far
    side at the net — the builder's "bounce at the net in the image" is not the cause), 2 a contact typed floor, 6 hitter out
    of frame or at its edge, 4 a false bounce, 3 unclear. Typing on the dev audits: floor 0/4, no contact 0/2, hand 0/23,
    other court 5/8 caught. AC-3.1b `weak_detector` precision .849 (`db8da2a` .908): 16 of the 18 new false hits are the depth
    veto removed (9) or depth reassignment (7). On real footage the same depth test contradicts true contacts with confidence
    (Daytona D05–D12: 8 of 8 strobe-checked removed contacts are true, error 2–6 m at σ 0.05–0.5 m; audits: 3 of 56 true hits,
    0 of 16 false) — the fitted contact depth is overconfident on D-PUB (F-v2-36). Depth reassignment of the hitter: 3 of 3
    decidable right.
  - **Changes for the rest of round 5 (QC + PM, 2026-11-19):**
    - A fitted depth never vetoes or retypes a contact until F-v2-36 is fixed; it may reassign the hitter when the 2-D player is
      contradicted and another is consistent (reported per clip, with the cross-net ones listed).
    - AC-3.1b `weak_detector` precision ≥ **0.85** (0.90 until 2026-11-19; recall ≥ 0.80 and `clean` 0.92 / 0.92 unchanged).
      The 0.90 was reached only by the depth veto that the real footage refutes (real footage is the referee, P2 / D16); the
      0.90 returns with the depth veto once the fit's depth is consistent on D-PUB: of the dev audits' verified true hits with a
      fit, ≤ 5 % contradicted (now 3/56, and 8/8 of the Daytona sample).
    - AC-3.4: `rallies[]` gain `"contacts_complete": true|false` (key `C` in contact mode marks the rally done; default false);
      `pba eval-events` computes recall and bounce recall only inside complete rallies, precision inside every labelled rally,
      and prints how many rallies each figure covers. The tool ships first (own commit), so the owner can start labelling while
      parts A + B continue.
    - Parts A and B are committed together (the typing is what AC-3.1b and AC-3.5c judge); part C before them.
  - **Verdict round 5 (`676a2b8` C, `d760dea` A+B; QC 2026-11-19, `qc/audits/m3_round5_events_audit.json`): C ACCEPTED,
    A+B ACCEPTED AS THE CANDIDATE LAYER, typing carried to round 6.** L reproduces the hand-back exactly (hits 600 / 499 / 416,
    crossings .828 / .777 / .594, players hashes unchanged, stage 77.6 / 82.9 / 49.7 s on L). `pba eval-events` reproduces QC's
    own counts on a labelled sample (AC-3.4 PASS). Fresh audit: hit precision 8/14 · 10/14 · 2/5 (round 4b 7/13 · 5/10 · 3/5);
    floor / no-contact / at-rest among hits 4 and 4 per roster clip; precision without the ball in the hand .67 / .71; hitter
    5/7 · 8/8 — **AC-3.5c FAIL**, the classes left (ring without a contact, ball at rest or rolling, floor bounce, hand) are the
    ones the builder measured as not separable by 2-D evidence: they go to the labels. No lift among the false hits (Question 7:
    the box-size lift stays). Retention 78/82, true bounces 44/45, AC-3.5a, AC-3.0b/c, AC-3.1b PASS.
  - **Question 5 → AC-3.1 bounce F1 on `end_change_match` ≥ 0.89** until the depth fix (same reason as AC-3.1b weak 0.85; both
    back to 0.90 with round 6 part A). **Question 6 → `pub_crossings.py` leaves out an unexplained crossing when a player of
    the hitting side has no players row in at least half its frames** (identity is frozen: no contact of his can be attributed
    in M3; M4 infers those shots and flags them `inferred`). On `d760dea`: **.894 (9 left out) / .845 (9) / .679 (4)**;
    `db8da2a` .902 / .683 / .654. Gates unchanged (≥ 0.85 / 0.85 / 0.53): Orlando PASS, Daytona FAIL by 1 crossing.
- **Round 6 — typing by pose and by the rally (SPEC §5.6 v2.10; DECISIONS D20, D21: no manual labels).** Supersedes the
  label-based round 6 of 2026-11-19 (a).
  - **A — pose as a frozen input.** `pba pose RUN --video VIDEO` writes `pose.parquet` (SPEC §4.2 `pose`) for every player within
    reach of the ball at least ± 8 frames around every 2-D break of the ball path (or more; never keyed to the current event
    code's candidates only, so it does not have to be recomputed when the typing changes). Deterministic given the same device
    and weights; ≤ 20 min per clip on the owner's PC (reported `pose_seconds`). Pose evidence in `contacts.evidence` (SPEC v2.10).
  - **B — the rally decoder** types the candidates and writes `rallies.parquet` (start, end, `end_reason`, server side) and a
    confidence per event; a ball at rest or rolling, a ball in the hand and dead-time handling become `dead` (no event).
  - **C — the fitted depth on D-PUB (F-v2-36)**, as specified on 2026-11-19 (a): if its gate is met, the depth may again veto and
    retype and the two simulator gates return to 0.90; if not, depth stays evidence.
  - **D — `pba label --mode verify SAMPLE.json`**: shows QC's sample one event or window at a time (the strobe of contact mode);
    keys Y / N / U and an optional one-word note; writes `verify.json`. For the owner's calibration (QC_PROTOCOL §3d).
  - **Gates (QC verification sampling, QC_PROTOCOL §3d, on `pirates-orlando-men` and `pirates-daytona`; women reported):**
    hit precision ≥ 0.85; hitter ≥ 0.90 of the decidable true hits; bounce precision ≥ 0.90; recall (miss-check windows)
    ≥ 0.85; crossings ≥ 0.85 / 0.85 / 0.53 (probe of 2026-11-19 (b)); rallies: start and end right ≥ 0.85 of 20 sampled,
    no live play in 10 sampled dead stretches. Kept: AC-3.0b/c, 3.1 (bounce F1 `end_change_match` ≥ 0.89 until C passes),
    3.1b (weak precision ≥ 0.85 until C), 3.5a, retention ≥ 95 % of the verified true hits of every QC audit, players.parquet
    byte-identical, env, runtime budget of the ball + event stage. Reported: simulator rallies against
    `tests/acceptance/test_m4.py::test_ac_4_2_rally_count_exact` (M4 gates it).
  - **Budgets:** the decoder (`events/rally*.py`) ≤ 450 lines and ≤ 6 keys under `rally:`; pose evidence (`detect/pose.py` +
    `events/contact*.py` growth) inside the existing caps plus 150 lines (ball + event + contact ≤ 1,500); `pose:` keys ≤ 6.
    QC counts them with `qc/probes/m3/keys.py`.
  - M3 closes when these gates hold. A learned contact scorer (D21c) is allowed if the rules miss a gate: trained only on the
    decoder's high-confidence events of the other clip (leave-one-clip-out), CPU, its training sample and its held-out numbers in
    the evidence.
  - **Verdict round 6 (`9113f2e` D, `dfbbd57` + `4effb84` A, `452c1b6` B; QC 2026-11-19, `qc/audits/m3_round6_events_audit.json`):
    A, D ACCEPTED; B ACCEPTED as the decoder, its gates FAIL; C not closed.** L reproduces the hand-back exactly with the frozen
    pose (events 915 / 774 / 554, rallies 52 / 50 / 46); crossings .898 / .882 / .727 PASS; AC-3.5a, AC-3.0b/c, keys, unit tests
    PASS. Fresh sample (half size, confirming the builder's own FAIL; dead-time events false): **hits .55 (12/23) / .84 (21/25),
    bounces 5/9 · 4/10, hitter 11/12 · 19/19**; most false events are dead-time handling (dribbles, pickups, feeds, rolling balls:
    18 of 30); confidence ranks them (top tertile 6/7 · 8/9, bottom 2/9 · 5/8). Retention (in-play verified true hits, pooled)
    91/96 = .948 (gate .95); 5 of 6 audited dead-time contacts still emitted. `pub_rallies.py`: serve from behind the baseline
    .822 / .936 / .622, serve lands beyond the NVZ .400 / .532 / .178. Part C: the λ / a_z degeneracy holds for a free flight,
    but the fit never used the anchors that break it (a bounce is on z = 0; the contact is within reach of the posed hitter,
    whose ground position is known) — not closed.
  - **Answers (Questions 8–13):** 8 → pose runtime gate is **≤ 2.0 × the clip's duration** on the owner's PC (D-PUB 1.66 / 1.50 /
    0.81 × — PASS); `pose.imgsz` 256 only if the dev-set pose evidence does not degrade. 9 → frame set accepted (5 of 933
    candidates outside). 10 → **SPEC holds: dead time emits nothing**; QC_PROTOCOL 3b amended; audits flag `dead_time`. 11 →
    fitted speed allowed as positive evidence only until round 7 replaces it with a depth-free liveness (ball image speed in
    units of the nearest player's pixel height per second); if kept, the result must not change with the fitted speeds scaled
    × 0.7 and × 1.4. 12 → **retention gate pooled over all QC audits, in-play verified true hits ≥ 0.95** (per-audit n 12–36
    made 95 % a zero-loss rule: QC's design error); per audit reported. 13 → no new column: the server side is the side of
    `server_id` at the serve.
- **Round 7 — dead time out, play in (SPEC §5.6 v2.11).**
  - **A — the serve and the players segment the match.** A rally starts at a serve: the server behind his baseline, the
    receiver on the diagonal, both standing (≤ 1 m/s over the second before the contact); a rally ends when the ball is dead and
    the players' motion says so (they walk, turn, gather). These come from `players.parquet` (frozen identity, reliable) and
    weigh as strongly as the ball evidence in the decoder. Depth-free liveness replaces the fitted speed (Question 11).
  - **B — the decoder may retype paddle ↔ floor** from the pose (ball beyond the wrist on a swing → paddle; far from every wrist,
    at the floor's height in the image → floor), the ground point and the rules; the 2-D type stays a prior.
  - **C — the anchored depth fit** (F-v2-36): fit each flight with its bounce on z = 0 (with the ground point's σ) and its contact
    within reach of the posed hitter (prior σ ≈ 0.7 m); report λ and a_z per flight and the round-6 C gate. Pass → depth may
    veto and retype, the simulator gates return to 0.90.
  - **D — self-training (D21c)** if A–C miss a gate.
  - **Gates (QC verification sampling, full size, dead-time events false):** hit precision ≥ 0.85, bounce precision ≥ 0.90,
    hitter ≥ 0.90, recall (miss-check windows) ≥ 0.85 on Orlando and Daytona; crossings ≥ 0.85 / 0.85 / 0.53; `pub_rallies.py`
    serve from behind ≥ 0.90 and no event outside a rally; retention pooled ≥ 0.95; AC-3.0b/c, 3.1 (0.89), 3.1b (0.85), 3.5a;
    players byte-identical; runtime (stage, pose ≤ 2 × clip); budgets. Women reported. M3 closes when these hold.
  - **Verdict round 7 (`bcc0589` A, `7624855` B; QC 2026-11-20, `qc/audits/m3_round7_events_audit.json`): A, B ACCEPTED as
    steps (dead time halved, nothing broken); the round's gates FAIL; C, D not shipped (correctly).** L reproduces the hand-back
    exactly (events 739 / 694 / 491, rallies 69 / 53 / 44); crossings .909 / .884 / .778, AC-3.5a, AC-3.0b/c, keys PASS; dev set
    (L, the builder's `dev_eval.py` logic): retention 114/129 = **.884** (round 6 .961), dead-time contacts emitted 19/50 (38),
    in-play true bounces 48/63 (58). Fresh sample (half size, confirming the builder's own FAIL): **hits .700 (21/30) /
    .748 (21/28), bounces 4/9 · 6/9, hitter 18/21 · 20/21**; 17 of the 24 false events are dead time (**all 8 false bounces**);
    the confidence tertiles no longer rank Orlando's hits (6/10, 8/10, 7/10). Blind re-judge of 20 of the builder's verdicts:
    14/16 decided agree, both disagreements QC stricter — the builder's own sample is a fair instrument. New referee
    `pub_score.py` (the score overlay changes when a rally ends; QC-checked at 8 changes): Daytona end matched .805, one rally
    per point .697 (4 points missed, 6 split), **0.56 events per point in the 3 s of dead time right after it** (round 6 .90);
    women .432 / .657 / .73. `pub_rallies.py`'s serve-from-behind is now partly by construction (`rally.serve_line_m` = the
    probe's 0.5 m): kept as a report, no longer a gate. Timelines: the two overlays the builder found are real; QC's round-6
    overlay scan ended ~2 s early — 8 overlay ends corrected (F-v2-38 follow-up).
  - **Answers (Questions 14–18):** 14 → **neither trade: both gates stay** (retention ≥ 0.95, dead time emits nothing). The
    trade-off comes from deciding rally boundaries contact by contact; round 8 decides them per point (one change point between
    two serves), where a rule that ends a point no longer removes the true shots before it. 15 → players' motion is allowed
    as evidence **on going on past a contact, never against the contact itself**: a walk-off after contact c prices the
    continuation after c, so the winner stays the rally's last event and what follows is dead. 16 → **bounce precision stays
    0.90**: every false bounce of QC's sample is dead time, the in-play bounces judged were right (10/10); the gate falls with
    the dead time. 17 → depth stays evidence in M3; the per-camera λ ≈ 0.8 on Daytona is logged as F-v2-44 and checked at M5
    (3-D metrics) with a label-free probe QC will write then (net tape 0.914 m at the posts / 0.864 m at the centre reprojected
    by the calibration). Not in round 8 (one hypothesis per round). 18 → **not shipped, AC-3.1 stays 0.89**: −4 false hits for
    −2 true hits, −1 true bounce and one simulator rally lost is no gain.
- **Round 8 — one point, one rally (SPEC §5.6 v2.12).** Offline, with hindsight: the match is cut into points first, the
  contacts are typed inside them second.
  - **A — point segmentation** (`events/point*.py`, before the decoder): find the serves (formation from `players.parquet` +
    the server's paddle contact behind his baseline; when the contact is unseen, the formation's break); between two serves
    there is **exactly one rally and one end** — choose the end as a single change point that best splits play before it from
    dead time after it (rules: alternating sides, the ball crossing, ≤ 1 bounce per side, the bounce's ground point in or out,
    the two-bounce rule; ball liveness in image units; players' motion after the point, Question 15; ball at rest, held). A
    point may also start at the clip start, a jump cut or the end of an insert (edited footage). Nothing between an end and the
    next serve is an event. The resume / pickup / clock machinery of round 7 goes.
  - **B — typing inside the point** with the existing decoder, restricted to [serve, end]; the receiver is known from the
    formation, so **the return is hit by the receiver** and the serve by the server (F-v2-43: J7O40 and the builder's OR035 are
    serve returns typed to the receiver's partner in front of him). Inside a point the alternation is strict (one hit per side
    between crossings, at most one bounce per side): a floor contact typed hit next to the true hit of the same side (J7O03,
    J7O19, J7D03, J7D42 — the second error class after dead time) breaks it and is retyped.
  - **Gates (QC verification sampling, full size, dead-time events false):** hit precision ≥ 0.85, bounce precision ≥ 0.90,
    hitter ≥ 0.90, recall (miss-check windows) ≥ 0.85 on Orlando and Daytona; **`pub_score.py` Daytona: end matched ≥ 0.85, one
    rally per point ≥ 0.80, ≤ 0.10 events per point in its dead 3 s** (women reported); crossings ≥ 0.85 / 0.85 / 0.53; no event
    outside a rally; retention pooled ≥ 0.95 and dead-time contacts emitted ≤ 5 of the 67 audited (rounds 3–7); AC-3.0b/c, 3.1
    (0.89), 3.1b (0.85), 3.5a; players byte-identical; runtime; budgets (`keys.py`: `events/{rally,point}*.py` ≤ 520 lines,
    `rally:` ≤ 8 keys). `pub_rallies.py` reported. M3 closes when these hold; then the owner's 10-minute calibration check.
  - The score overlay is a referee for QC only: **the product never reads it** (club footage has none), and no threshold may be
    tuned to one clip's overlay — the evidence shows Orlando too (own sample, `pub_rallies.py`).
  - **Verdict round 8 (`dbf2353` A, `fa79230` B; QC 2026-11-21, `qc/audits/m3_round8_events_audit.json`): A, B ACCEPTED as
    steps; the round's gates FAIL — M3 does not close.** L reproduces the hand-back exactly (rallies 62 / 55 / 53); crossings
    .932 / .855 / .714, AC-3.5a, keys PASS; **`pub_score` Daytona PASS (.951 / .818 / .05 per point)**; women .432 / .400 / .08.
    Dev set (rounds 3–7): retention 142/171 = **.830** (round 7 .912), dead-time contacts emitted 22/68 (37), true bounces
    51/73. Fresh sample (half size): **hits .667 (20/30) / .900 (27/30), bounces 9/10 · 5/8, hitter 19/20 · 25/27**; 12 of the
    17 false events are dead time — the rally's last event 5, inside a long rally 5, first or second 2. **In play the events
    are right**: with dead-time events left out, hits 20/24 · 27/28 and bounces 9/9 · 5/5. Pooled with the builder's own sample
    (blind agreement 19/20): hits .70 / .83, bounces .79 / .74. Recall (builder's windows) .816 / .805: 12 of Daytona's 16
    misses have no contact candidate. Daytona's eligible hit pool at ≥ 60 frames from every audit was 31 — the exclusion is cut
    to 15 frames (QC_PROTOCOL 3d). E11 re-judged false (pre-serve dribble; builder Question 20).
  - **Answers (Questions 19–25), 2026-11-21:** 19 → **yes, once per point**: in a setup group that has no rally, a rally may
    start without a found serve at the first contact that opens a legal exchange (the serve's bounce on the receiving side,
    the return, or two alternating crossings), one unit; never a second rally in a group, never outside a group. The retention
    gate stays (0.95): the points lost whole are 39 of the 51 lost true events. 20 → E11 false + `dead_time` (QC context check
    agrees). 21 → keep the SPEC value; no factor chosen on one clip's overlay; women stay reported. 22 → as is (derived, not
    tuned); list them in `events/point.py`'s docstring with what each derives from; no new keys. 23 → **yes**: the 2-D hitter
    stays for the serve and the return in M3 (hitter passes, .95 / .93 on QC's sample); roles are M4's shot model.
    24 → **yes, wanted**: when the players' relaxed cue fires after a shot from the third on, **ending there is free** — it
    prices the end, not the contact (Q15); 5 of QC's 12 dead-time false events are a rally's last event. 25 → both, in that
    order (round 9 A then B), and **round 9 is M3's last round** (DECISIONS D22).
- **Round 9 — M3's last round: every point gets one rally, every contact a candidate (DECISIONS D22).**
  - **A — the point's boundaries** (decoder): Question 19's start without a found serve (once per setup group) and Question
    24's free end when the players relax; a decoded rally that spans two setup groups is split at the second group's serve.
  - **B — the contact layer's recall** (`events/contact*.py`): a second candidate where a bounce and a hit fall 2–5 frames
    apart (the path turns twice: down–up, then away), and paddle candidates for far-side dinks at the net (the 12 of 16 window
    misses with no candidate). Measured on the miss-check windows (fresh seed) and AC-3.1 / 3.1b.
  - **M3 closes (D22) when these hold** (QC verification sampling, full size; Orlando + Daytona; women reported): recall
    (miss-check windows) ≥ 0.85; **in-play precision** (true / (true + false events that are not dead time)) hits ≥ 0.85,
    bounces ≥ 0.90; hitter ≥ 0.90; retention pooled ≥ 0.95 (rounds 3–8 audits); `pub_score` Daytona; crossings; no event
    outside a rally; AC-3.0b/c, 3.1 (0.89), 3.1b (0.85), 3.5a; players byte-identical; runtime; budgets. **Carried to M4's exit
    gates, reported every round from now and never worse than round 9:** precision with dead-time events false (hits ≥ 0.85,
    bounces ≥ 0.90) and dead-time contacts emitted ≤ 5 of the audited ones — M4's faults (out, net, second bounce, kitchen
    volley) and its score model end the rallies. If the M3 gates still miss after round 9, round 10 trains the contact scorer
    on the verified corpus (D22); then M3 closes and any gate still short is carried to M4's exit gates the same way.
  - **Verdict round 9 (`a8d707b` A, `56224b6` B; QC 2026-11-21): A, B ACCEPTED; the D22 closing gates FAIL → round 10 (D22).**
    L reproduces the hand-back exactly (hits / bounces / rallies 325/229/65, 350/220/56, 195/100/53); crossings .932 / .889 /
    .733, `pub_score` Daytona PASS (.927 / .818 / .07), women .405 / .400 / .14; budgets at their caps (ball + event + contact
    1,500, decoder 520); dev retention **188/217 = .866** (round 8 .830; gate .95), dead-time contacts 33/81. Builder's full-size
    sample (`docs/M3_ROUND9_AUDIT.jsonl`, 280 items, seeds recorded): recall **.803 / .687**, in-play hits **.853 / .804**,
    in-play bounces .938 / 1.000, hitter .978 / .911; with dead time false hits .768 / .750, bounces .791 / .901 (AC-4.5 baseline).
    **QC accepts the builder's sample as the round's measurement:** blind re-judge of 24 of its items, 19/20 decided agree (the
    one difference: QC on a 5-frame strip, the builder on consecutive frames — a second hop after the point, builder stricter);
    over rounds 7–9 the builder-as-judge agreement is 52/56 and in 3 of the 4 differences QC was the stricter. Where the rounds
    stand: in play the decoder is near target; what is left is (1) which candidate the decoder keeps — 25 of the 29 lost audit
    hits have a paddle candidate within 3 frames (17 outside a decoded rally, 8 inside) — and (2) contacts with no candidate
    (Orlando 9 of 15 window misses). Hand-tuned rules have reached their budgets; each one now trades one error for another.
- **Round 10 — M3's last round: a learned contact scorer on the verified corpus (DECISIONS D22, D23).**
  - **A — the scorer** (`events/scorer*.py` + `tools/train_contact_scorer.py`): for every contact candidate, two calibrated
    probabilities from the evidence the pipeline already computes (`contacts.parquet` evidence, pose, formation and the
    players' motion): **contact type** (paddle / floor / none) and **in play** (vs dead time). Labels: the verified corpus —
    QC audits rounds 3–9, the builder's judged samples and miss-check windows of rounds 7–9 — matched to candidates within
    ±3 frames; unclear verdicts left out. Model: logistic regression or shallow trees, CPU; training may use a dev-only
    library, the product loads plain coefficients / thresholds (JSON in the package, ≤ 200 kB) with numpy; seed recorded,
    training reproducible on L. The decoder's emission costs become −log of these probabilities; its rules (alternation,
    crossings, bounces per side, one rally per point) stay. Hand-tuned emission rules that the scorer replaces are removed.
  - **Honest evaluation — leave one clip out (no exception):** every gate number on a clip comes from a model **not trained on
    that clip**: Orlando is run with the model trained on Daytona's corpus and vice versa; women is never in training (reported
    with the Orlando+Daytona model). Dev retention and dead-time counts are LOCO too. The product ships the model trained on both
    roster clips; its numbers on those clips are reported but are not gates. QC's fresh sample is drawn on the LOCO runs.
  - **M3 closes after round 10 (D22, D23)** on the LOCO numbers QC measures, whatever they are: recall, in-play precision,
    hitter, retention, `pub_score` Daytona, crossings, AC-3.0b/c, 3.1 (0.89), 3.1b (0.85), 3.5a, players byte-identical,
    runtime, budgets. **A gate still short becomes an M4 exit gate (AC-4.6), unchanged in value and never worse than round 10.**
    Then the owner's 10-minute calibration check (`pba label --mode verify`) — the only manual step of M3.
  - Budgets (`keys.py`): scorer code ≤ 250 lines (counted apart), `scorer:` ≤ 4 keys; ball + event + contact and decoder caps
    unchanged — the scorer must pay for itself by removing rules.
  - **Verdict round 10 (`ceef487`, `9a07a5f`; QC 2026-11-21, `qc/audits/m3_round10_events_audit.json`): ACCEPTED. M3 CLOSES
    (DECISIONS D23).** QC paths untouched. L re-ran the three clips with the committed LOCO models: events, rallies and every
    probe identical to the hand-back (rallies 63 / 52 / 36; dev retention 173/217, dead-time contacts 22/81, other false 13/52).
    **Training reproduces on L:** the L-trained models differ in float bits only (input-hash CSV formatting), and their decodes
    are event-for-event identical to the committed models'. Blind re-judge of 24 builder items: **24/24 agree** → the builder's
    full-size sample is the measurement (rounds 7–10: 76/80). Stage runtime re-measured on L, idle: 116.7 / 117.7 / 70.0 s →
    **PASS** (the hand-back's 146.4 s women run was a loaded machine; idle W runs were 70–74 s).
    **M3 closing numbers (LOCO; Orlando / Daytona):** in-play hit precision **.986 / .858**, in-play bounce precision
    **1.000 / .900**, `pub_score` Daytona .902 / .818 / .02, crossings .946 / .881 / .727, AC-3.0b/c, 3.1, 3.5a, players
    byte-identical, budgets — PASS. **Short, carried to M4 as AC-4.6 at the same values, never worse than these:** recall
    .766 / .778 (≥ .85), hitter Daytona .887 (≥ .90), retention .797 (≥ .95), AC-3.1b simulator hit recall .901 / .765
    (≥ .92 / .80; `test_m3.py` keeps these as floors, `test_m4.py::test_ac_4_6_sim_hit_recall` holds the gate). **AC-4.5
    baseline (dead time false):** hits .965 / .818, bounces .952 / .849, dead-time contacts 22/81. "Never worse" (AC-4.5,
    AC-4.6) is judged on paired dev-set counts strictly, and on sample estimates only when the new estimate's 95 % upper bound
    falls below the old point estimate (Daytona bounces .849, upper .947 vs .901: not worse). Owner's calibration check
    (`pba label --mode verify`, 20 verdicts, ~10 min) confirms QC's judging; it does not reopen M3.
  - **Answers (Questions 26–32), 2026-11-21:** 26 → AC-3.1b's gate moves to AC-4.6 unchanged; simulator truth may join the
    corpus as its own domain from scenarios or seeds other than the gated `end_change_match` streams (the gate's data stays
    out). 27 → **favour retention**: M4's rules (out, net, second bounce, kitchen) and score end rallies, and AC-4.5 guards
    dead time (never worse than 22/81). 28 → **yes**: the few transition constants (missed contact, rally start, rally end)
    are fitted by maximum likelihood on the corpus, LOCO, stored in the model JSON with the scorer and part of the same learned
    component — not a separate gate; no hand retuning. 29 → as is (caps define the features), **plus** the model records the
    config values that shape its features (`rally.lost_ball_s`, `ball.max_gap_s`, … every one the feature code reads) and
    refuses to load when they differ. 30 → (a) Orlando 48504: QC's two verdicts disagree and a −3…+2 s strip does not settle
    it → **unclear, both withdrawn** (J7O44, K8O18); (b) Daytona 10241 is **dead time** (QC re-judged; `qc_dead_time` on
    J7D03), and `rejudged()` must key by item id, never by clip and frame; (c) yes; (d) yes, in play — the four now carry
    `dead_time: false`. 31 → from M4: a sample excludes ±15 frames of QC audit events only (the dev set the builder iterates
    on); earlier builder sample items may be drawn again (LOCO keeps them held out), and a clip with fewer than 30 windows
    reports its n. QC's milestone sample follows the same rule. 32 → yes, inside Question 28's fit: a prior correction for the
    corpus's selection (80 % in play, drawn from earlier decoders' outputs), estimated LOCO.
- **M3 CLOSED 2026-11-21 (D23).** `qc/CURRENT_MILESTONE` = 4.
  - Audio onsets were tried as an independent hit clock (2026-11-12): no correlation with the path breaks on these edited clips.
- AC-3.6 [OWN] audio aid (optional, D7): if implemented, hit timing from audio onsets improves hit F1 on D-OWN-GT; if not, report why.

## M4 — Rallies, shots, rules, score
- AC-4.1 `tests/acceptance/test_score.py` (rule cases from RULES_DIGEST §4 incl. the v2 additions: replay, first server on the right after a side out, configurable game_to/win_by): 100 % pass.
- AC-4.2 D-SYN: rally count exact; rally winner correct ≥ 95 %; shot idx correct ≥ 95 %; shot type accuracy ≥ 85 % (macro over types present); two-bounce faults detected ≥ 90 %; `uncertain` line calls count as in.
- AC-4.3 Score reconstruction on D-SYN full games: final score exact for ≥ 90 % of games; parity check flags injected position errors; first server auto-detected.
- AC-4.4 [OWN] rally count within ±5 % of D-OWN-GT; winner team correct ≥ 85 %; every rally has a clip; score mismatches are flagged in review (not silently fixed).
- **AC-4.5 [D-PUB] the rally's boundaries (carried from M3 by DECISIONS D22):** QC verification sampling with dead-time events false — hit precision ≥ 0.85, bounce precision ≥ 0.90 on Orlando and Daytona; dead-time contacts emitted ≤ 5 of the audited ones; `pub_score.py` Daytona gate holds; women reported. Measured every M3/M4 round, never worse than M3 round 9.
- **AC-4.6 [D-PUB] the contact layer's shortfalls (carried from M3 by DECISIONS D23):** every M3 round-10 gate QC measured short (recall ≥ 0.85, in-play hit precision ≥ 0.85, in-play bounce precision ≥ 0.90, hitter ≥ 0.90, retention ≥ 0.95, as recorded in the round-10 verdict) is an M4 exit gate at its M3 value, measured leave-one-clip-out every M4 round, never worse than M3 round 10.
- **M4 round 1 (2026-11-21) — two parts, two commits, each measured on its own.**
  - **A — the decoder learns its transitions** (Questions 28, 32; AC-4.6): fit the missed-contact, rally-start and rally-end
    costs and the corpus-prior correction by maximum likelihood on the verified corpus, LOCO, stored in the model JSON with
    the scorer; the model records its feature-shaping config (Question 29); corpus fixes of Question 30 applied. Measured:
    retention LOCO (target .95, never below .797), dead-time contacts (never above 22/81), recall windows, AC-4.6 simulator
    recall.
  - **B — the point's outcome and the score** (AC-4.1–4.3, SPEC §5.7): every decoded rally gets its end reason (out, net,
    second bounce, kitchen volley, service fault, unknown) from the events and the court geometry, the winning team, the
    serve rotation and the reconstructed score with parity flags; `uncertain` line calls count as in. Gates on D-SYN: the
    eight failing AC-4.2/4.3/NVZ tests of `test_m4.py` (QC preview 2026-11-21: rally count 41/43, winner 38/43, shot idx .807,
    shot type 0.0, two-bounce faults 0.0, final score, parity, NVZ .889) — shot type may stay short this round and is
    reported. On D-PUB QC referees the winner per point from the score overlay (fixture states added by QC before the
    verdict; the product never reads the overlay).
  - **Verdict round 1 (`2287211` A, `09a68dc` B, `16f636a`; QC 2026-11-23, `qc/audits/m4_round1_events_audit.json`): A, B
    ACCEPTED as steps; the M4 gates FAIL → round 2 (DECISIONS D24).** QC paths untouched; ruff clean; budgets in (decoder
    518 / 520, scorer 154 / 250, ball + event 1,500 / 1,500; new: outcome 316 / 450, `rules:` 3 / 4). L re-ran the three clips with
    the committed LOCO models: rallies 64 / 52 / 38, events, end reasons, score, parity and flags **identical to the hand-back**;
    dev set 172/216, dead-time contacts 22/81, other false 13/52; players byte-identical; crossings .946 / .881 / .750.
    **Blind re-judge of 24 builder items: 23/23 decided agree, hitter 16/16** → the builder's sample is the measurement
    (rounds 7 – M4 r1: 99/103). Acceptance on L: `test_m4.py` + `test_score.py` + AC-3.1b: 83 passed, 11 failed — the hand-back's 11 (8 M4 gates, AC-4.6 ×2, AC-3.1b clean at the old .90 floor; with the re-based .89 floor of Answer 34 it passes, .894); unit 505 passed, 1 failed on
    pandas 3.0.5 (F-v2-54: a test reads `is None` where pandas 3 gives NaN — the builder fixes the test).

    | | Orlando | Daytona | Gate | Round 10 | Reading |
    |---|---|---|---|---|---|
    | In-play hit precision | .917 [.819, .964] | .933 [.841, .974] | .85 | .986 / .858 | PASS; Orlando not worse (paired, below) |
    | In-play bounce precision | 1.000 | **.850** [.632, .949] | .90 | 1.000 / .900 | Daytona short (not worse: upper .949) |
    | Hitter | .964 | .928 | .90 | .985 / .887 | **PASS** (Daytona's AC-4.6 shortfall closed) |
    | Recall (windows) | **.831** | **.812** | .85 | .766 / .778 | short, better |
    | Hits / bounces, dead time false (AC-4.5) | .917 / .950 | .933 / **.802** | .85 / .90 | .965 / .952, .818 / .849 | Daytona bounces short, not worse |
    | Retention (dev) | **172/216** | | .95 | 172/216 on the fixed corpus | short, equal (paired: G533 gained, K8O40 lost) |
    | Dead-time contacts emitted | **22/81** | | ≤ 5 | 22/81 | short, equal |
    | AC-4.6 simulator hit recall | **.894 / .761** | | .92 / .80 | .901 / .765 | short; floor re-based (Answer 34) |
    | `pub_score` Daytona | | .902 / .818 / .02 | .85 / .80 / .10 | same | PASS |
    | Winner per point, Daytona overlay (new, AC-4.4) | | **24/41 = .585** (rally found: 24/35) | .85 at close | 14/41 | reported |
    | Server per point, Daytona overlay (new) | | 20/26 = .769 | reported | 15/21 | reported |

    **Never worse — paired first:** Orlando's in-play hits read worse by the sample rule (upper .964 < .986), but 79 of the 80
    sampled Orlando events and all 5 false hits (3 net-tape balls credited to the far player, 2 balls in free flight) are emitted
    identically by round 10's LOCO run (Daytona 80/80 and all 7 false events): the difference is the sample's, not the build's
    (QC_PROTOCOL 3d amended). **D-SYN (`test_m4.py`, gated seeds measured, not iterated on):** AC-4.1 82/82 PASS; rally count
    42/43, winner 33/43 (QC's preview "38/43" was the test's matched-rally count, not winners — the builder's 24 → 33 stands), shot idx .885, two-bounce
    faults 7/18, kitchen faults 7/9, parity 4/4 flagged with 2/12 false alarms, final scores 10–8, 8–1, 9–8 (true 11–9, 11–1,
    11–9), shot type .222 (only serve and return built; allowed this round) — FAIL, all bound by the decoder's rally recall on
    the simulator (one-shot serve faults missed, P(play) .30–.35). **D-PUB outcome (reported):** kitchen faults 5 / 12 / 2 per clip,
    and on Daytona 6 of the 12 decide the wrong winner — a coin flip; end reason `unknown` with the next serve deciding: 14 of 18
    right. women is rally scoring to 21 (the overlay) but was run as side-out to 11: its score is not meaningful (Answer 35).
  - **Answers (Questions 33–36), 2026-11-23:**
    - **33 → (b), as round 2 A**, with (c) as the fallback: simulator truth joins the fit as a second domain. Seeds ≥ 1000 for
      every scenario generator (every seed a test in `tests/acceptance/**` uses is < 1000; the model JSON lists the scenarios
      and seeds, QC checks). **One model at inference with no domain input:** a per-domain prior or offset may exist in the fit
      only; the product uses the D-PUB term everywhere, the simulator included. The fitted transition constants replace round
      10's only if every guard holds — D-PUB (LOCO as now: the clip held out, the simulator domain in both models): paired
      retention ≥ 172/216, dead-time contacts ≤ 22/81, `pub_score` Daytona gate with one per point ≥ .80; D-SYN: rally count no
      worse than 42/43, AC-4.6 floors — otherwise round 10's constants stay and the fit stays recorded.
    - **34 → (a): the corrected-label heads stay; AC-4.6's simulator floor is re-based once to round 1, .894 / .761
      (`test_m3.py` floor .89 / .76); the gate stays .92 / .80.** A 0.007 drop that comes from QC's own label fix (Question 30) is
      not a regression of the build, and heads trained on labels QC knows are wrong do not ship. L confirms the cause: round 10's heads in this round's code give .908 / .765 (266 / 224 of 293 hits; B's serve-keep rule adds 2), the refit heads .894 / .761 (262 / 223) — the 4 + 1 hits are the heads', from the corrected labels.
      **The score may infer a point it did not decode — from the serve sequence only:** a point needs a serve; the next serve
      shows who won it (side-out: same server = point, partner = second server, the other team = side out; rally scoring: the
      winner serves). A point is inferred only where the decoded ends and the servers together require it, as a rally row
      flagged `inferred` (end reason `unknown`, winner from the serve after it). **Court positions never add or remove a point;
      they only set `parity_ok`** — so an injected position error stays a parity flag, never a score change. Where the sequence
      cannot settle it: `score_mismatch`, no guess.
    - **35 → (a), and the overlay states are in.** `qc/fixtures/pub/pirates-{daytona,women}_score.json` now carry the state
      after every change (score, Daytona's server and server number; names ↔ roster ids by eye: A1 MARK, A2 ERIC, B1 JACOB, B2
      JONATHAN); every transition is a legal one under its scoring. `pub_score.py` reports winner and server per point (control
      41/41, flipped 0/41). Kitchen faults from **pose ankles only** (SPEC 5.7) over `rules.nvz_momentum_s`; without both ankles
      of the hitter in that window the shot is `unknown`; `unknown` never decides a winner — the next serve does. women is
      **rally scoring to 21** (every rally scores; the game ends 20–21): its runs pass `score: {scoring: rally, game_to: 21, win_by: 1}` from round 2;
      women stays reported.
    - **36 → approved, narrowly:** the model names its drill-exempt config fields (`rally.points` only); any other mismatch is
      refused; `run.json` records the exemption; drills get no score (`16f636a`). No drills model.
- **Round 2 (2026-11-23) — the score follows the serves, the simulator teaches the scorer (DECISIONS D24). Two parts, two commits, each
  measured on its own (P3), every number before / after on the simulator and on D-PUB.**
  - **A — simulator truth as a second domain** (Answer 33): heads and the transition fit trained on the verified D-PUB
    corpus (now with the M4 round-1 sample) **plus** simulator candidates labelled from truth (paddle / floor / none, in play),
    seeds ≥ 1000, every scenario generator allowed; one model at inference, no domain input. Measured: AC-4.6 simulator recall
    (gate .92 / .80, floor .894 / .761), the D-SYN rally count and the serve-fault rallies recovered, and every D-PUB guard of
    Answer 33 (LOCO), plus the full builder sample (QC_PROTOCOL 3d) on the final models.
  - **B — the score from the serve sequence; kitchen faults from ankles** (Answers 34, 35): points from serves, winners
    reconciled by the next serve, `inferred` points where the sequence requires them, positions → parity only; kitchen
    volley from pose ankles, else `unknown`; women run as rally scoring to 21. Measured: AC-4.2 / 4.3 / kitchen tests of
    `test_m4.py`; on D-PUB the Daytona winner and server per point (`pub_score.py`), the kitchen faults per clip, `score_mismatch`
    and `parity_ok` counts.
  - **Guards (any breach returns the part):** AC-4.1 100 %; AC-4.5 / AC-4.6 never worse (QC_PROTOCOL 3d, paired first);
    `pub_score` Daytona gate; players byte-identical; budgets (outcome ≤ 450 lines, `rules:` ≤ 4; decoder, scorer, ball +
    event unchanged); runtime women ≤ 132 s idle.
  - **Round 3 (announced, D24): shot types (AC-4.2 ≥ .85 macro) and what round 2 leaves; then M4 closes** — D-SYN gates must
    pass (else P5 report to the owner); D-PUB shortfalls (AC-4.4 Daytona overlay: winner ≥ .85, decoded points within ±5 % of
    the overlay's, every mismatch flagged; AC-4.5; AC-4.6) carry to M5 at the same values, never worse.
  - **Verdict round 2 (`4c0101e` A, `cc9ec2f` B; QC 2026-11-24, `qc/audits/m4_round2_events_audit.json`): A and B
    ACCEPTED; AC-4.6 simulator recall and AC-4.2 shot idx PASS; the other D-SYN gates FAIL → round 3, M4's last (D24).**
    QC paths untouched; ruff clean; budgets in (decoder 518 / 520, scorer 160 / 250, outcome 402 / 450, ball + event
    1,500 / 1,500; `pose:` 6 / 6). L re-ran the three clips with the committed LOCO models (women rally scoring to 21):
    rallies 63 (2 inferred) / 52 (1) / 35, kitchen faults 3 / 1 / 0, `score_mismatch` 52 / 46 / 30, parity, scores and dev
    set (173/216, 22/81, 13/52) **identical to the hand-back**; players byte-identical; crossings .933 / .869 / .727; Daytona
    `pub_score` .878 / .879 / .05 PASS, winner per point 21/41, server 15/22. **Blind re-judge: 20/23 decided agree (.870 ≥ .85;
    two of the three differences were QC's — a return of serve read as a feed, a contact ≥ 5 frames off the event), hitter
    14/15** → the builder's sample stands (rounds 7 – M4 r2: 119/126); the three dead-time bounces the builder calls new are
    dead on QC's strips too. Acceptance on L: `test_m4.py` + `test_score.py` + AC-3.1b: 88 passed, 7 failed — the hand-back's 6 (winner: 40 of 43 paired, shot type .222, two-bounce 14/18, finals 0/3, parity false alarms 2/12, kitchen 7/9) and QC's new kitchen test; unit 513 passed on pandas 3.0.5 (F-v2-54 closed).
    **Never worse (Question 40):** Orlando's AC-4.5 bounce reading (.810, upper .925 < .952) is worse by the sample rule, and
    the pairing leaves OR42P071 new. QC then judged **every bounce that changed between round 1 and round 2** on the roster
    clips, blind to the set (45; QC_PROTOCOL 3d "difference audit"): Orlando 16 added (13 play, 2 dead, 1 unclear), 12
    removed (9 play, 2 dead, 1 unclear) — dead-time bounces unchanged, the breach is the sample's; **Daytona 10 added (7 play,
    3 dead), 7 removed (all play) — 3 more dead-time bounces, each within 2 s after a score change (F-v2-56)**, while Daytona's
    sample is not worse by the rule and the dev set stays 22/81. Every other AC-4.5 / AC-4.6 reading is not worse.
    **Kitchen with ankles (QC, new):** the simulator's harness gave the kitchen rule no ankles. QC added
    `S.nvz_faults_pose()` (seed 17, pose in the stream, 15 true faults 0.48–1.08 m inside) and
    `test_nvz_faults_called_with_pose` (faults called ≥ .85, false ≤ .05; control: the scene's own feet, asserted): **0/15
    called, 0/126 false** — with ankles in the stream the rule never fires (seed 7 with pose: 9/9 `unknown`).
  - **Answers (Questions 37–40), 2026-11-24:**
    - **37 → (b).** Where a serve was not decoded, the serving player may be named from the serve formation (the player of
      the serving team behind the baseline at the setup before the rally's first contact), flagged `server_from_position`.
      It names a server; it never adds or removes a point, and a seen serve always wins over it. `parity_ok` is still
      judged against the score (a server named from positions does not make parity true). Answer 34's line stands for
      points: positions never make one.
    - **38 → (a)**, seen at least once: a fault needs an ankle seen inside; a step after the seen part is not called; no
      wider pose window (Question 8's cost cap stands). Each kitchen-candidate shot records the seen share of the window in
      its attrs (`nvz_seen_frac`).
    - **39 → (a)**, as shipped: the brief's "`unknown` never decides a winner" is the kitchen shot without ankles. A ball
      that lands in with no return is an end the ball shows; it stands, flagged, when the next serve contradicts both
      winners.
    - **40 → (b): A stands.** The difference audit clears Orlando; Daytona's +3 dead-time bounces after points are a
      finding (F-v2-56) that round 3 must not grow, not a return: A closed both AC-4.6 simulator gates and shot idx, and its
      in-play bounces are +4 net on the same audit. (QC's own slip: the round-1 audit file had not been committed — `*.json`
      is ignored — both audits are now force-added.)
- **Round 3 (2026-11-24) — M4's last round (DECISIONS D24): shot types (A), the simulator's point accounting (B).** Two parts, two
  commits, each measured on its own; every number before / after on the simulator and on D-PUB.
  - **A — shot types (AC-4.2 macro ≥ .85 over the types present, `test_ac_4_2_shot_type_macro`).** Every shot after
    serve and return gets its SPEC type from the events, the ball's flight and the court geometry; types the evidence
    cannot tell are `unknown` and count against the macro. A moves no contact, event or rally (tables of events and rallies
    byte-identical before / after). D-PUB: the type mix per clip reported.
  - **B — the simulator's point accounting** (what round 2 leaves), traced per case (`sim-diagnose`), each fix measured:
    the two serve-end rallies still missed and seed 201's early game end (AC-4.2 winner with all 43 paired, AC-4.3 finals);
    two-bounce faults (14/18); parity false alarms (2/12 → ≤ .10); Answer 37 (b); the kitchen rule with ankles
    (`test_nvz_faults_called_with_pose`, 0/15) and `test_nvz_faults_reported` (7/9). Measured on D-PUB: Daytona winner and
    server per point (`pub_score.py`; round 2 21/41, 15/22; A had 25/41), kitchen faults per clip.
  - **Guards (any breach returns the part):** as round 2; AC-4.5 / AC-4.6 never worse (paired first, then QC's difference
    audit); no net dead-time event added on the roster clips; budgets unchanged (decoder 520, outcome 450; a cap that blocks a fix is argued in
    › Questions with evidence, never exceeded).
  - **After round 3 M4 closes (D24):** D-SYN gates (AC-4.1–4.3, both kitchen tests) must pass — one that does not is
    reported to the owner with its root cause (P5), no round 4; D-PUB shortfalls (AC-4.4 Daytona overlay winner ≥ .85, AC-4.5
    incl. F-v2-56, AC-4.6 recall and retention) carry to M5 at the same values, never worse. QC draws its own full sample
    at the close.
  - **Verdict round 3 (`7356e82` A, `166f8ad` B; QC 2026-11-25, `qc/audits/m4_round3_events_audit.json`): A and B
    ACCEPTED; shot types (.908) and the kitchen rule with ankles (13/15, 0 false) PASS; five D-SYN gates stay short →
    M4 CLOSED with them carried to M5 round 1 (DECISIONS D25).** QC paths untouched; ruff clean; budgets in. L re-ran the
    three clips with the committed LOCO models: events, contacts, rallies and players **identical to round 2** (women:
    two rallies gain `server_from_position`, B1), shot types and kitchen faults 3 / 1 / 0 as handed back; dev set 173/216,
    22/81, 13/52; Daytona `pub_score` .878 / .879 / .05 PASS, winner 21/41, server 15/22. **Blind re-judge 22/24 decided agree
    (.917), hitter 16/17** → the builder's sample stands (rounds 7 – M4 r3: 141/150); one of the two differences was QC's
    (OR43P078, a dink into the net tape, F-v2-51). Acceptance on L: `test_m4.py` + `test_score.py` + AC-3.1b: 90 passed, 5 failed — exactly the five below; unit 522 passed.
    **Never worse.** Round 3 moves no event, so its sample is a second fresh draw of the build QC accepted in round 2.
    AC-4.5 Daytona bounces (.657 [.439, .824] vs .849) read worse by the sample rule; all 7 errors are emitted by round 2's
    and round 10's builds (paired first: not a regression, the build's standing shortfall). Orlando's in-play hit precision
    (.949) is not an AC-4.6 never-worse item: AC-4.6 holds never-worse only for the gates round 10 measured short, and
    Orlando's was a PASS (.986); its gate (≥ .85) passes. Pooled over M4's three samples it reads about .94 against round
    10's .986 — noted, not a breach. Daytona's hitter (.871) and in-play bounces (.874) read below their gates on this draw
    (round 2: .923, 1.000), on the identical build: they join the D-PUB carry at their two-sample readings.
    **D-SYN at the close (QC's trace agrees with the builder's):** pass — AC-4.1 82/82, shot idx .993, shot types .908,
    kitchen with ankles 13/15, AC-4.6 simulator recall .952 / .826; short — rally winner (40 of 43 paired), two-bounce
    faults 14/18, final scores 0/3 (1–0, 9–1, 10–8 vs 11–9, 11–1, 11–9), parity false alarms 2/12, kitchen without ankles
    8/9. Every cause sits upstream of the outcome stage: serves with no candidate or typed `foreign` (struck behind the
    baseline), a serve fault the decoder does not take (emissions −0.81 / +1.04 against a 2.94 transition), rallies split
    at a setup detected mid-rally, two B1 / B2 identity swaps. Reported to the owner (D24); his direction (2026-11-25):
    finish them in M5 round 1 (D25).
    **D-PUB shot types (reported):** of the shots after the return, 163/180, 218/244 and 65/70 are `unknown`; 122, 146 and
    53 of those have no fitted outgoing flight (`speed_out`) — the contact layer's 3-D fit on real footage (F-v2-36,
    F-v2-58), not the typing rules. It limits every M5 KPI that reads shot types (K5, K8, K10, K12).
  - **Answers (Questions 41–42), 2026-11-25:**
    - **41 → one group budget.** `events/shot_types*.py` joins the ball + event group in `keys.py` and the group's cap
      goes 1,500 → 1,750 (now 1,684). The typing may reuse `reconstruct`'s fits instead of refitting; moving code inside
      the group is free. Guards for that change: shot types identical on the 8 simulator scenes and the 3 clips, stage
      time down (women and the roster clips, before / after on the same PC).
    - **42 → (a), keep the literal rule.** The extension buys 2 Daytona points and breaks two passing gates (kitchen with
      ankles 13 → 12/15, rally count) and Answer 37's line (positions never remove a point). Naming the server
      diagonal to the returner may come back only with those gates held.
- **M4 CLOSED (QC 2026-11-25, DECISIONS D24 / D25).** Passed on D-SYN: AC-4.1; AC-4.2 rally count (by a coincidence the
  carry fixes), shot idx, shot types; AC-4.6 simulator recall; kitchen with ankles. Carried to M5 round 1 as **AC-4.7**
  (below), unchanged in value. Carried to M5's close at the same values, never worse: AC-4.4 on Daytona's overlay
  (winner per point ≥ .85; now 21/41), AC-4.5 (Daytona bounces with dead time false ≥ .90; dead-time contacts ≤ 5 of 81,
  now 22), AC-4.6 (recall ≥ .85, now .775 / .760; retention ≥ .95, now 173/216; Daytona hitter and in-play bounces at
  their two-sample readings .923 / .871 and 1.000 / .874). M4 claims no D-PUB PASS, so QC's own full sample is drawn at
  M5's close, where the carried D-PUB gates are claimed.

## M5 — Metrics
- AC-5.1 Every KPI K1–K24 of SPEC §7 v2 implemented (MVP eight first, hand-back allowed after the eight; **K22 / K23, technique, move to M6 — DECISIONS D27**); `tests/acceptance/test_metrics.py` hand-computed fixtures pass (tolerance 1 %).
- AC-5.2 `metrics.json` validates against `schemas/metrics.schema.json`; every rate exposes numerator & denominator; every rally-based KPI exposes the rally ids behind it (for clip links).
- AC-5.3 D-SYN: K3 kitchen_arrival_s error median ≤ 0.2 s; K18 partner distance error ≤ 0.15 m.
- AC-5.4 [OWN] QC hand-computes the MVP KPIs on 10 rallies of one D-OWN session from the clips: agreement within 10 % (rates) / 0.3 s (times) / 0.3 m (distances).
- **AC-4.7 [D-SYN] M4's point accounting (carried by DECISIONS D25):** `test_m4.py` — `test_ac_4_2_rally_winner` (every true
  rally paired, ≥ .95), `test_ac_4_2_two_bounce_faults` (≥ .90), `test_ac_4_3_final_score_full_games` (≥ 90 % exact),
  `test_ac_4_3_parity_flags_injected_errors` (all injected, false alarms ≤ .10), `test_nvz_faults_reported` (≥ .90) — at
  their M4 values, with every M4 test that passes held. An M5 round 1 exit gate.
- **M5 round 1 (2026-11-25, DECISIONS D25, accepted 2026-11-26) — M4's carry (A) and the first KPIs (B). Two parts, two commits, each measured
  on its own; every number before / after on the simulator and on D-PUB.**
  - **A — serves and rally edges in the contact layer and the decoder (AC-4.7).** Fix the causes the round-3 trace found,
    one at a time, each measured on every `test_m4.py` gate: (a1) a serve struck behind the baseline is a serve, not
    `foreign`; (a2) a serve or its bounce with no candidate; (a3) a serve fault the decoder does not take; (a4) a rally
    split at a setup detected mid-rally. Identity stays frozen (players byte-identical); a gate whose only remaining cause
    is an identity swap is argued in › Questions with the case. The decoder's cap is 560 lines for this (D25). **A0 (its
    own commit, first):** Answer 41's reuse of `reconstruct`'s fits by the shot typing — shot types identical, stage time
    down.
  - **B — the KPIs QC's fixtures cover (AC-5.1 in part, AC-5.2, AC-5.3):** K1, K3, K4, K5, K11, K15, K18, K19, K20 by
    SPEC §7 (`tests/acceptance/test_metrics.py`, 8 failing now), the `metrics.json` schema and rally ids (AC-5.2), and
    `test_m5.py` on the simulator (K3 arrival error median ≤ 0.2 s, K18 partner distance ≤ 0.15 m). A definition SPEC
    leaves open goes to › Questions, never into a fixture. D-PUB: every KPI per clip with its numerator and denominator,
    and the share of rallies / shots each KPI could be computed on (shot types `unknown` count as not computable).
    QC writes hand-computed fixtures for the rest of the MVP eight (K2, K6, K8, K10, K12, serve in-rate, server behind
    the baseline at the return) for round 2.
  - **Guards (any breach returns the part):** AC-4.1 100 %; every `test_m4.py` / AC-4.6 simulator test that passes at
    M4's close; AC-4.5 / AC-4.6 never worse on D-PUB (paired first, then QC's difference audit); no net dead-time event
    added; `pub_score` Daytona gate; players byte-identical; budgets (`keys.py`); runtime women ≤ 132 s idle.
  - **Verdict M5 round 1 (`f56b1e9` A0, `4dba6ca` A, `065a8be` B; QC 2026-11-26, `qc/audits/m5_round1_events_audit.json`):
    A0, A and B ACCEPTED; AC-5.1 (the K1, K3, K4, K5, K11, K15, K18–K20 fixtures), AC-5.2 and AC-5.3 PASS; AC-4.7 stays
    short (four of five) → M5 round 2 (DECISIONS D26).** QC paths untouched; ruff clean; budgets in. L re-ran the three
    clips with the committed LOCO models: rallies and players identical to M4 round 3, Daytona byte-identical, Orlando +1
    hit (138.42 s, a far serve struck behind the baseline — QC: a serve, in play), women one contact retyped; dev set
    173/216, 22/81, 13/52; Daytona `pub_score` .878 / .879 / .05 PASS, winner 21/41, server 15/22. Acceptance on L:
    `test_m4.py` + `test_score.py` + `test_metrics.py` + `test_m5.py` + AC-3.1b: 112 passed, 5 failed — exactly AC-4.7's five; unit 534 passed. **Re-judge (QC_PROTOCOL 3d, two-stage, new):** 20/24 on the first blind draw, every difference with the
    builder stricter (3 of 4 were QC's own on review: dead time read as play); a second blind draw 21/22; pooled 41/46 =
    .891, hitter 33/34 → the builder's sample stands (rounds 7 – M5 r1: 182/196). **Never worse:** paired first, every
    sampled false or dead event is emitted by M4 round 3's build (Orlando's dead bounces .708, all six); Daytona events are
    byte-identical — no breach. Daytona's hitter reads .882 on this draw (third draw: .923, .871, .882) — in the carry.
    **AC-4.7 (simulator):** winner 38 of 41 paired (43 needed), two-bounce 15/18, finals 0/3, parity false 2/12, kitchen
    without ankles 8/9 — FAIL; shot idx 1.000, shot types .912, kitchen with ankles 13/15 and every other M4 pass held.
    Causes, by the builder's trace (QC agrees): 10 of the 16 unpaired true rallies are one-shot serve faults the scorer
    rates out of play (P(play) .15–.72 against .84 in play); a rally split at a setup seen mid-rally (seed 201: finals and
    the 9th kitchen fault); far serves without a candidate (the hinge's final test, below its noise floor); two identity
    swaps. **D-PUB KPIs (reported, `docs/M5_ROUND1_EVIDENCE.md` › B):** K1 and K5 thin on real footage (few serve
    landings; third shots mostly `unknown`, F-v2-58).
  - **Answers (Questions 43–46), 2026-11-26:**
    - **43 → (c): none of the three as measured; a split-guard that costs nothing.** A17 merges two Daytona points across
      a score change (an error the score inherits) and re-emits QC's false K8D47; A14f / A16 add dead-time events or an
      invented point. Round 2 may ship one rule for a4 only if, LOCO on D-PUB, **every** guard holds: no net dead-time
      event (QC's difference audit), dev "other false" ≤ 13/52 and retention ≥ 173/216, `pub_score` Daytona end matched
      ≥ .878 and one per point ≥ .879 (never worse — no merged point). Suggested shape: A17's dead-ball gap **or** a
      decoded end of the previous rally (net / out / two-bounce / fault) before the setup — a real point boundary that
      A17's gap misses, a mid-rally setup does not have.
    - **44 → (b), bounded and flagged.** An unseen serve's rally may start at the ball's first observed flight after the
      formation, never before the last contact candidate, flagged `start_from_flight` (SPEC v2.13, point segmentation). On the roster
      clips it is the gain you measured (Orlando's false hit 349.23 becomes the true serve); women's +1 dead hit is
      reported. It ships under the round's guards, measured on its own.
    - **45 → (c): identity stays frozen; the outcome reads its doubt.** `players.parquet` stays byte-identical. Where the
      two partners' tracks came within 1.0 m of each other since their team's last seen serve, a server read from the
      next serve is `identity_doubt`: it does not overrule a decoded fault (two-bounce, kitchen, out, net) and does not
      set `parity_ok` false; the score keeps the decoded rally's winner. If a gate's only remaining misses after round 2
      are identity swaps (trace per case), QC reports it to the owner with the cases — not a round of identity work in M5.
    - **46 → your readings, written into SPEC v2.13 §7** (`rally_ids` sibling per block; K1 by the shot's outcome — the
      rules own the service court — with landings; K3 `n_never`; K4 / K18 tracked only; K5 known types plus `other`,
      `unknown` counted not mixed; shot 3 by the serving team). **The splits join round 2:** QC's fixtures for K2,
      `K1_serve_in_rate`, `K1_server_back_at_return_rate`, K6, K8 by `attack_height`, K10 with `popup_converted`, K11 by
      zone and by shot type, K12 (v2 unforced) and K5 by `receivers_at_line` are in `tests/acceptance/test_metrics.py`
      (8 new tests, failing now; the shot columns `attack_height`, `popup`, `popup_converted`, `receivers_at_line` are
      SPEC v2.13 §4.2). K11 ships the two marginal splits; the zone × type cross is round 3's if the report needs it.
- **M5 round 2 (2026-11-26, DECISIONS D26, accepted the same day) — AC-4.7 (A), the rest of the MVP eight (B). Two parts, two commits each
  measured on its own; every number before / after on the simulator and on D-PUB.**
  - **A — AC-4.7.** (a3) one-shot serve faults: oversample them in the scorer's simulator domain (seeds ≥ 1000, e.g. a
    scene with a high service-fault rate) and refit, LOCO, with Answer 33's guards; (a4) under Answer 43; Answer 44's
    start; Answer 45's `identity_doubt`. Each measured on every `test_m4.py` gate.
  - **B — the rest of the MVP eight:** the shot columns of SPEC v2.13 §4.2 and the KPIs of QC's 8 new fixtures
    (`test_metrics.py`, 26 tests must pass), `metrics.json` schema-valid. D-PUB: every new KPI per clip with numerator,
    denominator and coverage.
  - **Guards (any breach returns the part):** AC-4.1 100 %; every `test_m4.py` / AC-4.6 / AC-5 test that passes now;
    AC-4.5 / AC-4.6 never worse (paired first, then QC's difference audit); no net dead-time event added on the roster
    clips; `pub_score` Daytona gate and Answer 43's never-worse readings; players byte-identical; budgets (`keys.py`);
    runtime women ≤ 132 s idle.
  - **Round budget (D26):** M5 has rounds 2 and 3. Round 3: real-footage coverage of the KPIs (F-v2-58: the 3-D fit of
    shots after the return) and what round 2 leaves. Then M5 closes: D-SYN gates (AC-4.7, AC-5.1–5.3) pass or are
    reported to the owner with root causes; the D-PUB carry (AC-4.4–4.6) is claimed or carried at the same values; QC
    draws its own full sample; AC-5.4 waits for D-OWN.
  - **Verdict M5 round 2 (`a4a84df` A, `ed63894` B; QC 2026-11-26, `qc/audits/m5_round2_events_audit.json`): A and B
    ACCEPTED; KPI fixtures 26/26 and kitchen without ankles (9/9) PASS; AC-4.7 stays short (four of five) → M5 round 3,
    M5's last (DECISIONS D26, D27).** QC paths untouched; ruff clean; budgets in (outcome 450 / 450 at its cap). L re-ran the
    three clips with the committed LOCO models: **identical to the hand-back** — roster-clip hits and bounces identical to
    round 1 (frame, type, hitter), women +1 hit (335.74 s); rallies 62 / 52 / 35; flags `start_from_flight` 6 / 19 / 18,
    `identity_doubt` 20 / 20 / 6, `inferred` 2 / 1 / 0; players byte-identical; dev set 173/216, 22/81; Daytona `pub_score`
    .878 / .879 / .05 PASS, winner 21/41, server 15/22; women (rally scoring) winner 17/36. Acceptance on L: `test_m4.py` + `test_score.py` + `test_metrics.py` (the builder's 26) + `test_m5.py` + AC-3.1b: 121 passed, 4 failed — exactly AC-4.7's four; unit 551 passed, 1 failed on pandas 3.0.5 (F-v2-64).
    **Re-judge:** 20/24 on the blind draw, hitter 14/14; three differences have the builder stricter, one the builder more
    lenient (OR52P035: QC blind read dead, the builder a ball off the net tape — its first floor contact, defensible on
    review). By QC_PROTOCOL 3d the round-2 sample is therefore **not used as a measurement**; none is needed: the roster
    clips' hits and bounces are those of round 1 (checked on L), so round 1's accepted reading stands for every D-PUB gate
    and QC draws its own full sample at M5's close (D26).
    **AC-4.7 (simulator):** winner 39 of 42 paired (43 needed), two-bounce 16/18, finals 1/3, parity injected 1/4 · false
    1/12 — FAIL; kitchen without ankles **9/9 PASS** (the a4 rule). Every remaining miss is traced (`M5_ROUND2_EVIDENCE` ›
    "AC-4.7 after A"): 9 of the 12 unpaired true rallies are one-shot serve faults (F-v2-60); 9 wrong winners come from
    out / net ends decoded `unknown` with the next serve deciding (F-v2-63, new); parity loses 3 injected flags to Answer
    45's parity clause (Question 47); parity 53.00 and 249.43 are identity swaps only (Answer 45: in the owner's report).
    **D-PUB score:** the doubt fixes three Orlando winners the scoreboard confirms (319.82, 764.83, 774.36) and invents a
    point at 344.83 (F-v2-62: dead time, one formation only; QC reproduced the row).
  - **Answers (Questions 47–50), 2026-11-26:**
    - **47 → (b): drop the parity clause; the score part stays.** The 1.0 m trigger fires whenever partners switch sides
      after a won point (29 of 43 simulator rallies), and of the three injected errors it hid, two reads were right.
      Parity's job is to flag a wrong server for review; a false flag costs a click, a hidden one costs the score. Parity
      reads every team again; `identity_doubt` keeps a decoded fault from being overruled.
    - **48 → (b): one fitted serve-fault constant, nothing else in the decoder moves.** A separate cost for the serve →
      end path (a one-shot serve fault), fitted by maximum likelihood on the simulator domain (seeds ≥ 1000) and the D-PUB
      corpus, LOCO; recorded in the model with the config it was fitted under. It ships only with Answer 33's guards and
      these: no net dead-time event on the roster clips (QC's difference audit — a dribble or a feed must not become a
      one-shot serve), dev dead-time contacts ≤ 22/81, `pub_score` Daytona never worse (.878 / .879), rally count and shot
      idx held on the simulator.
    - **49 → (a), keep it, bounded as shipped** (no new threshold). SPEC v2.14 records that a held ball may sit inside the
      span; K18 / K17's in-rally frames carry it (+1–8 %).
    - **50 → SPEC v2.14 §7:** `popup` from the third shot on (serve and return null); `receivers_at_line` by §3's line zone
      (≤ 2.7336 m, NVZ included); `K1_serve_in_rate` over known outcomes with `n_unknown`; `K8_speedup_win_rate` per shot
      (as shipped). QC's fixtures pass either way; the builder aligns the code.
- **M5 round 3 (2026-11-26, DECISIONS D26, D27) — M5's last round: AC-4.7 (A), the KPIs on real footage and the last
  KPIs (B). Two parts, two commits, each measured on its own; every number before / after on the simulator and on D-PUB.**
  - **A — AC-4.7.** (a) Answer 47; (b) **an inferred point needs its own formation** — a setup of the team that would have
    served it, between the previous rally's end and the next serve's setup (Answer 34's "a point needs a serve"; Orlando
    344.83 has one formation only, F-v2-62); (c) Answer 48's constant; (d) **out / net ends from ground evidence**
    (F-v2-63): after a rally's last hit, the ball's next floor point (a bounce event through the homography) outside the
    lines → `out`; the ball falling back on the hitter's side without crossing the net plane → `net`; otherwise `unknown`
    as now. Each measured on every `test_m4.py` gate with the trace of every remaining miss.
  - **B — real footage and the last KPIs.** (b1) a shot's landing point from its first bounce on the receiving side when
    the 3-D fit has none (SPEC v2.14, `landing_from_bounce`); (b2) shot types from ground evidence where the 3-D fit is
    missing (contact point, landing point, flight time; flagged `typed_2d`), shipped only if, on the simulator with the 3-D
    fits withheld (a test-only config switch), `typed_2d` reaches a macro accuracy ≥ .75 and the normal typing (.912) is
    unchanged; (b3) QC's 5 new fixtures — K7, K9 / K13, K14, K21 (v2, with `spacing_mean`), K24 (rates and side-outs)
    in `tests/acceptance/test_metrics.py` (31 / 31 must pass; K16 / K17 already pass). D-PUB, reported against targets
    (not gates): serve landings ≥ 50 % of decoded serves and typed shots after the return ≥ 50 % on the roster clips.
    B moves no event, rally or player. F-v2-64 (pandas 3: a team-less answer read as the opponent's) is fixed in B.
  - **Guards (any breach returns the part):** AC-4.1 100 %; every `test_m4.py` / AC-4.6 / AC-5 test that passes now;
    AC-4.5 / AC-4.6 never worse (paired first, then QC's difference audit); no net dead-time event added on the roster
    clips; `pub_score` Daytona gate, end matched ≥ .878, one per point ≥ .879, winner per point not below 21/41; players
    byte-identical; budgets (`keys.py`: outcome ≤ 520 lines, `rules:` ≤ 5 for (b) and (d)); runtime women ≤ 132 s idle.
  - **M5 closes after round 3 (D26, D27).** D-SYN: AC-4.7, AC-5.1 (K1–K21, K24; **K22 / K23 are technique and move to M6**,
    which owns pose checks), AC-5.2, AC-5.3 pass, or the owner gets the root causes (no round 4). D-PUB: QC draws its own
    full sample on the final build; the carry (AC-4.4 Daytona overlay winner ≥ .85, AC-4.5, AC-4.6) is claimed or carried
    to the next milestone's close at the same values. AC-5.4 [OWN] waits for D-OWN.

  - **Verdict M5 round 3 (`eb379b9` A, `56d9cae` B, `89596dd`; QC 2026-11-27, `qc/audits/m5_close_events_audit.json`): A and B
    ACCEPTED; AC-5.1 (K1–K21, K24: `test_metrics.py` 32/32), AC-5.2 and AC-5.3 PASS; AC-4.7 FAIL with every miss traced →
    reported to the owner; M5 CLOSED (DECISIONS D28).** QC paths untouched; ruff clean; budgets in (outcome 515 / 520, `rules:`
    4 / 5, decoder 557 / 560, ball + event 1,750 / 1,750). L re-ran the three clips with the committed LOCO models: **identical
    to the hand-back** — hits and bounces identical to round 2 (frame, type, hitter, conf) on all three clips, players
    byte-identical; rallies 60 / 52 / 35 (Orlando's inferred 344.83 and 849.32 gone, 827.98 loses its winner); inferred 0 / 1 / 0;
    parity violations 24 / 26 / 25; finals unchanged; dev set 173/216, 22/81, 13/52; crossings PASS on all three; Daytona
    `pub_score` .878 / .879 / .05 PASS, winner 21/41, server 15/22; women (rally scoring) winner 17/36. The three `metrics.json`
    validate against the schema; every rate has num / den; K1–K24 keys present (K22 / K23 null: M6). Acceptance on L
    (`test_m4.py` + `test_score.py` + `test_metrics.py` + `test_m5.py` + AC-3.1b): 126 passed, 5 failed — exactly the
    hand-back's five (AC-4.7's four and `test_ac_4_2_rally_count_exact`, Answer 55); unit **562 passed on pandas 3.0.5**
    (F-v2-64 closed). The pandas-3 pattern flagged in `events/point.py` (`team is not None`) does not bite: a hit's team comes
    from a players row (no null team on any clip) and a bounce passes `None` explicitly.
    **AC-4.7 (simulator):** winner 39 of 42 paired (43 needed), two-bounce 16/18, finals 1/3, parity injected **4/4** · false
    2/12, rally count 42/43 — FAIL; kitchen without ankles 9/9, shot idx 1.000, shot types .940, every other M4 test held.
    Root causes (the builder's trace, QC agrees; none is in the outcome rules): ten one-shot serve faults the scorer rates
    out of play (P(play) ~.56, F-v2-60) — the rally count, the winner pairing and the side-outs of the finals; out balls the
    picture does not show landing (F-v2-63, nine wrong winners); the candidate layer (six cases); unseen serves (two); two
    identity swaps (parity 53.00, 249.43, already reported).
    **B on real footage (targets, not gates):** serves with a landing point 47/54, 31/32, 10/16 (target 50 % met on the roster
    clips); typed shots after the return .34 / .31 / .26 (target .50 not met: F-v2-58 stays open); `typed_2d` with the fits
    withheld on the simulator .874 / .850 / .811 (bar .75).
  - **QC's own full sample at M5's close (QC_PROTOCOL 3d; seeds 20261127–29, windows 20261131–32):** 60 hits + 20 bounces per
    roster clip, women 30 + 10, conf tertiles, ≥ 15 frames from every QC audit event; 78 items judged on context strips.

    | | Orlando | Daytona | Gate | Reading |
    |---|---|---|---|---|
    | In-play hit precision (AC-4.6) | 51/52 = .981 [.899, .997] | 53/54 = .981 [.902, .997] | .85 | **PASS, claimed** |
    | In-play bounce precision (AC-4.6) | 16/16 = 1.000 [.806, 1] | 17/17 = 1.000 [.816, 1] | .90 | **PASS, claimed** (Daytona's M4 shortfall closed) |
    | Hitter (AC-4.6) | 51/51 = 1.000 [.930, 1] | 46/49 = .939 [.835, .979] | .90 | **PASS, claimed** (Daytona was .882) |
    | Hits, dead time false (AC-4.5) | 51/59 = .864 [.755, .930] | 53/59 = .898 [.795, .953] | .85 | **PASS, claimed** |
    | Bounces, dead time false (AC-4.5) | 16/19 = .842 [.624, .945] | 17/19 = .895 [.686, .971] | .90 | short → carried |
    | Dead-time contacts among the audited (AC-4.5) | 10 | 7 | ≤ 5 | short → carried |
    | Recall, inside windows (AC-4.6; half sample) | 31/36 = .861 [.713, .939] | 34/39 = .872 [.733, .944] | .85 | not claimed (a half sample cannot pass; QC's full-frame strobes may hide contacts) → carried at .775 / .681 |
    | Retention · dev dead-time contacts | 173/216 · 22/81 | | .95 · ≤ 5 | short → carried |
    | Winner per point, Daytona overlay (AC-4.4) | | 21/41 = .512 | .85 | short → carried |

    women (reported): hits in play 20/26 = .769, bounces 7/8, hitter 19/19; 10 outside windows hold no in-play contact. Never
    worse (paired first): the roster clips' hits and bounces are round 1's, event for event, so a difference between this
    sample and round 1's is the sample's, not the build's — Orlando's hits with dead time false read .864 against round 1's
    .933 (upper .930: lower by the sample rule) on the same events, no breach; every other reading is at or above round 1's.
    The dead-time events are mostly the rally's edges (F-v2-41) and feeds and dribbles between points.
  - **Answers (Questions 51–55), 2026-11-27:**
    - **51 → (a): the constant stays recorded, not used; no new rule.** Fitted and in use it pairs 2 of the 10 serve faults and
      opens one-shot rallies inside live Daytona points (one per point .879 → .848, winner 21 → 19/41): the cost is not what
      binds, the scorer's P(play) ~.56 for those serves is (F-v2-60). A guard against a one-shot rally inside a live point
      (b) is a new decoder rule with failure modes of its own, at a milestone's last round: no. F-v2-60 goes to the owner's
      report and to M6, where the server's pose at the serve (AC-6.2's serve legality must find it) is new evidence.
    - **52 → (b), as a bound (SPEC v2.15), shipped in M6 round 1 B.** The ball is above the floor and in front of the camera,
      so its ground position lies between the camera's foot and its ray's floor point; a bound wholly outside the lines
      after the last hit (and no contact candidate in between) is out whatever the depth. That is geometry, not the
      forbidden projection (a position); AGENTS.md's rule stands for every position. 10 of 10 right on the simulator; QC
      checks the D-PUB ends it changes on the frames (Orlando 39.71, 890.52). (c), the physics fit carried to the floor,
      waits for F-v2-36.
    - **53 → (a).** The condition's purpose was that typing never gets worse and no fitted shot's own evidence is read
      differently: the macro rose .912 → .940, the one changed fitted shot on the simulator is the truth, and QC checked the
      four D-PUB ones on the frames (3 hard flat balls, consistent with `drive`; 1 unclear). SPEC v2.15 records it.
    - **54 → (a), either team (SPEC v2.15).** The engine's server number can drift (Daytona 858.1–869.7), so the team cannot be
      required; all six false simulator points and both Orlando dead-time points go, the true ones stay. The risk (receivers
      waiting deep and still) is QC's watch item, read on every new inferred point.
    - **55 → (a), no breach.** QC verified it on L: end_change_match has 43 true rallies and 42 rows, all paired; the one
      unpaired true rally is 250.50 (a one-shot serve out), and no true rally lies between 423.39 and 428.87 s, so round 2's
      inferred 426.12 was false. A test that passed only through two cancelling errors, shown by pairing, is not a guard
      breach when the change removes the false one; the gate keeps failing for its true cause and joins AC-4.7's carry.
  - **M5 CLOSED 2026-11-27 (DECISIONS D28).** AC-5.1 (K1–K21, K24), AC-5.2, AC-5.3 PASS; AC-5.4 [OWN] waits for D-OWN; K22 / K23
    → M6 (QC's fixtures added, below). AC-4.7 FAIL → the owner's report (root causes above) and **carried to M6's close at its
    values, never worse**: winner 39 of 42 paired, two-bounce 16/18, finals 1/3, parity 4/4 · 2/12, rally count 42/43,
    kitchen without ankles 9/9. D-PUB: AC-4.6 in-play hits, in-play bounces and hitter claimed on both roster clips; AC-4.5
    hits claimed; carried to M6's close at the same values: AC-4.4 (21/41), AC-4.5 bounces and dead-time contacts, recall
    (.775 / .681; QC's full window sample at M6's close), retention 173/216, dev dead 22/81.

## M6 — Pose & technique
- AC-6.1 Angle/geometry functions unit-tested (QC fixtures).
- AC-6.2 D-SYN with pose: every check of SPEC §5.8 returns the correct verdict on QC scenarios ≥ 90 % (serve_legality on found serves, camera-aware truth, and the low-camera scene's own gates: M6 round 1 verdict, "AC-6.2 amended"); serve legality outputs only FAULT / UNCERTAIN / OK and returns UNCERTAIN when keypoint confidence is low; far-side checks outside the §5.8 v2 list return `uncertain`.
- AC-6.3 [OWN] keyframes exist for ≥ 90 % of near-side shots; QC review of 20 keyframes: skeleton on the correct player ≥ 90 %, caption correct, stroke_side correct ≥ 90 % given handedness.
- AC-6.4 W: pose adds ≤ 50 % to total processing time (pose only in windows).
- **AC-6.5 K22 / K23 (moved from AC-5.1 by DECISIONS D27):** QC's fixtures `test_metrics.py::test_K22_technique_mix` and
  `test_K23_prep_lead` (added 2026-11-27, failing by design until the technique table feeds them).
- **Carried to M6's close (DECISIONS D28), never worse, each re-measured every M6 round:** AC-4.7 at M5's close values (winner
  39 of 42 paired, two-bounce 16/18, finals 1/3, parity 4/4 · 2/12, `test_ac_4_2_rally_count_exact` 42/43, kitchen without
  ankles 9/9); D-PUB AC-4.4 (Daytona overlay winner 21/41, gate .85), AC-4.5 bounces with dead time false (.842 / .895, gate
  .90) and dead-time contacts among the audited (10 / 7, ≤ 5), recall (.775 / .681, gate .85; QC's full window sample at M6's
  close), retention 173/216, dev dead 22/81. The claimed D-PUB readings (in-play hits, in-play bounces, hitter, hits with dead
  time false) are guards.
- **Baseline on L (2026-11-27, `qc/CURRENT_MILESTONE` = 6):** `test_m6.py` 17 passed (AC-6.1 angle and knee fixtures), 15
  skipped (serve legality a stub; technique table empty; AC-6.3 [OWN]).
- **M6 round 1 (2026-11-27, DECISIONS D28) — two parts, two commits, each measured on its own.**
  - **A — technique on D-SYN and K22 / K23 (AC-6.2, AC-6.5; AC-6.4 reported).** `technique.serve_legality` and the eight checks
    of SPEC 5.8 into the `technique` table (one row per shot × check, verdict ok / flag / uncertain, value and unit), with the
    camera-honest limits (far side: only ready_position, set_at_opponent_contact, backpedal, stroke_side; everything else
    `uncertain`); pose reused from `pose.parquet` (D21), pose run only where it is not there yet. Gates: `test_m6.py` all
    pass but AC-6.3 [OWN]; `test_metrics.py` 34/34. D-PUB (reported): verdict counts per check and clip, the share
    `uncertain`, and 10 keyframes per roster clip listed by shot id for QC's review (AC-6.3's shape on public footage, not
    its gate). AC-6.4: the stage times on W with and without technique.
  - **B — out ends from the ray bound (Answer 52, SPEC v2.15).** Measured on every `test_m4.py` gate with the trace of each
    changed end; on D-PUB every changed end listed with its time (QC checks them on the frames).
  - **Guards (a breach returns the part):** AC-4.1 100 %; every acceptance and unit test that passes now; AC-4.7 never worse
    at its carried values; D-PUB hits, bounces, rallies and players identical (A adds a table; B changes end reasons and
    winners only); `pub_score` Daytona end matched ≥ .878, one per point ≥ .879, winner per point ≥ 21/41; budgets
    (`keys.py`: technique ≤ 700 lines and `technique:` ≤ 8 keys, outcome ≤ 560, pose keys ≤ 6); women stage ≤ 132 s idle.
  - **Round budget (D28):** M6 has three rounds. Round 2: technique on real footage (QC reviews keyframes) and what round 1
    leaves; F-v2-60 may use the server's pose as scorer evidence there, under Answer 33's guards. Round 3: the carry, then
    M6 closes (QC's own full sample, windows included).
  - **Verdict M6 round 1 (`1f87426` A, `a167536` B, `dcc57b0`; QC 2026-11-27, `qc/audits/m6_round1_review.json`): A and B
    ACCEPTED; AC-6.2 and AC-6.5 PASS on QC's scene; AC-6.4 PASS (pose 24 % / 37 % / 22 % of the total on W); the technique
    on real footage is NOT yet usable (F-v2-65) → M6 round 2.** QC paths untouched; ruff clean; budgets in (technique
    604 / 700 lines, 8 / 8 keys; outcome 559 / 560). L re-ran the three clips (`pba reanalyze`, LOCO): hits and bounces equal
    round 3 and the builder's final runs (conf within 1e-14), players byte-identical, rallies 60 / 52 / 35; the one change is
    Orlando 890.52 `unknown` → `out`, winner A as before. With the builder's technique pose staged from W, L's technique
    tables equal W's row for row (values within 1e-8) and K22 / K23 are equal. Acceptance on L (`test_m6` + `test_m4` +
    `test_score` + `test_metrics` + `test_m5` + AC-3.1b): 159 passed, 5 failed (the carried five; winner pairing now 40 of 42),
    AC-6.3 / AC-4 [OWN] skipped (winner pairing 40 of 42, the builder's trace, better than the carried 39); unit 591 passed. No sim truth is read by the technique code.
    **B on the frames:** Orlando 890.52 is out (B1's ball crosses the net, passes A2 descending and is last seen beyond the
    near baseline, no bounce, no contact).
    **QC's review on real footage (the builder's seeded 10 keyframes per roster clip):** the skeleton is on the hitter 20/20 and
    speeds read plausibly; but **every knee value shown is implausible** (Daytona 32°, 35°, 67°, 77°, and 87° borderline, on
    stances the frames show at ~110–150°) and 2 of 12 contact_in_front values lie beyond any reach (−2.66 m, 2.89 m). The two
    serves the builder named: Daytona 68's drop serve is unverifiable (the server at the picture's edge); women's 103 FAULT is
    **not confirmed** — no service swing on the frames (F-v2-66: an accusation on a doubtful event).
    **QC's low-camera scene (new, `technique_cases_low`: 1.9 m high, 2.7 m behind, 2.2 m aside, as D-PUB's cameras):** on the
    current build the misses are mostly rows the event layer never makes (shots / opponent contacts not found on a low
    camera); on found cases the technique is honest (mostly `uncertain`, 6 confident wrong of 245) except early_prep .70 and
    knee_vs_waist_bend .72. The simulator's keypoints are anatomical joints, so it does not reproduce the real knee failure;
    that is judged on the frames.
  - **AC-6.2 amended (QC 2026-11-27, Answer 56; no gate value lowered):** the serve truth is camera-aware
    (`qc/sim/technique_gt._paddle_up_truth`: a paddle-up serve the camera cannot tell from a legal level paddle is UNCERTAIN,
    the ambiguous band unscored; a legal level-paddle case added on its own random stream, every other case unchanged);
    serve_legality is scored on the serves the product found (an unfound serve is the carried F-v2-60, not counted twice;
    ≥ 5 found). New gates on `technique_cases_low` (AC-6.2-low, M6 round 2): per check, agreement ≥ .85 on the cases whose
    shot / opponent contact was found; confident wrong verdicts (ok ↔ flag, OK ↔ FAULT) ≤ .05 pooled.
  - **Answers (Questions 56–58), 2026-11-27:**
    - **56 → (b), the envelope (SPEC v2.16).** From behind and above, a legal paddle pointing at the net rises up to
      L · tan θ in plane heights, as much as an illegal one: a FAULT from inside that envelope accuses a legal serve. The
      paddle criterion is a FAULT only beyond L · tan θ plus the clear margin; inside it, unseen. This is (c) where the camera
      is steep (tan θ ≳ 1) and a working check where it is low (D-PUB, tan θ ≈ .3): the low scene's two paddle-up FAULTs are
      visible and must be called. QC's scene truth is amended to match (above), so AC-6.2 does not fall to 5/10.
    - **57 → split (SPEC v2.16).** Config holds the thresholds that decide a verdict a coach reads: the incoming bounce's
      look-back (PREP_S), the recovery after one's own contact (RECOVERY_S), the drop-serve window (DROP_S), the knee band's
      two terms, and L (`serve_paddle_len_m`): `technique:` cap 8 → 13 keys. Estimation internals (WINDOW_S, KNEE_S,
      SWING_S, PADDLE_S, HOLD, GRIP, SEEN, TURN, HYPER_DEG, the 0.5 m direction, SHOULDER_Z_M, CLEARLY, the physical range)
      stay named constants with unit and source, as MATCH_IOU. SHOULDER_HALF_M is the simulator's body: it becomes a
      per-player value (round 2). Add the `band` column (SPEC §4.2 v2.16); the caption shows value ± band.
    - **58 → (b), one measurement (SPEC v2.16).** The foot speed is one quantity: K20 reads the set check's `value` (the
      measured foot point and ankles, shown on the simulator not to lag a quick step as the tracker does) where the technique
      has it, else the tracker, with `n_track` in the block. The set check is that speed plus the paddle, so its ok count is
      at most K20's numerator and the difference is the paddle alone. QC's K20 fixture (no set rows) keeps the tracker path.
- **M6 round 2 (2026-11-27, DECISIONS D29) — technique on real footage. One part (A), one commit, measured before / after on
  both technique scenes and on D-PUB.**
  - (a) Answer 56: the paddle criterion beyond the envelope L · tan θ only (`technique.serve_paddle_len_m`).
  - (b) The physical range (SPEC v2.16): contact_in_front beyond ± 1.6 m, a knee below 80° or past 190° → `uncertain`, the
    value kept.
  - (c) Per-player body (F-v2-65): the shoulders' half-width and the legs' keypoint ratios from each player's own frames
    (legs straight, torso facing the net; the stances and walks between points give many); `uncertain` knees without them.
    SHOULDER_HALF_M goes. Report per player what the calibration read and from how many frames.
  - (d) Answer 57: the five thresholds to `technique:` (cap 13), the `band` column, value ± band in the caption.
  - (e) Answer 58: K20 from the set check's foot speed where present, `n_track` in the block.
  - (f) The low-camera scene: early_prep (.70) and knee_vs_waist_bend (.72) to the AC-6.2-low gates, with the trace of each
    remaining miss.
  - **Gates:** `test_m6.py` all pass but AC-6.3 [OWN] (QC's baseline today: 38 passed, 2 failed — low camera early_prep
    and knee_vs_waist_bend); `test_metrics.py` 34/34. **D-PUB, judged by QC at the verdict:** QC draws its own 15 near-side
    keyframes per roster clip (QC's seed); the values shown that QC judges implausible ≤ .10 per clip (`uncertain` is never
    implausible); every serve FAULT on D-PUB confirmed by QC on the frames (an accusation needs the evidence, F-v2-66).
    Reported: per check and clip the verdict counts and the share `uncertain`, before / after; keyframes for every near-side
    shot (as now).
  - **Guards (a breach returns the part):** AC-4.1 100 %; every test that passes now; AC-4.7 never worse (winner 40 of 42
    paired, the rest at the carried values); D-PUB hits, bounces, rallies, players and end reasons identical (technique,
    K20 and K22 / K23 may move); `pub_score` Daytona .878 / .879 / 21 of 41; budgets (`keys.py`: technique ≤ 760 lines and
    ≤ 13 keys, outcome ≤ 560, pose keys ≤ 6); women stage ≤ 132 s idle; AC-6.4 pose ≤ 50 %.
  - **Round 3 (D29):** the carry — F-v2-60 with the server's pose as evidence (under Answer 33's guards), what F-v2-63 leaves
    (the net end, the far lobs), the identity swaps where pose re-identifies, and the D-PUB carry; then M6 closes (QC's own
    full sample, windows included).
  - **Verdict M6 round 2 (`3a595e8`, `028319b`; QC 2026-11-27, `qc/audits/m6_round2_review.json`): ACCEPTED — every gate and
    guard holds; on real footage the knees' values and bands are not honest yet (F-v2-67) → M6 round 3.** QC paths untouched
    (the schema's `rate_tracked` is additive); ruff clean; budgets in (technique 725 / 760 lines, 13 / 13 keys). L re-ran the
    three clips: events and players identical to round 1 and to W; with the builder's pose staged from W, L's technique tables
    equal W's (values within 1.4e-8, band within 3.3e-12) and K20 / K22 / K23 are equal; the set check's ok count never exceeds
    K20's numerator (12 of 12 players: Answer 58 holds). Unit on L, whole suite: 599 passed. Acceptance on L (`test_m6` both scenes + `test_m4` + `test_score` + `test_metrics` + `test_m5` + AC-3.1b): 168 passed, 5 failed (the carried five, same values), 2 skipped (AC-6.3, AC-4 [OWN]).
    QC's scenes (builder's table, reproduced by the acceptance run): high all ≥ .90 (early_prep 19/21 — one miss from the
    gate), low all ≥ .85 (early_prep 9/10, ready 51/59 — one miss from the gate each), confident wrong .016 (≤ .05).
    **D-PUB, QC's own keyframes (15 near-side per roster clip, seeds 20261141 / 42):** values shown with a verdict that QC
    judges implausible: Orlando 1/34 = .029 (#253 contact_in_front 1.35 m, the ball ~0.5 m ahead), Daytona 0/32 → **PASS**
    (≤ .10). Serve FAULTs on D-PUB: none → PASS (nothing to confirm; serve legality is unreadable from these cameras: 54/54,
    31/32, 16/16 uncertain, camera-honest). **Every knee verdict on the roster clips (9), judged on the frames:** the three
    flags on straight legs are right; of six `ok`, two are wrong (Orlando 151, Daytona 266: straight legs read ~130°) and the
    other four read 25–40° deeper than the frame while their bands say ± 5–16° — the band understates the error (F-v2-67).
    Captions also print out-of-range values beside `chưa rõ` (−3.84 m, 255°, 291°, 299°, 8.18 m).
  - **Answers (Questions 59–61), 2026-11-27:**
    - **59 → (a) with a condition, (b) allowed, (c) no.** "Mostly uncertain" is the camera-honest outcome SPEC §5.8 intends from
      one low camera (a side camera lifts it). But a knee verdict that remains must be right and its number honest: round 3
      either makes the D-PUB knee verdicts right (≤ 1 wrong per clip on QC's review of all of them) and the band cover the
      error, or the knee verdicts on these cameras become `uncertain` too. (b) Posing stances between points for the build
      is allowed if AC-6.4 holds and the "straight" assumption is checked on the image (thigh and shank in line). (c) A second
      knee measurement without a truth to validate it on real footage: no, not in M6.
    - **60 → (b), round 3.** QC's review confirms it: two `ok` contact_in_front values of 1.30 m and 1.35 m are on balls ~0.5 m
      ahead. The band from the fitted contact height's error (δ / tan θ), and no verdict within the band of the threshold.
    - **61 → both confirmed.** A serve FAULT needs the server's paddle seen at the contact, for 7.C.3 as for 7.C.2 (an
      accusation needs the serve's own evidence; F-v2-66 closed). Foot speeds beyond `qc.max_player_speed_mps` (8 m/s) are
      outside what a body shows on court: `uncertain`, the value kept.
- **M6 round 3 (2026-11-27, DECISIONS D30) — M6's last round. Two parts, two commits, each measured on its own.**
  - **A — honest technique on real footage.**
    - (a1) Answer 60: contact_in_front's band from the fitted contact height's error; no verdict within the band of the
      threshold; value ± band in the caption.
    - (a2) Answer 59: the knee band covers the real error (the bias QC saw grows with the bend: 0° on straight legs, 25–40°
      on lunges), or the knee verdicts on these cameras become `uncertain`.
    - (a3) A caption shows "—" for a value outside the physical range (the table keeps it).
    - (a4) Optional, Answer 59 (b): stances between points for the build, under AC-6.4.
    - **Gates:** `test_m6.py` all pass but AC-6.3; `test_metrics.py` 34/34. D-PUB, judged by QC at the verdict: QC's own 15
      near-side keyframes per roster clip, implausible shown values ≤ .10 per clip; **every** D-PUB knee verdict on QC's
      review: wrong ≤ 1 per clip, and the frame's angle within value ± band for ≥ 80 % of them; every serve FAULT confirmed.
  - **B — the carry, as far as it goes (each item under every guard, none required):** F-v2-60 with the server's pose as
    scorer evidence (Answer 33's guards; the AC-4.7 rally count and winner pairing are the targets); F-v2-63's net end
    (the ball falling back on the hitter's side) where the ball is seen; the identity swaps (F-v2-61, parity 53.00 / 249.43)
    where pose re-identifies the partners; report what each item moved.
  - **Guards:** AC-4.1 100 %; every test that passes now; AC-4.7 never worse (winner 40 of 42 paired, the rest at the carried
    values); D-PUB: A moves only technique and K20 / K22 / K23; B may move events only through the decoder's own evidence,
    paired first and then QC's difference audit (no net dead-time event); `pub_score` Daytona .878 / .879 / 21 of 41;
    players byte-identical unless B's re-identification is the change, then QC's identity check on the frames; budgets
    (`keys.py` as now); women stage ≤ 132 s idle; AC-6.4 ≤ 50 %.
  - **M6 closes after round 3 (D30):** AC-6.1, AC-6.2 (both scenes), AC-6.4, AC-6.5 pass or the owner gets root causes; AC-6.3
    [OWN] waits for D-OWN; AC-4.7 and the D-PUB carry are claimed or carried to M7's close; QC draws its own full sample
    (60 + 20 per roster clip and the full window sample).
  - **Verdict M6 round 3 (`1d11299`, `5286369`; QC 2026-11-28, `qc/audits/m6_close_review.json`): ACCEPTED as shipped — no
    wrong knee verdict is left on D-PUB, every guard holds; the knee coverage gate fails (1 of 3) for a cause no band can fix,
    answered by SPEC v2.18 (Answers 62–64); M6 CLOSED (DECISIONS D31) with that rule as M7 round 1's first item.** QC paths
    untouched; ruff clean; budgets in (technique 755 / 760 lines, 13 / 13 keys). L re-ran the three clips: events and players
    identical to round 2; with the builder's pose, L's technique tables equal W's (values within 1.4e-8, band within 3.3e-12),
    K20 / K22 / K23 equal. Unit on L: 603 passed. B shipped no code (traced: AC-4.7's scenes carry no pose; the 236.97 net end is
    decoded and overruled by the next serve, the same F-v2-60 miss). The remaining D-PUB knee verdicts: Orlando #27 and #107
    `ok` 112 ± 20–22° on stances QC read at ~140–150° (right verdict, value outside its band), #150 `flag` 180 ± 28 (covered);
    the two round-2 wrong ones are `uncertain`.
    **Why the band cannot close it (QC's measurement):** the depression of the ray to a near player's knee on D-PUB is tan θ
    0.12–0.57 (median 0.18; #27 / #107 at 0.29), on QC's high scene 0.45–0.97, on the low scene 0.17–0.61. At tan θ a height
    ambiguity δ is a depth error δ / tan θ; the knee forward and the hips back differ only in depth, so at D-PUB's angles a
    straight-leg scatter cannot see it (the builder's own Question 64) and no honest band is narrow enough to decide. The
    low scene's `ok` truth assumed a camera that can see it: QC's truth was wrong there, not the build.
  - **AC-6.2 amended again (QC 2026-11-28, SPEC v2.18; no gate value lowered):** `qc/sim/technique_gt.DEPTH_TAN_MIN` = 0.4 — a
    case read from depth (contact_in_front both ways; knee_vs_waist_bend's and ready_position's `ok`) is `uncertain` where the
    camera's tan θ at that point is below it; a straight leg's `flag` is unchanged. High scene: no case changes (tan ≥ 0.45).
    Low scene: knee `ok` 10 → 3 (7 `uncertain`), ready `ok` 43 → 8 (35), contact 22 → 5 decided (17). **The current build on
    L: `test_m6.py` + `test_metrics.py` 71 passed, 3 failed (low camera ready_position .576, contact_in_front .318,
    knee_vs_waist_bend .556: it still calls `ok` where depth is unseen), 1 skipped (AC-6.3).** Implementing SPEC v2.18 is the
    fix; it is M7 round 1 A0.
  - **Answers (Questions 62–64), 2026-11-28:**
    - **62 → (c), the depth bound.** Neither band: below tan θ 0.4 ready's knee part cannot be `ok` (the same ambiguity as 64);
      above it the noise band of round 2 stays (the high scene, where the truth is decidable, passes with it).
    - **63 → (b), with the bound QC names: tan θ ≥ 0.4 at the wrist's fitted contact height** (0.1 m of height ≤ 0.25 m of
      depth, the scale of the check's own 0.25 m `ok` case). Your measurement is the reason: the fit's σ is honest about the
      ball, not about the wrist, and the wrist height is the error. The table keeps the value and band.
    - **64 → (c), by the same rule**: knee_vs_waist_bend `ok` needs tan θ ≥ 0.4 at the knee; a `flag` on a straight leg stands at
      any θ. On D-PUB this leaves #150 (`flag`, covered) and makes #27 / #107 `uncertain`: 0 wrong, 1 of 1 covered. Your hips-back
      term was the right physics in the wrong place: as a band it penalised the camera where the camera can see.
  - **QC's sample at M6's close (QC_PROTOCOL 3d; D30):** the roster clips' events are the M5-close build's, event for event (no M6
    round moved one), so QC's M5-close full sample is this build's reading: in-play hits .981 / .981, in-play bounces
    1.000 / 1.000, hitter 1.000 / .939, hits with dead time false .864 / .898 — claimed. Recall: the builder's M5 round 1
    windows apply to the same events; QC re-judged blind every miss they record (31): 20 real, 11 unclear, none contradicted.
    Even with every unclear dropped, recall is 55/66 = .833 (Orlando) and 32/41 = .780 (Daytona) < .85: FAIL confirmed
    (a FAIL may be confirmed with half; QC's own half sample .861 / .872 lies inside those intervals).
  - **M6 CLOSED 2026-11-28 (DECISIONS D31).** AC-6.1, AC-6.4 (24 / 37 / 22 %), AC-6.5 (34/34) PASS; AC-6.2 PASS on the high scene,
    the low scene's three depth checks wait for SPEC v2.18 (M7 round 1 A0, gate unchanged: per check ≥ .85, confident wrong
    ≤ .05); AC-6.3 [OWN] waits for D-OWN. **Carried to M7's close at their values, never worse:** AC-4.7 (rally count 42/43,
    winner 40 of 42 paired, two-bounce 16/18, finals 1/3, parity 4/4 · 2/12, kitchen without ankles 9/9), AC-4.4 (21/41), AC-4.5
    bounces with dead time false (.842 / .895) and dead-time contacts, recall (.775 / .681), retention 173/216, dev dead 22/81.
    Their root causes are in the owner's report (M5 close): F-v2-60 (one-shot serve faults), F-v2-63 (net end, far lobs),
    F-v2-61 (identity swaps), the candidate layer (recall) — none is reachable from the report work of M7; they return when
    D-OWN brings labels and a second camera.

## M7 — Report, clips, review, trends
- **M7 round 1 (2026-11-28, DECISIONS D31). Two parts, two commits, each measured on its own.**
  - **A0 — SPEC v2.18 (the depth bound), M6's carry.** `technique.depth_tan_min` = 0.4 (config; cap 14 keys), tan θ from the
    calibration's camera centre to the point (the knee at 0.5 m; the wrist at the fitted contact height). Gates: `test_m6.py` all
    pass but AC-6.3 (QC's baseline on L today: 3 failed, low camera); D-PUB knee verdicts 0 wrong and all covered on QC's review;
    report per check and clip the share decided, before / after. Moves only technique and K20 / K22 / K23.
  - **A — clips (AC-7.0 / SPEC §5.10).** `clips/<rally_id>.mp4` by ffmpeg stream copy with ±1 s padding for every rally and
    `clips/index.json` (rally_id, t_start, t_end, server, winner, shots, flags, file); an overlay variant `clips/<rally_id>_ov.mp4`
    (ball trail, landing marks, player ids, score, minimap; D15); `report.html`'s rally list links every rally to its clips.
    Gates on D-PUB (QC at the verdict): one clip and one overlay per decoded rally on the three clips; each clip's duration =
    t_end − t_start + 2 s within one GOP; `index.json` fields as above and in API_CONTRACT; QC checks 10 overlay clips by eye
    (ball trail on the ball, ids on the right players, landing marks where the ball lands, score as the table's). AC-7.4: the
    stage's seconds per clip on W. No clip, frame or thumbnail of the public videos is committed (`runs/` only).
  - **Guards:** AC-4.1 100 %; every test that passes now (with A0's three); AC-4.7 and the D-PUB carry never worse; D-PUB events,
    contacts, players, rallies byte-identical; `pub_score` Daytona .878 / .879 / 21 of 41; budgets (`keys.py`; a `clips:` /
    report group cap is set by QC when you propose it in Questions with the line count); women stage ≤ 132 s idle.
  - **Round budget (D31):** M7 has three rounds. Round 2: AC-7.1 `report.html` (QC writes `tests/acceptance/test_m7.py` and the
    "3 điều cần sửa" rule as SPEC readings before it starts). Round 3: AC-7.3 trends, AC-7.2 if time; then M7 closes.
  - **Verdict M7 round 1 (`a8a3946` A0, `4e6e918` A, `a6c5e58`; QC 2026-11-28, `qc/audits/m7_round1_review.json`): A0 and A
    ACCEPTED; AC-6.2 PASS on both scenes (M6's carry closed); AC-7.0's overlays PASS on QC's eye review; the plain clips and
    the overlay's score go to round 2 A0 (F-v2-68, F-v2-69).** QC paths untouched; ruff clean; budgets in (technique 773 / 800,
    14 / 14 keys; clips 406 code lines / 500). L re-ran the three clips: events, players, rallies identical to M6 round 3; with W's pose, L's technique table equals W's on all three clips (values within 1e-8);
    `pba clips` on L (ffmpeg 6.1) writes an index equal to W's on all three clips (147 rallies), every overlay holds exactly
    its (t_end − t_start + 2) · fps frames. On L: unit 622 passed; `test_m6` + `test_metrics` 74 passed, 1 skipped (AC-6.3 [OWN]);
    `test_m7` 8 errors by design (the round-2 baseline).
    **A0 on D-PUB:** knee verdicts 1 / 0 / 0 (Orlando #150 `flag` 180 ± 28 on straight legs, right and covered): 0 wrong, 1 of 1
    covered → PASS; ready_position keeps only flags; contact_in_front one `flag` (Orlando #187, Question 66).
    **QC's eye review of 10 overlays (seed 20261160; Orlando 16, 19, 39, 41; Daytona 6, 13, 42; women 4, 8, 35):** the ball
    trail is on the ball 10/10, the ids on the right players 10/10 (end changes included), landing rings where the ball lands
    10/10, the panel's score equals the table's 10/10 → **PASS**. But **the table's score disagrees with the broadcast's own
    scoreboard on 7 of 10** (Orlando 39: 10-9 vs 8-5; 41: 1-0 vs 9-5; Daytona 13: 2-4 vs 2-5; 42: 6-5 vs 8-9; women 4: 2-1 vs
    3-3; 8: 3-2 vs 4-5; 35: 11-20 vs 20-20), and `score_mismatch` flags 45/60, 45/52, 30/35 rallies, so no flag marks the
    trusted ones (F-v2-68: the carried AC-4.4 shown to a coach as fact).
    **The plain clips (F-v2-69):** the three sources are AV1 with sparse keyframes; the stream copy starts at the previous
    keyframe and trims by an edit list, which ffmpeg 6.1's decoder does not apply to AV1: the plain clips decode 4–388 frames
    before the cut (medians 170 / 219 / 76; up to 6.5 s), and AV1 does not play on many iPads and older Safari. Durations
    (from the edit list) read right, which is why the round's gate passed.
  - **Answers (Questions 65–69), 2026-11-28:**
    - **65 → yes:** `report/clips.py` + `report/overlay.py` ≤ 500 lines (`keys.py` counts code lines: 406 now), 0 keys; the
      report gets its own cap: `report/html.py` + `report/sections*.py` ≤ 700 lines, `report:` ≤ 3 keys (`targets` is one
      table, its rows are data).
    - **66 → (a), round 2 A0:** a foot point from a box cut by the frame's edge is not measured (SPEC v2.19). It moves only
      technique and K20 / K22 / K23; report the rows it changes.
    - **67 → (a), as built.** The wrist's own ray is the slope that turns a height error into depth (your argument is right),
      and it is the stricter of the two on D-PUB (six readings of 0.40–1.17 m stay `uncertain`, the kind QC found 2–3× too far
      ahead). QC's truth reads at the track position; both scenes pass either way. SPEC v2.19 records it.
    - **68 → (b):** a knee reading under `ready_knee_min_deg` (140°, i.e. deeper) below the bound is unseen too (the hips sitting back read as a bend);
      a too-straight reading stands. Same logic as Answer 64, both directions of the ambiguity.
    - **69 → (a):** `rallies.clip_path` stays null; `clips/index.json` is the link (SPEC v2.19). The rallies table stays the
      analysis's output, not the video stage's.
- **M7 round 2 (2026-11-28, DECISIONS D32) — the report. Two parts, two commits, each measured on its own.**
  - **A0 — what round 1 leaves (SPEC v2.19).**
    - (a) Plain clips frame-exact and widely playable: the decoded clip starts at the cut (frame count = (t_end − t_start + 2) ·
      fps ± 1 under ffmpeg's own decoder) and is H.264 (re-encode where the source is not H.264 or the cut is not on a
      keyframe; stream copy only where both hold). QC's baseline on L: AV1 sources, the plain clips decode 4–388 frames before the cut
      (medians 170 / 219 / 76; up to 6.5 s; ffmpeg 6.1 decodes the pre-roll), so a player that ignores the edit list — and every player that
      cannot decode AV1 — fails today. Overlays are exact already.
    - (b) The overlay's score panel reads "Tỉ số (ước tính)" (F-v2-68).
    - (c) Answers 66 and 68 (technique only; K20 / K22 / K23 may move).
  - **A — `report.html` (AC-7.1, SPEC §5.10 v2.19).** `write_report(out_dir, config=None)` per the contract; every section
    filled from the tables and `metrics.json` (team positioning K3 / K4 / K18 / K19 / K6, shot mix and K5 by receivers'
    position, serve / return depth maps, K11 by zone × type, K10 / K8 by height, heatmaps, technique keyframes with
    value ± band and "—" out of range, data quality); default `report.targets` for the MVP KPIs, each with its book
    citation in a config comment (QC reviews them at the verdict; the coach owns them under AC-7.5). Inline SVG / CSS only.
  - **Gates:** QC's `tests/acceptance/test_m7.py` 8/8 (QC's baseline today: 8 errors — `write_report` takes no config); every
    acceptance and unit test that passes now. D-PUB, by QC at the verdict: the three reports open offline; QC's screenshots
    at 1440 px and 390 px show no broken layout; each clip's "3 điều cần sửa" and its evidence clips are checked by eye
    (the clips show what the item says, on ≥ 2 of 3 items per clip); the plain clips of 10 rallies start at the cut.
  - **Guards:** AC-4.1 100 %; AC-4.7 and the D-PUB carry never worse; D-PUB events, contacts, players, rallies byte-identical;
    `pub_score` Daytona .878 / .879 / 21 of 41; budgets (`keys.py`: clips ≤ 500, report ≤ 700 lines and ≤ 3 `report:` keys,
    technique ≤ 800 / 14); women stage ≤ 132 s idle; AC-7.4 reported.
  - **Round 3 (D32):** AC-7.3 `pba trends` (with the rolling-mean path of "3 điều cần sửa"), AC-7.2 `annotated.mp4` if time;
    then M7 closes (QC's own sample on the final build only if events move).
  - **Verdict M7 round 2 (`11b3587` A0, `9615f3c` A, `67046fc`, `b0277c0`; QC 2026-11-28, `qc/audits/m7_round2_review.json`):
    A0 ACCEPTED; A's contract ACCEPTED (QC's `test_m7.py` 8 / 8 on L, the two layout tests with Playwright); two D-PUB gates
    FAIL — the screenshot review (the builder's layout) and the "3 điều cần sửa" eye check (QC's own rule, SPEC v2.19) — and
    go to round 3 A0 (F-v2-70, F-v2-71).** QC paths untouched; ruff clean; budgets in (technique 786 / 800, 14 / 14; clips
    420 / 500; report 602 / 700, 3 / 3 keys). L re-ran the three clips with W's pose: events, contacts, players, rallies,
    shots identical to L's round 1; technique verdicts equal to W's (values within 1e-8), metrics equal to W's. On L: unit 646 passed; round 2's `test_m7` 8 / 8, `test_metrics` 34 / 34, `test_m6` passed
    but AC-6.3 [OWN] (82 passed, 1 skipped).
    **A0 (a):** `pba clips` on L (ffmpeg 6.1): 147 / 147 plain clips H.264 / yuv420p / faststart, decoded frame count
    within ±1 of (t_end − t_start + 2) · fps; on 15 seeded rallies (5 per clip, seed 20261170) the first and last decoded
    frames matched against the source numbered by its own timestamps (independent of the clip code): first frames 15 / 15
    exact, last frames 14 / 15 exact (Daytona 52, an inferred zero-length rally at the video's last jump cut, a flat match
    curve two frames off). **(b)** the overlay's panel reads "Tỉ số (ước tính) 3-2" (women 8, QC frame). **(c)** as reported;
    L = W. → **PASS.**
    **A, by test and by measure:** offline (Playwright: no request leaves `file:`), twelve sections, page `scrollWidth` =
    width at 390 and 1440 px on the three D-PUB reports → PASS. Default targets reviewed: accepted as starting values,
    honestly labelled project choices with book citations; the coach owns them (AC-7.5).
    **Screenshot review (QC, 1440 / 390 px, three reports) → FAIL (F-v2-71, builder):** the player cards (`cau-thu`) show
    the KPI names only — each card's 5-column table (~600 px) sits in a ~337 px card's inner scroll, so every value, target
    and n is hidden at both widths; at 1440 px `doi-hinh`, `cu-danh`, `bong-bong-tang-toc` and `ky-thuat` hide columns
    the same way (all three reports). QC's new `test_ac_7_1_values_not_hidden` catches it on the fixture.
    **"3 điều cần sửa" by eye → FAIL (F-v2-70, QC's rule):** an item links its KPI's denominator rallies (SPEC v2.19), not
    the faults. Orlando: (1) B2 K1_server_back .50 (6 of 12 not back) — 4 of the 6 stand on the baseline, read 0.00–0.15 m
    inside (QC frame, rally 9: feet on the line), a reading within the foot point's error, not a fault; 2 read 1.2 and 1.6 m
    inside (rallies 36, 51; 51 by eye: moving in); (2) B1 K10 links one pop-up in four; (3) A2 K6 links rallies 1–5. Daytona: A1, B2 K10
    (3 of 8 links show a pop-up), B2 K6. Women: A1, B2 K20 — the moments QC viewed (A1 at shots 4, 8, 18) do show her
    moving at the opponent's contact; A2 K6. At most 1 of 3 items per clip on Orlando and Daytona.
  - **Answers (Questions 70–75), 2026-11-28:**
    - **70 → (b):** a line reading within its error is not decided: `popup` null within `shots.popup_margin_m` (0.2 m) of
      `popup_height_m`; K10 over the decided ones (SPEC v2.20). The same holds for K1's server-back line (QC's finding
      above): back unless more than `metrics.server_back_margin_m` (0.5 m) inside his baseline. K10 stays a target.
    - **71 → (c) + (a):** `technique.edge_cut_frac` (0.013), technique ≤ 15 keys; the side edges are not cut edges (a
      side-clipped box keeps its feet in frame; your low-scene evidence); the knee's window and the build as built (they
      read only ankles over `pose.kp_conf`; D-PUB knees 0 wrong).
    - **72 → yes:** SPEC v2.20 records the re-encode and the span (never a copy).
    - **73 → (b):** the tracker only for a contact with no set row; a set row without a usable value leaves it unseen
      (SPEC v2.16's words; a worse sensor does not re-read what the better one could not see).
    - **74 → (b):** each item links the faults: `evidence` per KPI in metrics.json (SPEC v2.20), links
      `clips/<id>.mp4#t=<s>` at the moment; `rally_ids` stay the denominator's.
    - **75 → (a):** QC runs the Playwright tests on L at every verdict; nothing is downloaded on W (the owner's disk). A
      skip on W is not a failure there.
- **M7 round 3 (2026-11-28, DECISIONS D33) — the report says only what it can show, then trends; M7 closes on it. Two parts,
  two commits, each measured on its own.**
  - **A0 — round 2's gates (SPEC v2.20):** (a) `evidence` in metrics.json and the fix links at the moment; (b) the popup and
    server-back margins; (c) Answer 73's K20; (d) `technique.edge_cut_frac`; (e) the layout: no value hidden in an inner
    scroll (cards at 390 / 1440 px; every section at 1440 px).
  - **A — AC-7.3:** `write_trends` / `pba trends` (trends.csv + trends.html by roster name) and `write_report(..., history)`
    / `pba report --history` (the rolling mean replaces the target, SPEC v2.20).
  - **Gates:** QC's `test_m7.py` 17 / 17 passed on L, none skipped (QC's baseline on `b0277c0`: 7 passed, 9 failed, 1
    skipped); every other acceptance and unit test that passes now. D-PUB, by QC at the verdict: screenshots at 1440 / 390
    px (cards show value, target, n); each clip's "3 điều cần sửa" by eye at the linked moments: an item passes when ≥ 3
    of its first 5 moments show the fault; ≥ 2 of 3 items per clip. **Exit rule (so M7 does not loop):** a KPI whose
    items fail on D-PUB for its own measurement (the moment is linked right and shows no fault) leaves the default
    `report.targets` until D-OWN measures it — it stays in the tables, labelled — and M7 closes; a link or layout failure
    returns.
  - **Report the moves:** K10 / K1 server-back / K20 per player before → after; the fixes per clip before → after; the
    popup rows that become null.
  - **Guards:** AC-4.1 100 %; AC-4.7 and the D-PUB carry never worse; D-PUB events, contacts, players, rallies
    byte-identical; shots identical but `popup` / `popup_converted`; `pub_score` Daytona .878 / .879, 21 of 41; budgets
    (`keys.py`: technique ≤ 800 / 15, clips ≤ 500, report ≤ 700 lines / 3 `report:` keys; trends in `report/trends*.py`
    ≤ 300 lines, counted with the report's keys); women stage ≤ 132 s idle; AC-7.4 reported.
  - AC-7.2 `annotated.mp4` is deferred past M7 (lowest priority, D15 overlays cover the coach's need); AC-7.5 (the coach's
    form on a D-OWN match) opens when the owner records one.
  - **Verdict M7 round 3 (`de839eb` A0, `360e701` A, `8d6cc82`; QC 2026-11-29, `qc/audits/m7_round3_review.json`): A0 and A
    ACCEPTED; the fixes' eye check passes on Daytona and the women, fails on Orlando through a gap in QC's own rule (K6
    had no line margin) → M7 round 4, the last of M7 (D34).** QC paths untouched. L re-ran the three clips with W's pose:
    shots and technique equal to W's (float noise only), every evidence list equal, the three reports' fixes and links
    equal to W's once the clip index's table digest matches (the report links no clip whose tables changed: right);
    `test_m7.py` 17 / 17 on L with Playwright; no value hidden at 390 / 1440 px on the three D-PUB reports, page width =
    viewport. The rolling mean has run on the fixture only (no D-PUB names): accepted on the tests.
    **"3 điều cần sửa" by eye at the linked moments (QC's frames from the source: K20 the player at −0.25 / 0 / +0.25 s,
    K6 at 0 / +1 / +2 s, K10 the ball's track over 1.2 s; an item passes on ≥ 3 of its first 5):**
    Orlando — A2 K6 **1 / 5** (rally 55 mid-court; 49, 34 and 1 standing at the kitchen line, read 2.7–3.2 m from the
    net; 33 coming in from 1.2 m behind it, unclear) FAIL; B1 K10 **2 / 4** (35, 49 high balls to the net players; 37, 46
    unclear, none wrong) FAIL; A2 K20 **5 / 5** moving PASS → **1 of 3, FAIL**. Daytona — A1 K10 3 / 5 (2, 7, 26; 31, 36
    unclear) PASS; B2 K6 4 / 5 (44, 40, 28, 7; 43 at the line) PASS; B1 K10 3 / 4 (16, 22, 26) PASS → **3 of 3**. Women —
    A1 K20 4 / 5 (moving at 14.5, 146.0, 164.1, 192.5 s; at 8.9 s landing a split step) PASS; B2 K20 **2 / 5** (moving at
    145.5, 168.9 s; standing still at the line at 8.1 and 9.5 s, flagged on pose foot speeds of 1.11 and 0.83 m/s; 107.7 s
    occluded) FAIL; A2 K6 3 / 5 (17, 1, 7 mid-court; 22, 27 at the line) PASS → **2 of 3**.
    **Reading.** Every K6 moment QC saw as "at the line" is a player standing 0.6–1.1 m behind the kitchen line, read just
    past the 2.73 m edge: Answer 70's case, which SPEC v2.20 did not carry to K6 (QC's gap, Question 77) — a rule failure,
    so it returns (the exit rule takes a KPI out only for its own measurement). K10's misses are unclear views, none
    wrong. K20's two false flags are a far player on the women's hand-held, panning camera (F-v2-72; D-OWN's fixed camera
    decides it, AC-7.5).
  - **Answers (Questions 76–77), 2026-11-29:**
    - **76 → (b):** K3's evidence and `rally_ids` are its arrivals (what its n counts); the never-arrived get their own
      `…_never` evidence, longest time left first (SPEC v2.21). A rally that ended 2 s after the return is not a slow
      arrival; listing it first misled.
    - **77 → (b):** `metrics.transition_margin_m` 0.5 m on both edges of the transition zone (SPEC v2.21); K6 stays a
      default target.
- **M7 round 4 (2026-11-29, DECISIONS D34) — the coach's page, v1. The last round of M7: at its verdict the exit rule is
  final (a fix item that fails by eye for its KPI's own measurement takes that KPI out of the default targets until D-OWN
  measures it; nothing returns) and M7 closes. Two parts, two commits, each measured on its own.**
  - **A0 — the rule gaps:** Answer 76 (K3), Answer 77 (K6 margin). Report K3 / K6 per player before → after and each
    clip's fixes before → after.
  - **A — the page (SPEC v2.21, `qc/design/report_v1_reference.html`):** `#trust`; "3 điều cần sửa" as cards on the first
    screen (gap in the KPI's unit, bullet graph, moment chips, closed method note); "Điều đang làm tốt"; player cards with
    status, bullet graph, definition, no link lists; detail sections closed, print opens them; WCAG AA contrast; the
    trends page's hollow low-n points and target line.
  - **Gates:** QC's `test_m7.py` 26 / 26 on L, none skipped (QC's baseline on `8d6cc82`: 18 passed, 8 failed); every
    other acceptance and unit test that passes now. D-PUB by QC: screenshots at 1440 × 900 / 390 × 844 against the
    reference (the first screen answers "what to work on" without scrolling; nothing clipped; print to PDF readable); the
    fixes by eye at their moments (≥ 3 of 5 per item, ≥ 2 of 3 items per clip; then the exit rule, final).
  - **Guards:** AC-4.1 100 %; AC-4.7 and the D-PUB carry never worse; D-PUB events, contacts, players, rallies, ball,
    shots and technique byte-identical to round 3; `pub_score` Daytona .878 / .879, 21 of 41; budgets (`keys.py`: report
    `html.py` + `sections*.py` ≤ 900 lines, 3 `report:` keys; trends ≤ 300; technique ≤ 800 / 15; ball + event ≤ 1,750);
    women stage ≤ 132 s idle; AC-7.4 reported; `report.html` ≤ 400 kB on each D-PUB clip.
  - **After M7:** the owner records one club match on a fixed camera with names in `roster.json` (D-OWN); the coach reads
    its page and fills AC-7.5's form; that decides the targets and K20 / K10 on real footage.
  - **Verdict M7 round 4 (`6e0c0ac` A0, `8879d60` A, `19bc76b`; QC 2026-11-29, `qc/audits/m7_round4_review.json`): A0 and A
    ACCEPTED; the final eye check applies the exit rule — K20 leaves the default targets until D-OWN; K12 leaves the
    strengths. M7 CLOSES (D35).** QC paths untouched. On L: `test_m7.py` 26 / 26 with Playwright, `test_metrics` 34 / 34
    once QC updated `test_K6_transition` to v2.21 (Answer 78), `test_m6` all but AC-6.3 [OWN]. The page (W's three
    reports on L): the three fixes end at 458 px of 900 at 1440 px and the first at ≤ 518 px of 844 at 390 px; 3.1 k px
    tall closed at 1440 (13.0 k in round 3); no text under AA contrast; A4 PDF 0.30–0.37 MB; ≤ 168 kB each → **PASS**.
    **Fixes by eye at the moments, final (QC frames from the source; ≥ 3 / 5 per item):** Daytona — A1 K10 3 / 5, B1 K10
    3 / 4, A2 K20 3 / 5 (moving at 23.3, 25.2, 29.5 s; wide still stance at 27.3 and 57.0 s) → 3 of 3. Orlando — B1 K10
    2 / 4 (35, 49; 37, 46 unclear, none wrong), A2 K20 5 / 5, B2 K20 **2 / 5** (moving at 42.0, 73.4 s; still in a wide
    ready stance at 10.0 and 48.4 s; 3.9 s a small step) → 1 of 3. Women — A1 K20 4 / 5, B2 K20 2 / 5 (round 3), A2 K20
    **2 / 5** (moving at 5.7, 192.5 s; wide still stance at 14.5 and 194.4 s, 8.9 s a landed step) → 1 of 3.
    **Exit rule (final, D34):** K20's six items: three pass, three fail on their own measurement — a player in a still,
    wide ready stance (weight shifts, a landed split step) read above 0.5 m/s, near and far, fixed and hand-held camera.
    **K20 leaves the default `report.targets`** until D-OWN measures it with the coach (it stays in the cards' tables,
    labelled). K10: no moment shown wrong in 17, four unclear views → stays. **K12 leaves "Điều đang làm tốt"**: every
    strength on D-PUB is K12 at 0–3 % (three Daytona players 0 / 65–83 shots, 43 of 310 outcomes unknown): a claim no
    moment can show, from outcomes the decoder missed — it stays a fix candidate.
  - **Answers (Questions 78–79), 2026-11-29:**
    - **78 → (a):** QC updated `test_K6_transition` to v2.21 (A 0.414 s, B1 0.212, B2 0.265; shares 2/4, 2/4, 1/6, 0/6),
      derived by hand from the fixture's paths; the margin covers both of K6's numbers.
    - **79 → (c):** the trust line gives two numbers, so neither hides the other: "N / M pha đọc rõ sự kiện" (no flag
      among `identity_doubt`, `inferred`, `calibration_unlocked`, `uncertain_line_call`) and "nhận diện người chắc ở
      K / M pha" (no `low_identity_conf` either). D-PUB's first number, by your count: 36 / 60, 30 / 52, 28 / 35;
      report both per clip in the hand-back.
  - **M7 closed 2026-11-29 (D35):** AC-7.0, AC-7.1, AC-7.3 accepted; AC-7.4 reported every round; AC-7.2 deferred; AC-7.5
    opens with D-OWN. What carries: K20 and K12 as above (config and one strengths rule, the next round's A0), the trust
    line (79), F-v2-72.
- **The customer run (QC, 2026-11-29, DECISIONS D36; `qc/audits/stage_run_daytona.json`).** One D-PUB video treated as a
  customer's: `pirates-daytona` (15:32, 59.94 fps), from its raw file on the owner's PC (GTX 1650), every step as an
  operator would run it today, with the leave-one-clip-out scorer and QC's roster; nothing reused from earlier runs.
  - **Steps and time:** `pba analyze` 9,313 s (detection 6.1 fps, GPU 17 % busy: decoding-bound) — the court calibration
    did not lock, so the operator must open `pba review`, click the court and re-run with points (QC used its hand-read
    points) → reanalyze 719 s → `pba pose --technique` 764 s → reanalyze 220 s → keyframes 554 s → clips 636 s → report 2 s →
    qc 12 s: **3 h 24 min for 15.5 min of play, seven commands and one manual step.** QC joined the 52 overlay clips into
    one 7:40 film (2 s, no re-encode).
  - **Results against the frozen runs QC measured all along:** same players table; events 570 vs 582; the score probe
    passes its round-8 gate (end matched .854, one per point .879) and names the winner on 25 / 41 points (frozen run 21 /
    41) — the winners differ on 16 of 52 rallies between two runs of the same video. The page's fixes (D35's config: K20
    out, K12 out of the strengths): A1 and B1 pop-ups (QC confirmed both at their moments in round 3) and B2's kitchen
    arrival 4.45 s (QC: 3 of 5 moments show a slow walk-in; one, rally 20, a player 0.1 m outside the 2.73 m edge).
    A fix chip opens its clip at the moment in Chromium (H.264 decoded, playing from 9.3 s).
  - **What a viewer sees in the film:** rings and ids on the right players, the minimap, landing marks, the ball's trail —
    and two things that cost trust: the estimated score panel beside the broadcast's own scoreboard, disagreeing; a trail
    drawn as a straight line across the court through a track gap.
- **After M7, round 1 (2026-11-29, DECISIONS D36) — the customer run in one command. Two commits, each measured.**
  - **A0 — D35 and Answer 79 (SPEC v2.22):** default targets without K20; K12 `strength: false` and the rule; the trust
    line's two numbers.
  - **A — the run (SPEC v2.22):** `pba run` (one command, timed stages in `run_summary.json`, a clear stop and resume when
    the calibration does not lock, no detection twice); `write_reel` → `xem_ca_tran.mp4` + chapters, the report's top link
    and rally links; the overlay's score only when corrected; the trail broken at gaps.
  - **Measure only (no gate this round):** where analyze's 9,313 s go (decode vs inference vs tracking) and what hardware
    decoding (`--hw-decode`, as `pose` has) would save; report it in the hand-back.
  - **Gates:** QC's `test_m7.py` 31 / 31 on L, none skipped (QC's baseline on `1c6a6d2` + this commit: 26 passed, 3 failed,
    2 skipped); every other test that passes now. On the owner's PC: `pba run` on `pirates-daytona` from the raw file
    with QC's points and roster, `run_summary.json` in the hand-back; QC checks the film (no score panel, no trail across
    a gap on 10 sampled rallies) and the page at 1440 / 390 px.
  - **Guards:** D-PUB events, contacts, players, rallies, ball, shots, technique byte-identical to M7 round 4 (`reanalyze`
    path); `pub_score` Daytona .878 / .879, 21 of 41 on the frozen run; budgets (`keys.py`); `test_m4`'s five carried
    values unchanged.
  - **Verdict (QC, 2026-11-30; `qc/audits/after_m7_round1_review.json`): A0, A ACCEPTED.** On L: `test_m7.py` 31 / 31
    (Playwright, none skipped); `test_m7` + `test_metrics` + `test_m6` 105 passed, 1 skipped (AC-6.3 [OWN]); ruff clean.
    The film of the builder's `pba run` (`runs/r1run`, 459.0 s, 52 chapters), checked by eye at 10 chapters (rallies 1, 15,
    20, 23, 24, 29, 35, 37, 43, 45): the panel shows "Pha N" only and matches the chapter, no score panel, no trail drawn
    across a gap. The page: `a#xem-ca-tran` before the first section; 52 / 52 `pha-bong` links within 0.05 s of
    `xem_ca_tran.json`; `#trust` 52 / 30 / 9; fixes A1 K10 .64, B2 K3 4.45 s, B1 K10 .33; strengths B2 K1, A2 K6, A1 K6.
    Reported by the builder, not re-run by QC: `run_summary.json` total 12,236 s, a re-run reuses every stage in 2.2 s,
    exit 3 without points; D-PUB tables byte-identical to M7 round 4 (21 / 21); `pub_score` frozen .878 / .879, 21 / 41.
    **Measure (kept as a finding):** detection is thermally bound on the owner's laptop GPU (92 °C, 737 MHz mean);
    hardware decoding is slower (10.9 → 6.9 frames/s) — the time is a hardware choice for the club (D37), not code.
    **Winners, decomposed by QC (`qc/probes/m3/pub_winner_causes.py`, Daytona `r1run`, tables only):** right 25 / 41; of
    the 16 wrong, **7 `last_flight`** (the rally is cut at its last contact, `end_gap` 0, while the detector still sees the
    ball 18–68 times in the next 2.5 s: the last flight is never judged — points 137.0, 259.1, 462.0, 478.1, 565.7, 580.7,
    804.8 s), 5 `end_call` (3 of 4 double bounces credit the wrong team; one net; one service fault), 1 `ball_lost`, 1
    `no_rally`, 1 `inferred`, 1 other. By end reason: out 4 / 4, net 6 / 7, double bounce 1 / 4, service fault 1 / 2,
    unknown 13 / 23.
  - **Answers (Questions 80–83), 2026-11-30:**
    - **80 → (b):** K20 returns to the default targets with `verified: false` (SPEC v2.23): its card row shows the value,
      `data-status="unverified"`, no bullet, "chưa kiểm chứng"; never a fix or a strength; trends keep it, labelled. The
      round-4 verdict said it stays in the cards labelled; QC's v2.22 config line dropped the row instead — QC's gap.
    - **81 → (b):** identity-sure also needs no `inferred` (a rally nobody saw has no identity to be sure of).
    - **82 → (a):** approved: video copied from each clip's time 0, audio re-encoded AAC 128 kb/s; SPEC v2.23 words it.
    - **83 → (b):** the limits are config (`overlay.trail_max_gap_frames` 3, `overlay.trail_max_jump_px` 150) and the gap
      counts processed frames (× `video.frame_stride`); `interp` rows no fit replaced stay out, as built.
- **After M7, round 2 (2026-11-30, DECISIONS D37) — video first. Two commits (A0 + A, B), each measured.**
  - **A0 — Answers 80–83 (SPEC v2.23).**
  - **A — "Xem lỗi", the guided review (SPEC v2.23, `report/player.py`).**
  - **B — vertical clips `pba share` (SPEC v2.23, `report/share.py`), a stage of `pba run`.**
  - **Measure only (no gate):** confirm QC's 16 wrong Daytona winners on the frames (`pub_winner_causes.py` on `runs/r1run`):
    per point, the cause as you see it, and for each `last_flight` point where the ball went after the last contact (net /
    out / landed in and not returned / unclear) and whether the ball table holds that bounce or net. This aims round 3.
  - **Gates:** QC's `test_m7.py` 39 / 39 on L, none skipped (QC's baseline on `bf8887e` + this commit: 30 passed, 7
    failed, 2 skipped — the new tests); every other test that passes now; budgets (`keys.py`: player ≤ 300, share ≤ 250 /
    3 keys, overlay 2 keys, report ≤ 900 / 3). On the owner's PC on `runs/r1run` (no new detection: `pba run` reuses the
    stages): `report.html` with the player, `share/` with five clips, the times of the report and share stages in the
    hand-back; QC checks the player in Chromium on 3 fixes and the five vertical clips by eye (the play inside the window,
    no jerk, nothing burned in but the overlay).
  - **Guards:** D-PUB events, contacts, players, rallies, ball, shots, technique byte-identical to M7 round 4 (`reanalyze`
    path); `pub_score` Daytona .878 / .879, 21 of 41 on the frozen run; `test_m4`'s five carried values unchanged; at
    `video.frame_stride` 1 the trail joins exactly what `45d17d4` joins (the film need not be re-rendered).
  - **Verdict (QC, 2026-11-30; `qc/audits/after_m7_round2_review.json`): A0 + A, B ACCEPTED.** On L: `test_m7.py` 39 / 39
    (Playwright, none skipped); unit 707 passed; `test_m7` + `test_metrics` + `test_m6` 113
    passed, 1 skipped (AC-6.3 [OWN]; the full acceptance suite is the builder's, 360 passed, 5 carried `test_m4` failures); ruff clean; `keys.py` OK (player 162 / 300, share
    166 / 250, report 888 / 900). **The player on the real page** (`runs/r1run`, the builder's gate run; Chromium on L):
    three `button.review` (5 / 5 / 4 moments); the first fix played its five moments in order, each window s ± 1.5 s
    twice (2.mp4 7.8 → 10.8 s, twice; then 7.mp4, 26.mp4, 31.mp4, 36.mp4), and stopped after the last; ← / → and 0.5×
    (kept across clips and fixes); Esc closes and pauses; no console error; at 390 px the dialog is 354 px wide, no
    page-wide scroll. **The five vertical clips** (rallies 43, 7, 44, 31, 30; H.264 1080 × 1920 59.94 fps + AAC, 22.6 /
    22.1 / 23.0 / 17.2 / 11.9 s, each 8 frames by eye): the ball and the players near it inside the window, the
    overlay's trail, rings, ids and landing marks drawn; the overlay's minimap and "Pha N" panel cut at the right edge
    (seen in 43, 44, 31, 30 — Question 85); the broadcast's own scoreboard at the top left in some frames (the source's,
    as in the clips). Reported by the builder, not re-run by QC: D-PUB tables byte-identical, 21 / 21; `pub_score`
    .878 / .879, 21 / 41; trust 52 / 30 / 8 (rally 52 inferred, Answer 81); gate run report 1.6 s, share 122.3 s.
    **QC finding F-v2-74:** the player plays the plain clips, so on a frame with four players the coach cannot tell
    which one is "A1", and the dialog never says whose fault it is (caption "1 / 5 · pha 2 · 0:28") — round 3.
    **The winners on the frames** (the builder's table, `docs/AFTER_M7_ROUND2_EVIDENCE.md`): of QC's 7 `last_flight`
    points only 3 are a last flight nobody judged (137.0, 478.1, 565.7); a missed contact or a dead-ball touch decides 7
    of the 16; QC's table-only cause overstated the last flight — F-v2-73 is re-aimed at the rally's end.
  - **Answers (Questions 84–86), 2026-11-30:**
    - **84 → (b):** a fix without evidence moments links each rally's clip at the rally's start (`#t=` t_start − the
      clip's start) and its moments equal those links (SPEC v2.24; `test_v2_24_fix_without_evidence`).
    - **85 → (b):** a share clip is drawn from the plain clip with the overlay's marks inside the window and no minimap,
      "Pha N" inside the window (bottom left); `report/share.py` ≤ 320 lines, reusing `overlay.Scene` (no copy).
    - **86 → (b), later:** engine work waits for the club's footage (D38); when it resumes it starts with the rally's end
      (contacts after the table's last one, dead-ball touches), then the last flight, measured on D-PUB and D-OWN.
- **After M7, round 3 — version 1.0.0, the app (2026-11-30, DECISIONS D38). Commits: A0, A, B, then the pull request.**
  - **Hypothesis:** a coach installs the product once and analyses a match without a terminal: pick the video, click
    the court on one frame, start, come back to the page, the film and the clips. The engine is unchanged.
  - **A0 — Answers 84–85 and F-v2-74 (SPEC v2.24).**
  - **A — the app:** `run_progress.json` and keep-awake in `pba run`; `pba doctor`; `pba app` (`pickleball_analysis/app/`).
  - **B — packaging:** version 1.0.0 and `pba --version`; `models/MANIFEST.json`; `requirements.lock`; `install.ps1`;
    `README.md` and `docs/USER_GUIDE_VI.md` in Vietnamese for the club; `CHANGELOG.md`; `.github/workflows/ci.yml`.
  - **C — the pull request `v2` → `main`** ("Pickleball Analysis 1.0.0"; body: the CHANGELOG, the gates below, the
    evidence doc), opened by the builder with `gh` when it is installed and signed in on the PC, else by QC; its CI green.
    QC merges it after the verdict with a merge commit (never squash or rebase); no tag.
  - **Gates:** QC's `test_m7.py` (40) and `test_app.py` (8) all pass on L, none skipped (baseline on `b8f52b1` + this
    commit: test_m7 36 passed, 4 failed; test_app 3 failed — version, doctor, installer — and 5 skipped until the app
    exists); unit tests and ruff clean; `keys.py` (app ≤ 700 lines / 3 `app:` keys, doctor ≤ 150, share ≤
    320, report ≤ 900 / 3); CI green on the pull request. **On the owner's PC**, before anything else: free disk
    reported (≥ 15 GB needed, else stop and ask). Then `install.ps1` into a fresh folder from a fresh clone of `v2`
    (the uv cache may be reused): its time and `pba doctor`'s lines; from the desktop shortcut only, a new match on
    `data/test.mp4` (pick the video, click the court, start, close the browser, reopen, open the page, the film, the
    share clips): the clicks and the times. `pba app` left running on that library for QC's check in Chrome; QC then
    stops it and deletes the install folder and the test library (logs kept).
  - **Guards:** no file of the engine changes (`git diff --stat b8f52b1..` touches none of `detect/`, `track/`,
    `events/`, `physics/`, `metrics/`, `technique/`, `calib/`); D-PUB tables byte-identical to M7 round 4 (21 / 21);
    `pub_score` Daytona .878 / .879, 21 / 41 on the frozen run; `test_m4`'s five carried values unchanged.
  - **Verdict (QC, 2026-12-01; `qc/audits/after_m7_round3_review.json`): A0, A, B, C ACCEPTED — version 1.0.0; the pull
    request #1 `v2` → `main` merged by QC at its green head `a00d14a` with the merge commit `0eb7ca8`
    (2026-12-01; `main`'s tree equals `a00d14a`) (D39).** On L: `test_m7.py` + `test_app.py`
    48 / 48 (Playwright, none skipped); ruff clean; `keys.py` OK (app 700 / 700, doctor 112 / 150, share 187 / 320, player
    173 / 300, report 896 / 900); `pba --version` "pba 1.0.0". CI on the pull request's head `5ca4aad` (Ubuntu 24.04, CPU
    torch): ruff, 735 unit tests, QC's 48 acceptance tests, none skipped — green after two builder fixes (the runner pinned
    off Ubuntu 26.04, where Playwright 1.58 cannot install Chromium; a match id taking the video's name from either path
    separator). Engine folders untouched since `b8f52b1` (`git diff --stat`: none). **On the owner's PC, by QC from the
    real desktop (not the Claude app's container):** the app the builder left (port 59199) served the library in Chrome:
    the library row, the report through `/files` (its relative clip links play by the cookie, Question 93), the film and a
    clip seek; then, that app stopped, **the desktop shortcut started the app cold** (01:11, a new port, the library
    served; a stale `.pba_app.json` after a killed app is ignored); "Trận mới" opened `data/test.mp4` by a pasted path
    (640 × 360 · 4 phút · 29.97 khung/giây) and showed the court step (frame, guide, loupe). Not done by QC: a run from the
    app (the builder's: `data/test.mp4`, court 1.20 / 2.48 px, 503.7 s, the page, the film and five share clips). Reported
    by the builder, not re-run by QC: unit 735; the full acceptance suite 368 passed, 17 skipped, 5 carried `test_m4`
    failures; D-PUB tables byte-identical 21 / 21; `pub_score` .878 / .879, 21 / 41; the fresh install 0.6 min with a warm
    uv cache, `pba doctor` "sẵn sàng"; torch 2.6.0 + cu124 against 2.14.1 + cu126 on `data/test.mp4`: detections within
    0.01 px, equal events. **QC findings:** F-v2-75 the court step of "Trận mới" carries the review page's controls and
    words (three frame pickers — slider, list, frame number — a "Mở video gốc" file box, "Camera được giải khi chạy lại
    bằng points.json"); the library row names its clips "Clip chia sẻ, Clip 2 … Clip 5". The owner's first double-click
    (11-30 19:56) closing at once stays unexplained: Question 92.
  - **Answers (Questions 87–93), 2026-12-01:**
    - **87 → keep names-only, renamed:** the page's names go to `<id>/names.json` (`{"A1": name, …}`), never a file named
      `roster.json` that `--roster` refuses; the report reads names from `names.json` as from a roster. Clicking each player
      as an anchor waits for D-OWN.
    - **88 → 6 px:** "Dùng sân này" needs mean ≤ `calib.manual_max_mean_px` (6 px), the limit the run itself applies; the
      8 px of SPEC v2.24 is replaced.
    - **89 → keep `pid`:** `run_progress.json` carries `pid`; `started` keeps its UTC offset (API_CONTRACT).
    - **90 → yes, next round:** the run's orchestration moves out of the tables' code digest, so progress and packaging
      edits never remake a match's tables; `config.py` stays in.
    - **91 → keep torch 2.6.0 + cu124** (the widest driver support for a club PC), checked next round on real footage:
      detections of Daytona's first 3 minutes under the installed `.venv` against the saved ones; if any event differs,
      cu126 becomes the install's torch.
    - **92 → a log and a console that stays:** `pba app` writes `<library>/app.log` (start, the url without its token,
      stop, any traceback; rotated at 1 MB); an error before serving keeps the console open ("Nhấn Enter để đóng"); a
      start that finds the app running says so and waits 3 s. QC's cold start from the real desktop worked (above).
    - **93 → accept the cookie** (`pba_t_<port>`, HttpOnly, SameSite=Strict, Path=/; pages and files only, never the API).
- **After M7, round 4 (2026-12-01, DECISIONS D39) — the report on the owner's design. Commits: A0, A, B; then a pull request.**
  - **Hypothesis:** the coach and the club get the owner's report — the prototype `qc/design/report_v2_prototype.pdf` on
    screen and printed — with every number, link and check of 1.0.0 unchanged.
  - **A0 — Answers 87–93 (SPEC v2.25):** `names.json`; the 6 px court limit; `pid` in the contract; the orchestration out
    of the tables' digest; `app.log`, the console that stays, the reuse message.
  - **A — the report's look (SPEC v2.25):** order, cover, tokens, Open Sans embedded (from `@fontsource/open-sans` 5.x,
    OFL, the WOFF2 subsets latin / latin-ext / vietnamese), components, print pages 960 × 540 pt with the running header;
    `report/report.css`, `report/cover.svg`, `report/fonts/`; `trends.html` on the same style.
  - **B — the app:** the same tokens and font; the court step as SPEC v2.25 (F-v2-75); the clip labels.
  - **Measure only (Answer 91):** detections of Daytona's first 3 minutes (the source already on the PC) under the
    installed `.venv` (torch 2.6.0 + cu124) against the saved ones: boxes paired, the largest corner difference, events.
  - **Then:** a pull request `v2` → `main` "Pickleball Analysis 1.1.0" (the version, the CHANGELOG), CI green; QC merges
    it after the verdict with a merge commit.
  - **Gates:** QC's `test_m7.py` (42) and `test_app.py` (11) all pass on L, none skipped (baseline on `a00d14a` + this
    commit: test_m7 35 passed, 7 failed; test_app 8 passed, 3 failed); unit tests; ruff; `keys.py` (report ≤ 1,000 / 3,
    `report.css` ≤ 600, app ≤ 800, the rest as before); CI green, with `pypdf` among its test tools. **The look, by QC's
    eye:** the builder's Daytona report (`runs/r1run`, re-rendered) printed to PDF by Chromium, page by page beside the
    prototype's 19 pages; and on screen at 1440 and 390 px. The page stays one offline file (fonts inlined; its size in
    the hand-back).
  - **Guards:** no engine file changes; D-PUB tables byte-identical to M7 round 4 (21 / 21); `pub_score` Daytona .878 /
    .879, 21 / 41; `test_m4`'s five carried values; every v2.19–v2.24 report test unchanged except the three v2.25 replaces
    (the order, the first screen, the closed details).
  - **Verdict (QC, 2026-12-03; `qc/audits/after_m7_round4_review.json`): A0, A, B ACCEPTED — release 1.1.0; the pull
    request #2 merged by QC at its green head `66fb770` with the merge commit `09d29aa` (2026-12-03; `main`'s tree
    equals `66fb770`) (D40).** On L: `test_m7.py` + `test_app.py` 53 / 53
    (Playwright, none skipped); ruff clean; `keys.py` OK (report 961 / 1,000, report.css 265 / 600, app 787 / 800);
    `pba --version` "pba 1.1.0". CI on the head `32efa9e`: ruff, 744 unit, QC's 53 acceptance, none skipped. Engine
    untouched since `b8f52b1`. **The look, by QC's eye** — the builder's Daytona print (21 pages, 960 × 540 pt) beside
    the prototype's 19, page by page, and the page on screen at 1440 and 390 px (no page-wide scroll, no script error):
    the design is the prototype's — cover, tokens, Open Sans, the cards, the bullets, the gradient bars, the rally strip,
    the court diagrams, the tables, the running header and the foot. **Where the print still differs (F-v2-76):** (1)
    every type is about 15 % smaller than the prototype's — cover title 54 / 66 pt, subtitle 16 / 18.8, section titles 22
    / 24, tables 8 / 9.4, running header 7.5 / 8.2 — so many pages end half empty; (2) "Điều đang làm tốt" takes its own
    page, where the prototype keeps it under the fixes with "Cách chọn 3 điều này" after it (QC's v2.25 "every section
    from a new page" caused it); (3) the player cards take two pages (rows 9.8 pt bold, labels wrapping) against one; (4)
    a continued table or card grid starts its next page without the section title, which the prototype repeats; (5)
    "Cách đo" has no green title bar. Reported by the builder, not re-run by QC: unit 744; the full acceptance suite 371
    passed, 19 skipped, 5 carried `test_m4` failures; D-PUB tables byte-identical 21 / 21; `pub_score` .878 / .879, 21 /
    41; Answer 91: torch 2.6.0 + cu124 on Daytona's first 180 s — 160,541 / 31,507 / 88 boxes on both, the largest
    corner difference 0.01 px (the two-decimal rounding), 135 / 135 events identical; the install updated, `pba doctor`
    ready; `r3clone` deleted.
  - **Answers (Questions 94–96), 2026-12-03:**
    - **94 → done by QC:** the test reads its child's output as UTF-8 (`encoding="utf-8"`), and never pipes the first
      app's output it does not read.
    - **95 → done by QC:** SPEC's CLI line and API_CONTRACT name no version: one release in `pyproject.toml`,
      `__version__`, `pba --version` and the top of `CHANGELOG.md`.
    - **96 → (b), round 5:** no token in any address the user sees: a request carrying `?t=` gets the cookie and a 303 to
      the same address without `t`; the library's links carry no `t`; the API keeps its header. A printed address then
      shows nothing secret, whatever Chrome's header option.
- **After M7, round 5 (2026-12-03, DECISIONS D40) — the print as the prototype; release 1.1.1. Commits: A, B; then a pull request.**
  - **Hypothesis:** the printed report is the owner's prototype page for page (F-v2-76) and no address the user sees
    holds the session token (Answer 96); nothing else changes.
  - **A — the print (SPEC v2.26):** the prototype's type sizes; the strengths with the fixes; the player cards on one
    page; "Cách đo" titled; continued pages titled. **B — Answer 96:** the redirect to a token-free address.
  - **Then:** release 1.1.1 (CHANGELOG), the install updated, a pull request `v2` → `main`, CI green; QC merges it.
  - **Gates:** QC's `test_m7.py` (43) and `test_app.py` (12) all pass on L, none skipped (baseline on `66fb770` + this
    commit: test_m7 42 passed, 1 failed; test_app 10 passed, 2 failed); unit tests; ruff; `keys.py` (no cap moves); CI
    green. `check_print_like_prototype` (in `test_m7.py`) passes on the builder's Daytona print (`runs/r1run`, report
    stage only) — QC checked it passes on the prototype's own PDF and fails on 1.1.0's (50 findings); that print has 19
    pages; QC compares it with the prototype page by page again.
  - **Guards:** no engine file changes; D-PUB tables byte-identical (21 / 21); `pub_score` .878 / .879, 21 / 41;
    `test_m4`'s five carried values; the screen look of 1.1.0 unchanged at 1440 and 390 px.
  - **After this round:** no further work on the public footage. The next rounds start from the club's own videos
    (D-OWN, D40): each video a customer sends goes through the app; QC reads its `run_summary.json`, `qc.json` and the
    page, and what fails or reads wrong becomes the next round.
  - **Verdict (QC, 2026-12-04; `qc/audits/after_m7_round5_review.json`): A, B ACCEPTED — release 1.1.1; the pull request
    #3 merged by the owner's account at its green head `e3e8fd8` with the merge commit `4d18710` (2026-12-03 14:55 UTC;
    the remote `v2` branch, deleted with the merge, re-created by QC at `4d18710`) (D41).** On L: `test_m7.py` +
    `test_app.py` 55 / 55 (Playwright, none skipped); ruff clean; `keys.py` OK (report 978 / 1,000, report.css 317 / 600,
    app 799 / 800); `pba --version` "pba 1.1.1". CI on the head `e3e8fd8`: green
    (https://github.com/vansyson1308/pickleball-analysis/actions/runs/47061337703). QC paths and the engine untouched.
    **The print, by QC's eye and by rule:** the builder's Daytona print (`runs/r1run/report_print.pdf`, 19 pages, 960 ×
    540 pt) gives `check_print_like_prototype` **0 findings**; beside the prototype's 19 pages (pages 1–6, 13–15, 19 side
    by side) it is the prototype — type sizes, the fixes and the strengths on page 3, the four player cards on one page,
    the continued pages titled. Differences that stay (not findings): the cover's net is a plain line (the prototype draws
    a mesh); "Kỹ thuật" shows "không lùi ngửa" as its second card and "Chất lượng dữ liệu" splits "Đọc" into "Sự kiện" and
    "Người" — the data's own choices, both clearer than the prototype's sample. F-v2-76 closed. By the builder, not
    re-run by QC: unit 746; D-PUB tables 21 / 21 byte-identical; `pub_score` .878 / .879, 21 / 41; the screen at 1440 / 390
    px 0 differing pixels against 1.1.0.
  - **Answers (Questions 97–98), 2026-12-04:**
    - **97 → (a):** QC updated `test_v2_25_print_pages`: a section that SPEC v2.26 prints on another's page
      ("Điều đang làm tốt" on the fixes' page) needs its title on the page its host starts, after the host's title in
      reading order; every other section still starts a page. QC checked the new test on both orders (passes) and the old
      one on the honest order (fails). The builder sets `order` equal to the grid row (the strengths' title after the
      fix cards and the hint), so copy, search and a screen reader meet the page as it looks (M8 round 1 A0, SPEC v2.27).
    - **98 → keep the console line; the cookie outlives a browser restart; a 403 page that says what to do.** The
      console and `.pba_app.json` are the user's own machine: whoever reads them can already run the app, and the token
      changes at every start, so the line stays. The cookie gets `Max-Age=2592000` (30 days): a tab reopened after the
      browser restarts, while the same app runs, opens; after the app restarts the old cookie no longer matches and the
      page asks to start again. A page or file refused for its token answers **403 with a short Vietnamese HTML page**
      (no token in it): "Phiên làm việc đã hết. Mở lại Pickleball Analysis từ biểu tượng trên màn hình Desktop (hoặc địa
      chỉ trong cửa sổ của ứng dụng)." The API keeps its JSON 403. A click on the start address from another web site
      stays refused (SameSite=Strict is the point); blocked cookies for 127.0.0.1 meet the same 403 page. QC's `test_app.py`
      gains the cookie's lifetime and the 403 page (M8 round 1 A0).
- AC-7.0 M7-lite (ships with M4): `clips/` for every rally + `clips/index.json`; **overlay variant of each clip** (ball trail, landing marks, player ids, score, minimap — D15) alongside the plain clip; `report.html` with the rally list and clip links; `pba review` roster + identity fixes (AC-2.5). QC checks 10 overlay clips by eye: ball trail on the ball, ids on the right players, landing marks where the ball lands.
- AC-7.1 `pba report` produces a single offline-viewable `report.html` (no external network requests), Vietnamese labels, all sections of SPEC §5.10 v2 in that order, "3 điều cần sửa" with evidence clips; QC screenshot review at 1440 px and 390 px widths shows no broken layout.
- AC-7.2 `annotated.mp4` plays, overlays correct IDs/score (QC frame review) — lowest priority, after AC-7.1.
- AC-7.3 `pba trends` over ≥ 2 match dirs produces `trends.html` + `trends.csv`.
- AC-7.4 W end-to-end runtime **reported** per clip with seconds per stage (D18: not a gate for v1; 2026-11-10 baseline on W: 5.9–10.8× video duration, detection 7.7–8.9 frames/s). Cheap wins are taken (stride for 50/60 fps person detection, no analysis without calibration); a ≤ 3× target returns when the deployment hardware is chosen.
- AC-7.5 [OWN] Coach review: the owner/coach reads the report of one D-OWN match and answers QC's 5-question form (QC_PROTOCOL §5); any KPI the coach cannot interpret or does not trust is a finding.

## M8 — A customer's video in, the report on a phone (DECISIONS D41; plan `qc/research/m8_upload_mobile_2026-12.md`)
The owner's direction of 2026-12-04: the app works and looks right on a phone, and the input is one upload — a rally or
a full match — that yields the PDF and the HTML report with its overlay clips. One hypothesis per round; the later
rounds' full gates are written when each round is set.
- AC-8.1 Ingest (R1, SPEC v2.27): any video a phone or camera makes becomes `source.mp4` + `ingest.json` with the seven
  capture checks and a Vietnamese reason for every warn / fail; a conformant file is copied, its packets unchanged.
- AC-8.2 The job (R1): `pba job` takes `job.json` to `outputs.json` with `status.json` at every step, resumable, no hand
  when the court is given or found.
- AC-8.3 The PDF without a browser (R1): `pba print` / the job writes `report.pdf`; SPEC v2.26's print rules hold.
- AC-8.4 Speed (R2, DECISIONS D42: speed first): a 30-minute match's report within minutes of the upload's end on one
  modern GPU (TensorRT FP16, less work per frame, detection fanned out, no re-encoding for overlays), measured per stage
  and per model on the club PC and on a rented GPU, the tables within the D-PUB guards; the infrastructure follows.
- AC-8.5 The report on a phone (R3): at 360–430 px no sideways scroll, targets ≥ 44 px, the clips inline and
  full-screen with overlays drawn by the page, a fast first view on throttled 4G.
- AC-8.6 From the camera to the student (R4, D43): one job per recording, the student gets a private link with a
  download window (the report online, the PDF, the rally clips as MP4, the offline package); when they confirm the
  download or the window ends, everything of the job is deleted. Accounts, payment and public sign-up wait for the
  owner's choice of a public service (`qc/research/m8_upload_mobile_2026-12.md` §9).
- AC-8.7 The court without clicks (R5): automatic calibration on D-PUB and new clips within QC's points' bound, refusing
  rather than guessing.
- AC-8.8 One rally (R6): a rally clip gives a rally report (shots, hitters, overlay, technique) as the match tables do.
- AC-8.9 Head-to-head: on 3–5 games (existing clips first, club games when they exist), our tables against PB Vision's on QC's
  truth (rallies, shots, winner, score, serve / return depth, third-shot type). No public accuracy claim before it.

- **M8 round 1 (2026-12-04, DECISIONS D41) — a phone's video in, the whole deliverable out without a hand. Commits:
  A0, A, B, C (one each); no release, no pull request this round.**
  - **Hypothesis:** every video a customer can send (HEVC, AV1, 10-bit HDR, variable rate, a rotation tag, 4K, 120 fps)
    becomes a clean input or a clear Vietnamese reason why not, and one command then makes the HTML, the PDF and the
    clips with no hand when the court is given or found; nothing in `pba run` changes.
  - **A0 — Answers 97–98 (SPEC v2.27):** page 3's `order` = its grid rows; the cookie's `Max-Age`; the 403 page.
  - **A — `pba ingest` (SPEC v2.27).** **B — `pba job`.** **C — `pba print`** (and the job's PDF).
  - **Gates (L, QC):** QC's `test_m8.py` (12), `test_app.py` (13) and `test_m7.py` (43) all pass on L, none skipped
    (baseline on this commit: test_m8 1 failed, 11 skipped; test_app 12 passed, 1 failed; test_m7 43 passed); CI runs
    `test_m8.py` too; unit tests; ruff; `keys.py` (ingest ≤ 400 lines / 12 keys, job + PDF ≤ 300, app ≤ 840, the rest
    unchanged). QC proved the tests passable with a scratch reference implementation (not committed).
  - **Evidence (W, the builder; `docs/M8_ROUND1_EVIDENCE.md`):** (1) **the phone matrix** — from Daytona's own source
    (private, never committed), five 60 s variants made with ffmpeg: HEVC 10-bit HLG 1080p60, a −90° rotation tag,
    variable rate (one frame in five dropped), 3840 × 2160 at 60, 25 fps; plus a 12 s single-rally cut and the 640 ×
    360 `data/test.mp4`: each one's `ingest.json` (verdict, every check's level and value, seconds) and its court check
    against the untouched source's; (2) **the M8 footage set** (D43: `qc/fixtures/pub/m8_manifest.json`, 12 CC BY videos — Vietnamese venues, elevated
    and low cameras, indoor / outdoor, singles, 24 / 30 / 60 fps, a fence in front, a long rec session): downloaded at
    1080p without the analysis step (disk: report the sizes), then `pba ingest` on each — every check and message as a
    customer would read them, the seconds; plus D-PUB and `data/test.mp4`; (3)
    **the job end to end on Daytona's full source:** first without `court_points` (does the automatic court pass the
    6 px bound, and its error against QC's points), then with QC's points: `done`, `outputs.json`, `report.pdf` with
    `check_print_like_prototype` = [], the status file's states in order, the seconds per step. Daytona's source is AV1,
    so the job re-encodes it: report its events, rallies and `pub_score` against `runs/r1run` (a measure of what one
    H.264 CRF 18 pass costs, not a gate), and the ingest seconds; (4) the pages of that PDF beside the browser's print
    of the same `report.html`: identical page count and text; (5) **the speed baseline for R2 (D42)** — on that job:
    seconds per step and per stage, the detection's milliseconds per frame per model, decode frames/s, GPU clock,
    temperature and use (as after-M7 round 1's "where analyze's time goes"), the GPU's name and driver.
  - **Guards:** no engine or `pba run` change; the D-PUB tables byte-identical (21 / 21) under `pba reanalyze`;
    `pub_score` .878 / .879, 21 / 41; `test_m4`'s five carried values; the screen look of 1.1.1 unchanged at 1440 /
    390 px (A0 changes the print's reading order only).
  - **After this round:** R2, speed (AC-8.4).
  - **Verdict (QC, 2026-12-05; `qc/audits/m8_round1_review.json`): ACCEPTED (D44).** Commits A0 `1328699`, A `6c22fc2`,
    C `17d71fb`, B `224bbaf`, evidence `92e43b9`, `e6cd641`. On L: `test_m8` 12 / 12, `test_app` 13 / 13, `test_m7`
    43 / 43 (68 passed, none skipped); ruff clean; `keys.py` OK (ingest 294 / 400, 12 / 12 keys; job + PDF 297 / 300;
    app 808 / 840). CI green on `92e43b9` (https://github.com/vansyson1308/pickleball-analysis/actions/runs/47408599974).
    QC paths and the QC sections of CURRENT untouched. The engine untouched; `stages.py` lists the three new files outside
    every digest and `ingest` among the after-run settings (Question 101: the tables' digest moves once). Evidence
    read in full: (1) the 7 phone variants normalised, court 8 / 8 on each; (2) 12 downloads 7.48 GB, 16 ingests — every
    fail is `stable` alone, and on the 9 videos whose picture is still the keypoint rule fails 6: **a defect of QC's rule,
    not of the build** (Answer 103); (3a) the automatic court off by 59.7 px on Daytona, rightly refused → `needs_court`;
    (3b) with QC's points the job ends `done`, PDF 19 pages, 0 findings, 5,941 s = 6.4 × the video; one rally per point
    .879 → .788 against `r1run` (a measure; Answer 106); (4) the PDF's text identical to the browser's print; (5) the
    speed baseline: analyze 80 % of the run, persons model 39.4 ms / frame, ball model 31.9 ms, the GPU at 832 MHz and
    92 °C. Guards (builder): D-PUB 21 / 21 byte-identical under `pba reanalyze`, `pub_score` .878 / .879, 21 / 41, the
    1.1.1 screen 0 px. Not verified by anyone: a real phone's own HEVC / HLG file.
  - **Answers (Questions 99–106), 2026-12-05:**
    - **99 → (a)** the refined median (5 % or 1.5 ticks) stands; SPEC v2.28 writes it.
    - **100 → (b) + (c):** variable when more than 1 % of the intervals are off 1 / nominal by more than **10 %** of it
      or 1.5 ticks, whichever is larger (a 30 → 25 switch is 20 % off; a millisecond time base's 33 / 34 ms jitter is
      1–2 %); interlaced video (`field_order` other than progressive / unknown) is re-encoded deinterlaced (`bwdif`, one
      frame per frame), and `src.interlaced` says so. QC's `test_m8` adds both (a real 30 → 25 file and a 1080i file:
      OpenCV cannot even convert the latter's frames).
    - **101 → (a).** **102 → (a)**, SPEC v2.28 corrects the wording (`court.kp_conf`, `court.min_kps`; the twelve keys
      are the checks' limits and the output's settings).
    - **103 → (b), refined: `stable` reads the picture.** The samples where the court is found, grey, scaled to 640 px
      wide, phase-correlated pairwise (Hanning window); a pair is the same view when its response is ≥ 0.1 and its shift
      ≤ 3 % of the diagonal. The reference is the sample with the most same-view partners (earliest on a tie); `value` is
      the largest shift among its same-view samples; `others` the found samples not in its view. Level: **fail** when
      `others` ≥ 2 (the camera moved, or an edited video), **warn** when `others` = 1 (a cut) or `value` > 1 %, **ok**
      otherwise; skip below two found samples. QC checked it on L: a still picture 0.01 %, a 2 %/s pan fails, the
      broadcast clip 0.04 %, a 30 → 25 file 0.05 %; QC's `test_m8` adds a still, a pan, and a still picture whose view
      jumps ~16 % at one / two samples (warn / fail — the keypoint rule passed the one-sample jump as ok). Your
      table predicts the 9 still pictures ok (≤ 0.20 %), ts-vn-final and craig-vn-exhibition fail, `data/test.mp4` warn.
      The message names a cut or a moved camera as it applies. The override in `job.json` is no longer needed.
    - **104 → (a)** keep the installed Edge as the fallback; CI prints with Playwright's Chromium.
    - **105 → (a)** solve the points first; a refusal is `needs_court` with the reason.
    - **106 → (b), widened, and the diagnosis rides on it.** Copy (no re-encode) any 8-bit `yuv420p`, SDR, progressive,
      constant-rate, untagged source with long side ≤ 1920 and rate ≤ 60 **whose codec is H.264, HEVC, AV1 or VP9 and
      whose first frame the run's own reader (OpenCV) decodes**; anything else is re-encoded as before. A re-encode is a
      loss and a cost; the copy keeps what the run already reads. OpenCV's Windows wheel decodes AV1, the Linux one does
      not (QC, L): the decode test keeps a future Linux worker correct. With it, M8 round 2's job on Daytona reads the
      AV1 source itself, so its `pub_score` against `r1run` separates the re-encode from the rest.
- **M8 round 2 (2026-12-05, DECISIONS D44) — speed: the detectors stop doing work the tables do not need.
  Commits: A0, A, B, C (one each); no release, no pull request.**
  - **Hypothesis:** analyze (80 % of the run) is bound by the two detectors on a thermally limited GPU; the persons
    model runs at 960 px on every frame, one frame at a time, in fp32, although players move little between frames.
    Detecting persons less often and smaller, batching frames, and half precision where the GPU computes it correctly
    halve analyze with D-PUB's accuracy kept. The ball model keeps 1280 px and every frame (SPEC 5.2).
  - **A0 — Answers 99–106 in `pba ingest` / `pba job` (SPEC v2.28).**
  - **A — `pba bench` (SPEC v2.28):** the instrument, run anywhere (Windows, Linux, any GPU or none).
  - **B — the detection ladder (SPEC v2.28):** each step measured alone with `pba bench` on Daytona 300–360 s (the
    same segment as round 1's (5)), then the chosen combination becomes the default: S1 persons every k frames (k = 2,
    3, 4; boxes between from the tracker / interpolation, `persons.every`); S2 persons from the objects model
    (`persons.source: object_model`, no second model); S3 persons at 768 / 640 px; S4 batches of 4 / 8 frames for both
    models (`detect.batch`); S5 half precision on a GPU where the segment's outputs agree with fp32 (≥ 98 % of person
    boxes matched at IoU ≥ 0.9, ≥ 98 % of ball detections within 2 px; the fp16 blocklist stays for a GPU that fails
    it); **S6 TensorRT** (D45): each model exported to a TensorRT engine (FP16; INT8 waits for the venue's calibration images) and run through the same predictor, the engines built once per machine and cached beside the weights. Per step: each model's ms / frame, the product path's frames / s, GPU clock / temperature, and agreement with
    the baseline's detections on the segment (person boxes matched at IoU ≥ 0.5; ball detections within 3 px).
  - **C — clips on the GPU encoder:** `h264_nvenc` when ffmpeg and the GPU have it, else libx264 as now; the clips'
    frame ranges exact (SPEC v2.20's tests).
  - **Gates (L, QC):** `test_m8` 15 / 15 (12 + three v2.28 tests + `bench`), `test_app` 13 / 13, `test_m7` 43 / 43,
    none skipped (baseline on this commit: `test_m8` 11 passed, 4 failed — `ingest_json` (`interlaced`), the picture `stable`, rate switch / interlace, `bench`); CI; unit; ruff; `keys.py` (`bench*.py` ≤ 250 lines; the
    rest unchanged). QC proved the v2.28 ingest tests passable on a scratch reference (not committed).
  - **Gates (W, the builder; `docs/M8_ROUND2_EVIDENCE.md`), on the idle machine:** **analyze on Daytona's full source
    ≤ 2,254 s** (half of round 1's 4,508 s); **the whole job ≤ 3,262 s** (3.5 × 932 s; round 1: 5,941); clips ≤ 283 s
    (half of 567). Reported against the owner's target (D46): the job's multiple of the video's length (≤ 3 × wanted —
    on the owner's 4 GB laptop GPU it is a stretch; on the deployment machines it is the requirement, measured in (5)).
  - **Accuracy guards (D-PUB, the three clips re-detected with the new defaults, `pba run` with QC's points and
    rosters):** every D-PUB gate line still passes (AC-3.0b/c, AC-3.5a/b, M3 round 7's serve from behind, `pub_score`'s
    gate), and against 1.1.1 (`runs/m7r4/final`): ball `flight` correct ≥ −0.01, crossings explained ≥ −0.02, serve
    from behind ≥ −0.02, end matched and one rally per point ≥ −0.02, winner ≥ −1 of 41, server ≥ −1, per clip. Because
    detections change by design, the 21 / 21 byte-identical guard becomes: **`pba reanalyze` on the frozen D-PUB
    detections with this round's code gives the 21 tables byte-identical** (only detection changed). The full
    acceptance suite on W: no failure beyond the five carried `test_m4` ones.
  - **Evidence:** (1) the ladder table (each step alone, then combined), the chosen defaults and why; (2) the 16 videos
    of round 1 through the new `pba ingest` (copied / re-encoded, every check, seconds); (3) `pba job` on Daytona's
    full source with QC's points, no override: AV1 copied, states, seconds per step, `pub_score` against `r1run` and
    against round 1's job (Answer 106's diagnosis); (4) `pba bench` on W before and after; (5) **on one rented modern
    GPU** (the owner provides the access, D46; RTX 4090 / RTX PRO 4000 Blackwell / L4 class): `pba bench` on the same
    segment with `--streams 1` and `--streams 8`, and the Daytona job end to end there (its multiple of the video, ≤ 3 ×
    required); machine and price per hour in the record; (6) **the sizing table (D46):** from (4)–(5), per GPU class: one
    video's multiple of its length, the aggregate frames/s at 8 streams, the GPUs needed for **50 videos at once within
    3 ×** (aggregate 1,000 frames/s for 60 fps sources), and each job's CPU-seconds per stage after detection and peak
    memory (the CPU cores and RAM 50 jobs need).
  - **After this round:** M9 V1, the venue profile, when the venue's footage arrives (D45, `qc/research/m9_venue_realtime_infra_2026-12.md`); the hardware choice from (4)–(5); R3, the report on a phone (AC-8.5), after it.
  - **Verdict (QC, 2026-12-06; `qc/audits/m8_round2_review.json`): PARTIAL (D47).** Commits A0 `c3f3b3e`, A `d79cd05`,
    B `562a56c`, `74799bb` (AV1 through ffmpeg's dav1d), C `efdd5b5`, `3af87a4` (a selection ends at its last frame),
    `143dbf5`, evidence `49fa334`. On L: `test_m8` 15 / 15, `test_app` 13 / 13, `test_m7` 43 / 43 (71 passed, none
    skipped); ruff clean; `keys.py` OK. CI green on `143dbf5`
    (https://github.com/vansyson1308/pickleball-analysis/actions/runs/47641283480). QC paths and the QC sections of
    CURRENT untouched. **Accepted:** A0 (Answers 99–106 in ingest: 3 ok / 11 warn / 2 fail on the 16 videos, as QC's
    rule predicted; 15 copied, 662.9 s against round 1's 4,077 s), A (`pba bench`, K streams), C (clips on NVENC, one
    decode per rally), the AV1 reader and the selection fix, the TensorRT machinery (engines, record, runtime audits) and
    the ladder's measurement (evidence 1: TensorRT FP16 1.83 × alone; S2, S3, S5 rightly rejected). The 21 tables are
    byte-identical on the frozen detections. **Not accepted: B's defaults** — with persons every 3rd frame and the FP16
    objects engine, Daytona's end matched falls .878 → .805 posed (−.073; −.122 on `pba run`'s path) and `pub_score`'s
    gate goes PASS → FAIL; each change alone moves it (Answer 110). **The speed gates on W fail** (job 3,620.9 s = 3.89 ×,
    analyze 2,300.4, clips 370.2; Answer 111). Evidence (5) and the rented rows of (6) were not measured (no pod: the
    owner's choice this round). Read with care: (6)'s CPU — **≈ 9,998 CPU-s per job, ≈ 179 of W's cores for 50 jobs
    within 3 ×** — is the backend's next cost after the GPU (F-v2-78).
  - **Answers (Questions 107–111), 2026-12-06:**
    - **107 → no pod this round** (the owner). Evidence (5) waits; Answer 111 moves the 3 × gate to deployment-class
      hardware. If the owner gives one, a free **Kaggle** notebook (his own account, a T4) is an acceptable stand-in for
      the "modern GPU" row — a T4 is weaker than an L4 / RTX 4090, so ≤ 3 × there means ≤ 3 × on them; run it on a
      CC BY clip of the M8 set (`ne-eleveno-women`, H.264 60 fps), never on D-PUB footage, the token only in his
      profile folder. Not required this round.
    - **108 → (a)** keep `appearance_ms_per_frame` and `device`; QC adds them (and `profile`) to API_CONTRACT.
    - **109 → (b)** engines live in a per-user cache outside the repository and `models/` (`%LOCALAPPDATA%\pba\engines`,
      `~/.cache/pba/engines`), each with its record (weights SHA-256, TensorRT, GPU, shape, engine SHA-256); an engine is
      only built on the machine from weights that passed `verify_checkpoint`, never shipped, copied or downloaded; a
      mismatch rebuilds. AGENTS.md's rule says so (the builder's file).
    - **110 → quality first (D47).** The owner's priority is the output's quality, and the machines that will run it
      (the venue's PC "with a strong card", a rented GPU) do not need the trade. So: **`detect.profile: quality`** is the
      default — the fastest detector settings whose re-detected D-PUB runs hold **every** guard bound on all three
      clips (posed, as round 2 measured), chosen by measurement among: q1 objects PyTorch FP32 + persons through the
      FP16 engine on every frame (.997 of FP32's boxes); q2 an FP32 TensorRT engine for the objects model + q1's
      persons; q0 everything PyTorch FP32, which reproduces 1.1.1's detections exactly (the fallback). **`profile:
      fast`** keeps round 2's defaults, opt-in, for weak GPUs, with its cost written beside it (Daytona end matched
      −.073). No tolerance is widened ((d) rejected: the jitter control moved end matched up, the real change down).
      The finding behind it: 99.2 % of Daytona's balls unchanged within 3 px still moved four rally ends — the rally
      decoder hangs on marginal detections it was developed on (F-v2-77); D-VENUE will measure it on new footage.
    - **111 → (b), plus the lossless half of (a) and (c).** W is a thermally bound 4 GB laptop GPU, below the machines
      the product will run on; its bounds become **non-regression** bounds from this measurement, and the owner's
      **≤ 3 ×** is a gate on deployment-class hardware (evidence (5) when a GPU is given). Round 3 takes only speed that
      does not move the output: the review written once (after reanalyze; (a)), the pose model through TensorRT only if
      the technique's tables stay within the guard, frames decoded once for the stages after detection, NVDEC where the
      GPU decodes the codec.
- **M8 round 3 (2026-12-06, DECISIONS D47) — quality first: the output held, the speed that costs nothing.
  Commits: A0, A, B (one each); no release, no pull request.**
  - **Hypothesis:** a detector configuration exists that keeps every D-PUB guard on all three clips and is still faster
    than round 1's; and the stages after detection spend CPU re-decoding the video — decoded once, they cost less
    with byte-identical output.
  - **A0 — Answers 108–109** (bench's keys; the engine cache outside the repo).
  - **A — `detect.profile: quality | fast` (SPEC v2.29):** measure q1, q2 (and q0 as the reference) on the ladder's
    segment (`pba bench`, agreement as round 2) and on the three D-PUB clips re-detected and posed as round 2's guard;
    the default `quality` is the fastest that holds every bound. `fast` = round 2's settings.
  - **B — lossless speed after detection:** the review written once (after reanalyze, and at the court stop);
    the stages after detection (pose, keyframes, review, clips) share decoded frames instead of each decoding the
    video again; NVDEC where the GPU decodes the codec (H.264 / HEVC on W); the pose model through TensorRT only if
    the technique's tables are byte-identical or within the guard. Each change: its seconds and CPU-seconds, and
    byte-identical tables, clips and keyframes (or the reason they differ).
  - **Gates (L, QC):** `test_m8` 16 / 16 (+ the default profile), `test_app` 13 / 13, `test_m7` 43 / 43, none skipped;
    CI; unit; ruff; `keys.py`.
  - **Accuracy gate (the headline):** the three D-PUB clips re-detected with `quality`, posed as round 2's guard,
    against 1.1.1 (`runs/m7r4/final`): **every** bound holds on every clip (ball flight ≥ −0.01, crossings ≥ −0.02,
    serve from behind ≥ −0.02, end matched and one rally per point ≥ −0.02, winner ≥ −1, server ≥ −1), `pub_score`'s
    round 8 gate passes on Daytona as on 1.1.1; with q0 the tables are byte-identical. The frozen-detection guard (21 /
    21 byte-identical under `pba reanalyze`) stays.
  - **Speed gates on W (non-regression, Answer 111):** `fast`: the Daytona job ≤ 3,800 s, analyze ≤ 2,420 s, clips
    ≤ 390 s (round 2 + 5 %); `quality`: the Daytona job measured, **≤ 4,500 s** (round 1: 5,941); the CPU-seconds after
    detection ≤ 4,156 (0.8 × round 2's 5,195.5) on the same job. Report each as a multiple of the video.
  - **Evidence (`docs/M8_ROUND3_EVIDENCE.md`):** (1) q0 / q1 / q2 on the segment (fps, agreement) and on the three
    clips (every guard line); the chosen default and why; (2) each lossless change: seconds, CPU-seconds, byte-identity;
    (3) the Daytona job in both profiles: seconds and CPU-seconds per stage, peak memory, the multiple of the video;
    (4) the sizing table updated (W only unless a GPU is given; Kaggle per Answer 107 if the owner provides it).
  - **After this round:** M9 V1 (the venue profile) as soon as the venue's footage arrives; the report on a phone
    (AC-8.5) after it.
  - **Parked (D48, 2026-12-07):** the owner stopped this round half-built. Nothing of it is judged; its unfinished work
    is kept on a branch (`m8r3-wip`), and Stage 0 below takes over. Its speed and profile gates are void.
- **Stage 0 (2026-12-07, DECISIONS D48; `qc/research/review_breakthrough_plan_2026-12.md`) — short rounds, each one
  exit, read from the harness. No release, no pull request.**
  - **S0-1 (hours):** (a) park round 3's work on `m8r3-wip`; (b) the default detector settings are 1.1.1's exact ones
    (PyTorch FP32, persons on every frame) as `detect.profile: quality`, round 2's as `fast` (QC's
    `test_v2_29_quality_first_default` and `test_v2_28_bench`); (c) **`pba eval`** — the harness: tier 0 (< 30 s: the
    pure-logic tests), tier 1 (< 3 min on W: from the frozen D-PUB detections' cached tables, the events / rallies /
    score stages only, on the three clips) printing one table and `eval.json`: end matched, one rally per point, winner,
    server, crossings, serve from behind — unperturbed, and under the **robustness set**: three seeds of zero-mean jitter
    (ball σ 1 px, persons σ 3 px, confidence σ 0.005) and round 2's real FP16 / every-3rd-frame detections where kept;
    the robustness figure is the largest |Δ| of end matched and one rally per point over the set. **Exit:** tier 1 runs
    in < 3 min, its unperturbed figures equal the probes' (`r1run` on Daytona: end matched .854, one rally per point .879, winner 25 / 41, server 15 / 22), and today's
    robustness figure is recorded (expected large: F-v2-77 reproduced). The product path and the measured path are made
    the same: `eval` measures what `pba run` produces (no separate posed baseline).
    *D49:* `eval` also prints the **flip list**: every rally whose end or winner changes under a perturbation, with its
    end time and `end_reason` before and after.
  - **S0-2 (E1, a day or two):** the soft-decoder experiment on the same data: continuous contact features instead of the
    binary kinds, the event model re-fitted with detection-noise augmentation (leave-one-clip-out as before), the hard
    re-cut of `point_anchors()` and the boolean setup / relaxed gates replaced by costs. **Go** when the robustness
    figure is ≤ 0.02 on every clip with no unperturbed figure below today's by more than 0.02 and the winner not lower;
    otherwise report what moved and stop.
    *D49:* every contact candidate and every rally end carries a short `why` (the cost or rule that decided it) and its
    posterior in the tables; the flip list prints them.
  - **S0-3 (D49: accepted) — the game state and the page that plays it:** the job writes one `game_state.json`
    (schema fixed by QC in API_CONTRACT before the round: per frame the players' ground positions and the ball, each
    marked observed / predicted from the flight fit / interpolated; contacts with posterior and `why`; rallies; score)
    and the report plays one H.264 file and draws the overlay itself from it, with the three marks in its legend and a
    "trusted only" switch on events; rally clips are time ranges; only share clips and the PDF's frames are rendered;
    one decode pass for the stages after detection. No network, as before. **Exit:** CPU-seconds after detection
    ≤ 1,300 on the Daytona job (round 2: 5,195), the page's overlay matching the rendered one on QC's frames.
  - **S0-4 (D49) — the rally replay:** from `game_state.json` alone, a 2-D court and a 3-D view (three.js, vendored,
    MIT) of one rally: players, the ball's fitted flights, contacts; play, pause, scrub, three camera places. **Exit:**
    positions equal to the tables' within 1 cm on QC's sample; opens offline on a phone-width screen.
- **Stage 1 additions (D49; when the venue's footage and a GPU exist):** the ball bake-off includes today's detector,
  court tiles at native resolution and WASB (official repository; R&D only until its weights' terms are settled); a
  person bake-off includes YOLOX (Apache-2.0); a model registry (id, role, input, precision, licence, hash, measured
  frames/s per machine) behind `detect.profile`; the capture check in the browser.
  - **S0-1 — ACCEPTED (QC 2026-12-11; builder Antigravity; commits `a70f635`, `b2275a6`, `30673d7`).** QC paths
    untouched. On L (2 CPUs, pandas 3.0.5): ruff check clean; `test_m8.py` 16 / 16 and `test_app.py` 13 / 13 (after
    QC's own fixture fix: this container's ffmpeg writes `moov` first by default); `keys.py` OK. On W, QC's own run of
    the harness: unperturbed Daytona 35 / 41, 29 / 33, winner 25 / 41, server 15 / 22, crossings 70 / 84 — the exit's
    figures. The defaults are 1.1.1's (`test_v2_29_quality_first_default`, `test_v2_28_bench` pass). Tier 0 on W
    19–24 s. Tier 1 took 691 s (11.5 min) for 15 runs: over the 3-minute target, reported per stage with a cut
    proposed, as the exit allows; the cache is accepted for R2 WP0 with hashed keys. **Findings, carried to R2 WP0:**
    - **F-v2-79 (the harness):** zero noise is not the identity. QC on W, Daytona, every sigma 0 through the
      perturbation path: 55 rallies for 52, one rally per point 28 / 33 for 29 / 33, serve from behind 33 / 47 for
      31 / 45, 304 shots for 301. `perturb_players` smooths the cached positions again. So S0-1's flips (21–28 of 52
      per variant on Daytona) are partly the harness's own; the table is re-made in WP0. The finding itself is
      evidence for D48: three rallies appear when positions move by a re-smoothing.
    - **F-v2-80 (two environments):** `perturb_players` writes into a read-only array under pandas 3 (L, CI):
      `tests/unit/test_eval.py` 1 failed, `pba eval --tier 0` 337 / 338 on L; and `eval.py` is not formatted as CI's
      ruff 0.17.4 formats it (line 699). W's older pandas and ruff hid both; CI on `v2` would be red.
    - **F-v2-81 (the figure):** the largest |Δ| of two rates hides flips (Daytona seed 2: end matched .854 as
      unperturbed, 21 of 52 rallies flipped) and does not exist on Orlando (no score truth). The robustness figure
      becomes the flip rate.
    - **F-v2-82 (the set):** clip names, their scoring and the scorer's fallback are in `eval.py`; `eval.json` does not
      say which scorer a clip used. The set becomes QC's file (`qc/eval/dpub.json`).
  - **S0-2, S0-3 and S0-4 are R2's WP1, WP2–WP3 and WP4** (below); their exits are R2's.

## R2 — release 2.0.0 (DECISIONS D50; the mission `docs/prompts/R2_MISSION.md`; SPEC v2.30; `tests/acceptance/test_r2.py`)
One long run in work packages; each lands and is pushed alone; what misses its exit inside its box is parked and the
release ships what passed. QC judges at the end, package by package. Baseline of `test_r2.py` at `30673d7`: 1 passed,
2 failed (zero noise, the decoder's key), 11 skipped (not built).
- **Never worse (every push):** `pba eval --tier 0` green; every acceptance test that passed before passes; with
  `rally.decoder: rules` the D-PUB tables of `pba reanalyze` byte-identical to the frozen ones (21 / 21); ruff 0.17.4
  clean; `test_m7.py` 43, `test_app.py` 13, `test_m8.py` 16.
- **R2-0 The harness (WP0).** `test_r2_eval_*` (3) pass. Tier 1: the control identical on every clip; the unperturbed
  Daytona figures those of the set's `reference`; the inner loop < 3 min on W; `eval.json` as API_CONTRACT. The flip
  rate per clip and variant recorded: WP1's "before".
- **R2-1 Events that do not flip (WP1), read from `pba eval --tier 1 --full`, leave-one-clip-out models.**
  **Go** (`soft` the default): flip rate ≤ 0.10 on every clip; Daytona end matched ≥ 34 / 41, one rally per point
  ≥ 28 / 33, winner ≥ 25 / 41, server ≥ 14 / 22; women winner ≥ 15 / 36; Orlando crossings ≥ .907, serve from behind
  ≥ .835; no simulator acceptance test lost. **Partial** (`soft` an option, `rules` the default): the flip rate at
  most half of R2-0's on every clip, the same floors. **No-go:** otherwise; parked, the key keeps `rules`. At most
  three attempts, one named change each. `test_r2_decoder_key` passes in every case.
- **R2-2 The game state (WP2).** `test_r2_state_*` (2) pass; `pba state RUN`; the job's `outputs.json` names it.
- **R2-3 The page plays the state (WP3).** `test_r2_page_plays_the_state` passes. On W, the Daytona job from its
  stored detections to `done`: CPU-seconds after detection ≤ 1,300 (M8 round 2: 5,195), per stage; nothing rendered
  before `done`; `pba package` makes the rendered clips, film, share clips and the offline package. By QC's eye on W's
  Chrome: the overlay in step with the film at 1× and while scrubbing, on three rallies.
- **R2-4 The replay (WP4).** `test_r2_rally_replay` passes; 3-D by QC's eye on W (three cameras, the ball's arcs over
  the net at the fitted heights).
- **R2-5 The phone (WP5, AC-8.5).** `test_r2_report_on_a_phone` (360 / 390 / 430) and `test_r2_first_view_is_light`
  pass; the film full-screen with the page's overlay on the owner's phone.
- **R2-6 The private link (WP6, AC-8.6).** By the builder's tests and QC's hand on W: the link shows one job; a wrong or
  expired token gets the 403 page; "Tôi đã tải xong" and the window's end delete the job's folder; `app.log` has the
  line; nothing of the job remains on disk (QC lists the library).
- **R2-7 One rally (WP7, AC-8.8).** A simulated single rally and one D-PUB rally: a rally report with shots, hitters,
  overlay, technique, replay; no score; nothing claimed below `report.min_n`.
- **R2-8 The registry (WP8).** `test_r2_model_registry` passes; `pba doctor` prints licences and the proposed profile;
  `THIRD_PARTY.md` complete (QC checks it against the wheel's files).
- **R2-9 The queue (WP9).** Five jobs with the fake runner: all done, never more than `app.workers` running, first in
  first out, one failure that holds nobody, one restart resumed.
- **R2-10 The release (WP10).** `test_r2_version` passes; the whole suite on W and CI green on `v2`; the pull request
  `v2 → main` open, not merged, no tag; one Daytona job with the release build end to end (seconds, CPU-seconds, peak
  memory per stage); `docs/R2_RESULTS.md` ≤ 2 pages.
- **Not gated in R2 (need the venue's footage or a modern GPU; Stage 1):** winner per point ≥ .85 (AC-4.4), the 3 ×
  time on deployment hardware (AC-8.4), the court without clicks (AC-8.7), the head-to-head (AC-8.9), real time.

## Global
- AC-G.1 All acceptance + unit tests pass on L and W; ruff clean.
- AC-G.2 README (Vietnamese quick start for the club: record → analyze → review → report) + `docs/CAMERA_SETUP.md` up to date.
- AC-G.3 No secrets, no videos > 20 MB committed besides upstream `data/test.mp4`.
- AC-G.4 Determinism: `pba reanalyze` twice on the same inputs gives identical tables (hash compare).

## QC procedure (per milestone) — details in `docs/QC_PROTOCOL.md`
1. Builder hands back on branch `v2` (or `v2-m<N>` merged into `v2`) with `docs/CURRENT.md › Builder log` updated: what changed, measured numbers, known gaps, the one hypothesis of the round.
2. QC runs: `pytest -q`, acceptance tests, `pba qc` on D-BCAST and D-OWN, the D-OWN gates with human labels, GPU run on W, code review (independent reviewer when high-stakes), the manual-action count of the review workflow.
3. QC writes the verdict per AC in `docs/CURRENT.md`. Failing items return with a concrete repro. P5 applies.
