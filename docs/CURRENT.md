# CURRENT — project state

Updated: 2026-11-12 (QC: M3 round 2 ACCEPTED; **round 3 = contacts: bounces, hits, hitter, whose ball**). Branch `v2`. Owner: Anh Sơn. Builder: Codex. QC: Claude.
Authority: DECISIONS → SPEC → ACCEPTANCE/API_CONTRACT; plan: `prompts/BUILD_BRIEF.md`.

## Milestones (QC keeps this table; builder edits the Builder log only)
| Milestone | State | Gate status |
|---|---|---|
| M0 Foundation | PASS (2026-11-07) | AC-0.1–0.7 |
| M1 Calibration | PASS (2026-11-07) | AC-1.4 to re-run on at-spec footage |
| M2 Players v2 | **CLOSED for v1 on D-PUB (2026-11-12)**: all rounds accepted, owner signed off the identity labels | AC-1.6, 1.7, 2.1a/b, 2.2, 2.3, 2.4 (D-PUB 129/130, 55/55; .852/.904), 2.5, 2.6, R15, R15b, R16 |
| M3 Ball — round 1: the 2-D track is the match ball | `1b70f6c` ACCEPTED (2026-11-12) | AC-3.0a |
| M3 round 2: the track sees the whole flight | **`f68cb9b`/`806ccde`/`1c347c5` ACCEPTED (QC 2026-11-12)** | AC-3.0c: 10 sim tests; D-PUB flights 0.991 / 0.002 and 0.970 / 0.020 on 477 + 519 labelled frames |
| **M3 round 3: contacts — bounces, hits, hitter, whose ball** | **current** | AC-3.1: 8 tests fail on `1c347c5` (no events); AC-3.0b: `second_ball` fails on `1c347c5` (recall 0.52, wrong 0.47, stray 0.20); Daytona flight + second_ball 0.861 / 0.123 (need ≥ 0.90 / ≤ 0.05) |
| M3 round 4 (3-D fit) → labelling tool, detector if needed → M4 (+clips) → M5 → M6 → M7 | not started (ScoreEngine 82/82 merged) | — |

`qc/CURRENT_MILESTONE` = 3. Earlier state/logs: [`archive/`](archive/) (`CURRENT_m3_round2_2026-11-12.md` = the builder's round-2 log, verbatim; evidence `M3_ROUND2_EVIDENCE.md`).

Round-2 QC verdict (verbatim): [`archive/CURRENT_m3_round2_qc_verdict_2026-11-12.md`](archive/CURRENT_m3_round2_qc_verdict_2026-11-12.md).

## Open QC findings
- **F-v2-21 whose ball (round 3).** `second_ball` windows of Daytona: the track is on another court's ball in 55 of 58 frames;
  D-SYN `second_ball`: recall 0.52, wrong 0.47, stray 0.20 on `1c347c5` ("confident observed time wins" prefers the better
  detected ball). Neither length nor confidence says whose ball it is; the players do.
- **F-v2-25 the ball at a player's legs next to the lens (`near_camera`, reported).** Two windows of Orlando (697 s, 276 s; 36
  frames): the detector offers the ball in 0.31 (0.08 confident), the track has 0.11. Image size 480 / 640 / 960 / 1280 makes no
  difference. Whether this hides the near-corner server's contact is measured with the hits of round 3; then M3b or not.
- **Interpolation across a contact** (Daytona 494 s: 4 frames 25–37 px off; 318 s: 3 frames): a straight line over a gap that
  contains a hit. Round 3 (SPEC §5.6 v2.6: no row is interpolated across a contact as a straight line).
- **Rows where the court is not on screen (F-v2-19, M4):** ball rows inside inserts 1 / 14, inside outros 84 / 236 (they grew
  with the faint boxes); players rows unchanged. Reported by `pub_ball.py`.
- **Not measured:** ball accuracy on `pirates-women` (30 fps) — QC's label method does not finish on its composites; the clip has
  hazards and identity only. Audio as an independent hit clock: tried, no correlation with the path breaks on these edited clips.
- Carry-over: F-v2-15 throughput (ball-only GPU pass 5,479 / 5,134 / 2,139 s, reported under D18), B-1.

## Data
`PBA_OWN_DIR` unset; at-spec D-OWN sessions/identity labels still missing. Own1 is **INTERIM**, not AC-2.4 evidence.
Fixed source: `runs/phase0-own1-before/detections.jsonl.gz`, 9,897 frames; never regenerated this round.
SHA256: `283ac61d21e20f85e5138e8218ae53d380ca79a5d3a863e3e920cd9fc84319ab`.
Roster: `qc/fixtures/own/own1_roster.json`, anchors at 457/6214. Round-5 .942/.972 used different detections.

## Builder log
2026-11-13 — **M3 round 3 hand-back; one gate conflict open.** Hypothesis: contacts identify the match ball, hits and bounces. Added contact fits, ownership and hitter assignment; identity activity unchanged.

| Check | Before → after |
|---|---|
| AC-3.1 simulation | 8 FAIL → 8 PASS (auto/roster); hit F1 .923/.955, bounce .906/.959; hitter .982/1.000; landing .033/.030 m (30/60 fps) |
| AC-3.0b sim recall/wrong/stray | .52/.47/.20 → .956/.002/.003 |
| Ball regressions | 10 PASS, 1 FAIL (long-session fixture, Question 4); no xfail |
| D-PUB correct/wrong, flight+second | Orlando .991/.002 unchanged; Daytona .861/.123 → .960/.012; both b/c PASS |
| Identity / coverage | 129/130, 55/55; .852/.904; own1 L5 .705/.812 unchanged; four players/detection hashes unchanged |
| G.4 / budgets | 56/56 table hashes equal; ball+events 24 keys/688 lines (tracker 148); identity 25/1,023 |

| Clip | Hits/bounces | Hits A1/A2/B1/B2 | Removed rows | Ball+event s | Rallies before→after |
|---|---|---|---|---|---|
| Orlando | 594/397 | 188/164/108/134 | 420 | 61.75 | 39→41 |
| Daytona | 492/348 | 115/128/118/131 | 13,635 | 101.60 | 20→52 |
| Women | 553/341 | 156/298/44/55 | 1,390 | 43.90 | 41→46 |

Ruff clean; units 9 PASS; smoke **57 PASS/3 SKIP** (R15/R15b green); full suite **522 PASS/159 SKIP/1 FAIL**, 2,580.09 s. Four `pba qc` runs PASS; hit ids 100%. AC-3.5 **not verified by builder**: visual checks show missed services, type/hitter errors and women's adjacent-court contamination. Question 4 remains open. No QC-owned edit/inference/download; no round 4. Probes, nine event lists, image paths and hashes: [evidence](M3_ROUND3_EVIDENCE.md).

## Questions - owner/QC
1. Owner decisions D16–D18 stand: v1 is accepted on the three public clips; low/corner cameras are in scope; runtime is reported.
2. QC's work for the round-3 verdict: hit / bounce labels on held-out rally stretches of both clips (ACCEPTANCE AC-3.5), fresh
   ball windows again (QC_PROTOCOL §3a); with M4: identity labels to ≥ 200 player-frames per clip.
3. Owner, later (after the labelling tool, AC-3.4): ≥ 30 rallies of one clip labelled with `pba label` and signed off.
4. QC fixture conflict: `_long_session` removes all people; SPEC ownership requires tracked players. Exact gate FAILS:
   nine games have 0 rows/recall (`runs/m3r3/long-session-resume.log`, 345.93 s). QC: retain people in this fixture or test
   session length through the standalone 2-D tracker? No ownership exception or QC-file edit was made.

## QC log / backlog
2026-11-12: M3 rounds 1 and 2 accepted; AC-3.0b / AC-3.1 are the round-3 gate (ACCEPTANCE M3, SPEC §5.6 v2.6, BUILD_BRIEF §1.4);
`second_ball` is no longer xfail; `pub_ball.py` reads the sample by window kind.
Backlog: M4 deletes the frozen identity activity; at-spec footage, second camera, PB Vision comparison, wall training.
