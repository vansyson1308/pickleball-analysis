# CURRENT — project state

Updated: 2026-11-11 (QC: M2c round 2 ACCEPTED; **M3 opened, round 1 = the 2-D track is the match ball**). Branch `v2`. Owner: Anh Sơn. Builder: Codex. QC: Claude.
Authority: DECISIONS → SPEC → ACCEPTANCE/API_CONTRACT; plan: `prompts/BUILD_BRIEF.md`.

## Milestones (QC keeps this table; builder edits the Builder log only)
| Milestone | State | Gate status |
|---|---|---|
| M0 Foundation | PASS (2026-11-07) | AC-0.1–0.7 |
| M1 Calibration | PASS (2026-11-07) | AC-1.4 to re-run on at-spec footage |
| M2 Players v2 — Phase 0, M2a, M2b | ACCEPTED (`fa9eb32`, `583bd25`, `0dfe284`) | AC-2.1a/b, 2.2, 2.3, 2.5, 2.6, R15, R15b |
| M2 Players v2 — M2c calibration in the loop | **round 1 `4005df1` + round 2 `c81785c`/`3c85327` ACCEPTED (QC 2026-11-11)** | AC-1.6 5/5, AC-1.7 5/5, R16; full suite 475 P / 159 S on L; AC-2.6 **56.6 normalised s**; replay K=3 25.7 normalised s; keys 25, lines 1,023; own1 .705/.812 |
| **M2 on D-PUB (v1 referee)** | **builder side complete**; closes on the owner's sign-off of QC's identity labels | AC-2.4 D-PUB: identity 129/130, 55/55; all four ids 0.852 / 0.904 (≥ 0.82 / 0.90); ≥ 3 ids 0.988 / 0.995; invariants 0 |
| **M3 Ball — round 1: the 2-D track is the match ball** | **current** | AC-3.0a: 8 sim tests fail on `3c85327`; D-PUB correct 0.458 / 0.316, wrong place 0.542 / 0.669 |
| M3 round 2 (bounces, hits, hitter, whose ball) → round 3 (3-D fit) → M4 (+clips) → M5 → M6 → M7 | not started (ScoreEngine 82/82 merged) | — |

`qc/CURRENT_MILESTONE` = 3. Earlier state/logs: [`archive/`](archive/) (`CURRENT_m2c_round2_2026-11-11.md` = the builder's round-2 log, verbatim).

## QC verdict — M2c round 2 (`c81785c`, `3c85327`): ACCEPTED
Reproduced on L from the saved detections (`pba reanalyze --points --roster`, QC fixtures), QC-owned paths untouched, ruff clean.
| Check | Builder | QC on L |
|---|---|---|
| Full suite | 475 P / 159 S | 475 P / 159 S (37 min 50 s) |
| AC-1.7 / R16 / R15, R15b | 5/5, PASS | PASS (in the suite) |
| Manual cameras, mean / max px | 2.01/5.71 · 3.42/14.40 · 3.25/11.42 | same; principal points (1057,543) · (1168,682) · (1191,730) |
| D-PUB identity (QC labels) | 129/130 · 55/55 | 129/130 (the one error is in dead time) · 55/55 |
| D-PUB all four ids / ≥ 3 ids | .852/.988 · .904/.995 | .852/.988 · .904/.995 |
| own1 L5 | .705/.812 | .705/.812 |
| AC-2.6 (108k frames) | W 84.8 s | 82–85 s raw, factor 1.482 → **56.6 normalised s** |
| Budget | 25 keys / 1,023 lines | 25 / 1,023 |
| Panel 0 in Chrome (W, `pirates-women`, 1139 × 730 CSS px) | not verified | controls, diagram and magnifier visible together with the frame; elevated points drawn apart with leaders; real camera residuals and principal point listed; court lines on the picture agree with the court — **OK** |

## Open QC findings
- **F-v2-19 (new, for M4):** frames that do not show the court still produce rows — inside the advertisement inserts: players rows
  204 / 76 / 38 and ball rows 68 / 21 / 4 (orlando / daytona / women); `court_kps` exists only for the 42 calibration frames, so the
  stream carries no "this frame is the court" signal. Reported by `pub_ball.py`; gated with the rallies (no row, event or rally
  inside `insert` / `outro`). Do not solve it in M3 round 1.
- **F-v2-20 (M3 round 1, the reason for the round):** the M0 ball tracker follows whatever is detected. On the labelled frames
  (`qc/fixtures/pub/*_ball_gt.json`, radius 15 px) the detector offers the ball in 0.941 / 0.721, the track is on it in 0.458 /
  0.316 and elsewhere in 0.542 / 0.669; 54 % / 22 % of ALL ball rows sit on a fixture (`static_candidates`); 170 rows are on boxes
  > 60 px (the ball in the labels is ≤ 40 px); the table has a row in 85 % / 80 % of the clip. A 110-line QC scratch tracker over the same candidates
  reaches 0.987 / 0.008 (orlando) and 0.757 / 0.228 (daytona) — the candidates are there; the choice is the defect.
- **F-v2-21 (M3 round 2):** another court's ball in flight is taken for the match ball (`pirates-daytona` window t = 251 s: the
  server holds the match ball, a lob on a court behind is tracked; 22 % of that clip's labels). Needs the players or the flight
  physics, not round 1: `second_ball` is `xfail` in round 1.
- **Detector (decide after round 1):** `pirates-daytona` offers the ball in 0.72 of the labelled frames (ceiling with short gaps
  bridged 0.85); the near ball in the server's hand is missed for 15 frames. AC-3.5 asks ≥ 0.70 in rallies → M3b only if round 1's
  ledger still says the detector is the limit.
- Carry-over: F-v2-15 throughput (reported, D18), B-1 reused calibration vs moved camera, generous automatic lock tolerance.

## Data
`PBA_OWN_DIR` unset; at-spec D-OWN sessions/identity labels still missing. Own1 is **INTERIM**, not AC-2.4 evidence.
Fixed source: `runs/phase0-own1-before/detections.jsonl.gz`, 9,897 frames; never regenerated this round.
SHA256: `283ac61d21e20f85e5138e8218ae53d380ca79a5d3a863e3e920cd9fc84319ab`.
Roster: `qc/fixtures/own/own1_roster.json`, anchors at 457/6214. Round-5 .942/.972 used different detections.

## Builder log
(empty — M3 round 1; the M2c round-2 log is in `archive/CURRENT_m2c_round2_2026-11-11.md`, evidence in `M2C_ROUND2_EVIDENCE.md`)

## Questions - owner/QC
1. Owner decisions D16–D18 stand: v1 is accepted on the three public clips; low/corner cameras are in scope; runtime is reported.
2. **Owner, ~10 minutes:** sign off QC's identity labels on the two contact sheets QC sent on 2026-11-11 (one tile per labelled
   frame, the four names over the four players). With that M2 closes on D-PUB.
3. QC's own work before the round-2 verdict of M3: hit / bounce labels for ≥ 30 rallies of `pirates-orlando-men` (AC-3.5) and the
   ball-centre sample extended to ≥ 2 000 frames, each with a contact sheet for the owner.

## QC log / backlog
2026-11-11: M2c round 2 accepted; M3 gates set (ACCEPTANCE M3, AC-3.0a/b; SPEC §5.5 v2.4; BUILD_BRIEF §1.4); ball labels by a
detector-independent method (stroboscopic composites on a fixed time grid, inspected by eye; excluded windows listed in the fixture).
Backlog: at-spec footage, coach/bystander auto families if warranted, second camera, optional audio, PB Vision comparison, wall-training mode (DECISIONS "Later modes").
