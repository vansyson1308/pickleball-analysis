# Acceptance criteria (QC-owned)

A milestone is DONE only when every criterion below for it is marked PASS by QC in `docs/STATUS.md`.
The builder may not edit this file, `tests/acceptance/`, `qc/sim/`, or `qc/fixtures/`. Disagreements go to `docs/STATUS.md › Questions`.

## Datasets
| ID | What | Source | Used for |
|---|---|---|---|
| D-SYN | Synthetic doubles rallies → `FrameDetections` stream + ground truth (players, ball 3-D, hits, bounces, shot types, rally outcomes, camera). Noise, dropouts, false positives, spectators, ID crossings, side switches, end change. Deterministic seeds. | `qc/sim/` (QC-owned) | algorithm accuracy |
| D-BCAST | `data/test.mp4` — 640×360 PPA broadcast highlights (cuts, moving camera) | upstream repo | smoke + "must not crash / no absurd values" |
| D-OWN | Club fixed-camera doubles footage. Interim (2026-11-07): `own1` (6 m 20 s, 1276×718, camera 1.48 m high — below CAMERA_SETUP minimum), see `qc/fixtures/own/MANIFEST.md`. Proper footage (≥ 2 clips × ≥ 5 min, 1080p, camera ≥ 2.5 m) to follow | owner | real-world accuracy |
| D-OWN-GT | QC/owner labels on D-OWN: rally boundaries, winner team, hits (frame, player), bounces (frame) for ≥ 15 rallies | `pba label` | real-world accuracy |

Real-footage criteria are marked **[OWN]** and stay PENDING until D-OWN exists; they do not block starting later milestones,
but the project is not complete until they pass.

Machines: L = Linux CPU (QC container). W = owner's Windows laptop (i5-11400H, GTX 1650 Max-Q 4 GB, Python 3.10).

## M0 — Foundation & upstream bug fixes
- AC-0.1 `pip install -e .[dev]` then `pytest -q` passes on L and W. `ruff check .` clean.
- AC-0.2 `pba analyze data/test.mp4 --out runs/bcast --start 0 --end 60` completes headless on L (CPU) and W (GPU), writes every table of SPEC §4.2 (empty tables allowed where the stage is not built yet, with correct columns) + `metrics.json` valid against schema.
- AC-0.3 Core imports no tkinter/customtkinter (`tests/acceptance/test_m0.py::test_headless_imports`).
- AC-0.4 `safety.verify_checkpoint` accepts both shipped models and rejects a crafted malicious pickle (os.system global) without executing it.
- AC-0.5 Upstream defects SPEC §10 #2, #4, #5, #8, #9 fixed and covered by tests; `--device auto` falls back to CPU.
- AC-0.6 D-BCAST sanity (`pba qc`): no reported player speed > 8 m/s, no ball speed > 35 m/s (ball speeds only from 3-D fit or absent).
- AC-0.7 W throughput on D-BCAST: ≥ 10 processed frames/s (report measured value).

## M1 — Calibration
- AC-1.1 D-SYN: over ≥ 50 random fixed-camera poses (height 2.5–6 m, 0–8 m behind baseline, lateral offset ±2 m, hFOV 50–100°, 1920×1080), with kp noise σ = 1.5 px: median focal error ≤ 3 %, median reprojection error of 3-D test points (incl. z up to 3 m) ≤ 3 px, ground back-projection error at court points ≤ 0.10 m.
- AC-1.2 Mirrored/flipped kp sets are detected and corrected (D-SYN cases).
- AC-1.3 D-BCAST: on frames with court_ok, mean kp reprojection error ≤ 3 px (640×360).
- AC-1.4 [OWN] interim own1 (court model fails on this low camera): `calibrate_from_points` on QC's hand-measured points (`qc/fixtures/own/own1_calib_gt.json`) agrees with QC's independent camera within mean 3 px over the court, focal within 5 %, point residual ≤ 4 px; `pba analyze own1.mp4 --calib` runs without the court model. On proper footage later: automatic mean reprojection error ≤ 4 px at 1080p; static lock within first 20 s; no false re-calibration.
- AC-1.5 `calibrate_from_points` on 20 simulated LOW cameras (1.2–1.6 m, partial court, σ = 1 px): focal error ≤ 3 %, median ground error on the near half ≤ 0.10 m, median reprojection ≤ 3 px; calib.json save/load round-trip exact; `pba calibrate VIDEO --points points.json --out calib.json` works non-interactively.

## M2 — Players (doubles)
- AC-2.1 D-SYN (≥ 30 rallies incl. crossings, stacking switch, poach, end change, 2 spectators, 1 referee): IDF1 ≥ 0.95; ID switches ≤ 1 per 10 rallies; spectators/referee never assigned a player_id.
  Includes `tests/acceptance/test_m2_robustness.py` (added 2026-11-07): a bystander behind the near baseline whose box is cut by the image bottom, and a coach standing still just outside a sideline, never get a player_id and never cost a real player his slot; D-SYN at 2× default box noise meets AC-2.1/2.2 unchanged. Round 2 (2026-11-07): also a low club camera (1.48 m, bottom image row meeting the ground at Y = −0.3 / 1.0 / 2.0 m) with a static sideline coach, and a player who waits outside the lines and then walks in (must be tracked from 1 s after entering). ID switches are counted CLEAR-MOT style (previous correspondence kept while still within 0.5 m). Round 3 (2026-11-07): an end change round the left post with walking lanes 1.75 m (the edge of the candidate area) and 2.6 m outside the sideline, and one team stopping 4 s at a bench 3 m off the sideline; appearance descriptors from the product's own `person_descriptor` on distinct shirts; in the next game every player must keep the id he had before for ≥ 90 % of frames. Also: a person standing still next to the court for 3 min (0.5 m outside the sideline / 1.5 m behind the baseline), with and without detected rallies, never holds an id (≤ 2 % of frames) and the 4th player who arrives at 60 s is covered ≥ 90 %; a warm-up coach who drills 20 s and leaves does not keep the slot (late partner covered ≥ 90 % from 14 s) and no id follows two people (each id ≥ 95 % one person). Round 4 (2026-11-07, held-out cases): both teams on the SAME end-change lane passing each other (5 lane/seed cases; game 1 tracked cleanly and every id kept ≥ 90 % of game 2 — the result must not depend on the noise seed); a person standing still 0.3 m outside the sideline or walking 3 m back and forth 1.5 m behind the baseline never beats a late 4th player who plays (≥ 90 %; non-player ≤ 2 %), with and without rallies; a player hidden ~1 s behind a static sideline coach keeps being tracked after (≥ 90 %); a player back from a 37 s drink break is not replaced by a coach pacing just outside the sideline (≥ 90 % before and after); a moving coach behind the baseline is never a player whatever the detector's box order. Round 5 (2026-11-07, held-out cases): a drill with the far pair hitting from 0.3–0.9 m behind their baseline (only the 4 players present) tracks all four (≥ 90 %); two people in the same shirt seen apart at the same moment never share an id (every id ≥ 95 % one person); a player who stands 0.4–0.6 m beside a coach and is then hidden 1.5 s keeps his id even if a stray box appears meanwhile; a warm-up coach who stays beside the court to watch does not keep the slot of the player who plays (≥ 90 % from 16 s after the coach stopped); a track does not jump across the net to a person appearing at the post. Round 6 (2026-11-07, held-out cases): a coach walking off while the player walks on (0.5–1.0 s both in view, same shirt or no descriptors) never hands him his id; a player who fetches a ball 14 s while a coach demonstrates in the court keeps his id after; a player picking balls out of the net 0.16 m from it keeps his id; a quick end change without a break keeps every player under one id in both games; a coach pacing 1.5 m behind the baseline in a three-player drill is not a player; stacking partners in the same team shirt keep their ids (scene corrected 2026-11-07: continuous walk into the stack). Substitution (owner decision 2026-11-07, SPEC §5.4): a substitute gets his own team id (`A3`, …) and the player he replaced keeps his rows and id, also when he rotates back in; ≤ 2 player ids per team in any frame. Round 7 (2026-11-07, identity redesign review): on the low club camera a coach pacing 1.8 m behind the near baseline with his feet below the frame is not a player and the four players keep A1/A2/B1/B2; a player standing still on the baseline from t = 0 is tracked from the start (≥ 90 % of the first 10 s); without rallies a person walking 0.6 m behind the baseline is not a player and the late 4th player is A1/A2; three end changes that pass with other seeds keep every id with seeds 11 / 13 / 42.
- AC-2.2 D-SYN: median foot-position error ≤ 0.15 m; speed RMSE ≤ 0.4 m/s; distance error ≤ 5 %.
- AC-2.3 D-BCAST: never more than 2 player_ids per side; no player speed > 8 m/s.
- AC-2.4 [OWN] ≥ 95 % of in-rally frames have all 4 players; QC review of 50 random frames: correct identity ≥ 96 %.

## M3 — Ball, 3-D, hits, bounces
- AC-3.1 D-SYN: bounce F1 ≥ 0.90 (match ±3 frames); bounce landing error median ≤ 0.25 m; hit F1 ≥ 0.90 (±3 frames) with correct player ≥ 95 % of matched hits.
- AC-3.2 D-SYN: launch speed error median ≤ 10 %; apex error median ≤ 0.25 m; net clearance error median ≤ 0.10 m.
- AC-3.3 Ball speed is never computed from ground projection of an airborne ball (code review + test).
- AC-3.4 `pba label` tool works (smoke test) and `scripts/train_ball.py` runs one epoch on a tiny fixture dataset (smoke).
- AC-3.5 [OWN] vs D-OWN-GT: hit precision ≥ 0.85 & recall ≥ 0.85; bounce recall ≥ 0.80.

## M4 — Rallies, shots, rules, score
- AC-4.1 `tests/acceptance/test_score.py` (≥ 40 rule cases from RULES_DIGEST §4): 100 % pass.
- AC-4.2 D-SYN: rally count exact; rally winner correct ≥ 95 %; shot idx correct ≥ 95 %; shot type accuracy ≥ 85 % (macro over types present); two-bounce faults detected ≥ 90 %.
- AC-4.3 Score reconstruction on D-SYN full games: final score exact for ≥ 90 % of games; parity check flags injected position errors.
- AC-4.4 [OWN] rally count within ±5 % of D-OWN-GT; winner team correct ≥ 85 %.

## M5 — Metrics
- AC-5.1 Every KPI K1–K24 of SPEC §7 implemented; `tests/acceptance/test_metrics.py` hand-computed fixtures pass (tolerance 1 %).
- AC-5.2 `metrics.json` validates against `schemas/metrics.schema.json`; every rate exposes numerator & denominator.
- AC-5.3 D-SYN: K3 kitchen_arrival_s error median ≤ 0.2 s; K18 partner distance error ≤ 0.15 m.

## M6 — Pose & technique
- AC-6.1 Angle/geometry functions unit-tested (QC fixtures).
- AC-6.2 D-SYN with pose: every check of SPEC §5.8 returns correct verdict on QC scenarios ≥ 90 %; serve legality outputs only FAULT / UNCERTAIN / OK and returns UNCERTAIN when keypoint confidence is low.
- AC-6.3 [OWN] keyframes exist for ≥ 90 % of near-side shots; QC review of 20 keyframes: skeleton on the correct player ≥ 90 %, caption correct.
- AC-6.4 W: pose adds ≤ 50 % to total processing time (pose only in windows).

## M7 — Report, video, trends
- AC-7.1 `pba report` produces a single offline-viewable `report.html` (no external network requests), Vietnamese labels, all sections of SPEC §5.10; QC screenshot review at 1440 px and 390 px widths shows no broken layout.
- AC-7.2 `annotated.mp4` plays, overlays correct IDs/score (QC frame review).
- AC-7.3 `pba trends` over ≥ 2 match dirs produces `trends.html` + `trends.csv`.
- AC-7.4 W end-to-end on a 10-minute 1080p30 clip: total time ≤ 3× video duration (report measured).

## Global
- AC-G.1 All acceptance + unit tests pass on L and W; ruff clean.
- AC-G.2 README (Vietnamese quick start for the club) + `docs/CAMERA_SETUP.md` up to date.
- AC-G.3 No secrets, no videos > 20 MB committed besides upstream `data/test.mp4`.

## QC procedure (per milestone)
1. Builder opens a PR-like branch `m<N>-…`, updates `docs/STATUS.md` with what it claims.
2. QC runs: `pytest -q`, acceptance tests, `pba qc` on D-BCAST (and D-OWN when present), GPU run on W, code review (independent reviewer when high-stakes).
3. QC writes verdict per AC in `docs/STATUS.md`. Failing items return to builder with concrete repro. Loop until all PASS.
