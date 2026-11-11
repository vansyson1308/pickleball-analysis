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

## QC verdict — M3 round 2 (`f68cb9b`, `806ccde`, `1c347c5`): ACCEPTED
QC-owned paths untouched; ruff clean; the new detections were copied from W and checked on L.
| Check | Builder | QC on L |
|---|---|---|
| Full suite | 507 P / 167 S / 1 xfail | 507 P / 167 S / 1 xfail (37 min 34 s) |
| Stored detections: everything but `balls` | bytes unchanged | identical on all 3 clips (hash of each stream without `balls`) |
| Confident ball boxes old → new | 147,521 match, shift 0 | 64,486 + 66,173 + 16,862 = 147,521 identical; faint boxes added 33,425 / 58,008 / 16,414 |
| `players.parquet` before = after | 4 hashes equal | 3 D-PUB hashes equal; own1 L4 .638/.749, L5 .705/.812 |
| AC-3.0c D-PUB, published sample (flights + near-lens) | .942/.006 · .959/.021 | same |
| **Held-out: 14 fresh windows, 349 frames** | not verified | Orlando **.877 / .000** (4 flight windows .991; the near-lens window 0 of 15) · Daytona **.982 / .018** |
| D-PUB identity / coverage | 129/130, 55/55; .852/.904 | same |
| AC-2.6 | — | 71–73 s raw, factor 1.268 → **57.0 normalised s** (3 runs; a 2-run reading of 59.4 was noise) |
| Budgets | ball 14 keys / 148 lines; identity 25 / 1,023 | same |

The fresh windows are now published: the sample is 477 + 519 centres in 18 + 20 windows and is read by window kind.
On `flight` windows the track is on the ball in **0.991 / 0.970** of the frames and elsewhere in 0.002 / 0.020.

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
(empty — M3 round 3; the round-2 log is in `archive/CURRENT_m3_round2_2026-11-12.md`)

## Questions - owner/QC
1. Owner decisions D16–D18 stand: v1 is accepted on the three public clips; low/corner cameras are in scope; runtime is reported.
2. QC's work for the round-3 verdict: hit / bounce labels on held-out rally stretches of both clips (ACCEPTANCE AC-3.5), fresh
   ball windows again (QC_PROTOCOL §3a); with M4: identity labels to ≥ 200 player-frames per clip.
3. Owner, later (after the labelling tool, AC-3.4): ≥ 30 rallies of one clip labelled with `pba label` and signed off.

## QC log / backlog
2026-11-12: M3 rounds 1 and 2 accepted; AC-3.0b / AC-3.1 are the round-3 gate (ACCEPTANCE M3, SPEC §5.6 v2.6, BUILD_BRIEF §1.4);
`second_ball` is no longer xfail; `pub_ball.py` reads the sample by window kind.
Backlog: M4 deletes the frozen identity activity; at-spec footage, second camera, PB Vision comparison, wall training.
