# CURRENT — project state

Updated: 2026-11-13 (QC: M3 round 3 ACCEPTED on its gates, AC-3.5 on real footage not met; **round 4 = depth: the 3-D fit**). Branch `v2`. Owner: Anh Sơn. Builder: Codex. QC: Claude.
Authority: DECISIONS → SPEC → ACCEPTANCE/API_CONTRACT; plan: `prompts/BUILD_BRIEF.md`.

## Milestones (QC keeps this table; builder edits the Builder log only)
| Milestone | State | Gate status |
|---|---|---|
| M0 Foundation | PASS (2026-11-07) | AC-0.1–0.7 |
| M1 Calibration | PASS (2026-11-07) | AC-1.4 to re-run on at-spec footage |
| M2 Players v2 | CLOSED for v1 on D-PUB (2026-11-12) | AC-1.6, 1.7, 2.1–2.6, R15, R15b, R16 |
| M3 Ball — rounds 1–2: the 2-D track | ACCEPTED (`1b70f6c`, `1c347c5`) | AC-3.0a, AC-3.0c |
| M3 round 3: contacts — bounces, hits, hitter, whose ball | **`4e4f85c` ACCEPTED on its gates (QC 2026-11-13)** | AC-3.1 8/8; AC-3.0b D-SYN .956/.002/.003, Daytona flight + second_ball .960/.012; **AC-3.5 not met: hit precision .84 / .61 / .38 by QC's audit** |
| **M3 round 4: depth — the 3-D fit, and which contacts are possible** | **current** | AC-3.2 / AC-3.3: 8 tests fail on `4e4f85c` (no `shots`, no x, y, z); AC-3.5a fails on `pirates-women` (ball behind the hitter in .204 of the hits) |
| Events review / labelling tool + owner's labels (AC-3.4, AC-3.5) → M4 (+clips) → M5 → M6 → M7 | not started (ScoreEngine 82/82 merged) | — |

`qc/CURRENT_MILESTONE` = 3. Earlier state/logs: [`archive/`](archive/) (`CURRENT_m3_round3_2026-11-13.md` = the builder's round-3 log, verbatim; evidence `M3_ROUND3_EVIDENCE.md`).

## QC verdict — M3 round 3 (`4e4f85c`): ACCEPTED on its gates; real footage says what round 4 is
QC-owned paths untouched; ruff clean; no clip names, fixture coordinates or seeds in the code.
| Check | Builder | QC on L |
|---|---|---|
| AC-3.1 D-SYN (8 tests), `second_ball` | PASS | PASS (in the suite) |
| Long-session test | FAIL — 0 rows, fixture has no people (question 4) | **QC's fixture error, corrected** (people stay in the stream): PASS on `4e4f85c`, 4 min |
| Full suite | 522 P / 159 S / 1 F | **523 P / 159 S / 0 F** with the corrected fixture (38 min 30 s) |
| AC-2.6 / own1 | — / .705/.812 | 63 s raw, factor 1.132 → **55.7 normalised s** / .705/.812 |
| D-PUB ball, flight + second_ball | .991/.002 · .960/.012 | same; `second_ball` windows .845 / .000 (was 0 / .948) |
| `players.parquet` before = after | hashes equal | 3 D-PUB hashes equal; identity 129/130, 55/55; coverage .852/.904 |
| Events per clip (hits / bounces) | 594/397 · 492/348 · 553/341 | same |
| Budgets | 24 keys / 688 lines | same (key budget is 28 from round 4) |

**Real footage (QC audit, 78 emitted events, `qc/audits/m3_round3_events_audit.json`, method QC_PROTOCOL §3b):**
| Clip | Hit precision | Hitter (decidable true hits) | Bounce precision | False hits by cause |
|---|---|---|---|---|
| Orlando | **0.84** (16/19) | 16/16 | 8/8 | 3 ball handling in dead time |
| Daytona | **0.61** (11/18) | 10/10 | 7/8 (1 dink typed bounce) | 3 another court's ball, 3 dead-time handling, 1 contact 8 frames off |
| Women | 0.38 (3/8, 4 unclear) | n/a (auto ids; 1 far contact given to the near player) | 2/2 (4 unclear) | 5 another court's ball |

Recall is not measured (no person-made labels): on anchors — kinks of QC's own labelled ball paths — the build has an event
within 3 frames for 12 of 13 clean flights and 0 of 2 near the lens; the builder's own stretch reviews list missed serves.

## Open QC findings
- **QC error, corrected:** `_long_session` removed the people to save time; with ownership by players that leaves no ball. The
  builder was right not to add a fallback. The fixture keeps the people now (answer to question 4).
- **F-v2-26 depth (round 4).** A ball far behind a player looks, in the image, like a ball at his paddle. 8 of the 15 false hits
  are the ball of another court; in `pirates-women` 20 % of the hits have a ball box less than half the size a ball has at the
  hitter's depth (0.4 % in the other two clips); `reach` in the image is ≤ 1.5 m for 99 % of ALL hits in every clip (p99 1.29 · 1.15 · 1.51 m), so the
  image-plane test cannot see it. `pub_events.py` reports it (AC-3.5a).
- **F-v2-27 ball handling in dead time (6 of 15 false hits):** ball in the hand, bounced on the floor at the feet (typed `hit`),
  caught. Depth settles the floor bounces (contact on the ground); what is a shot is the rally stage's question (M4). 24 % / 22 % /
  38 % of the hits are a second hit by the same player within 1.0 s.
- **F-v2-25 near the lens:** anchors 0 of 2; builder: near-corner serves found at 281.6 s and 700.0 s, missed at 71.2 s. Decision
  on a dedicated ball model after the owner's labels give recall.
- **Hitter with wrong / missing players rows** (builder, Daytona 485–497 s after the end change: three hits given to the wrong
  id; QC's audit sample: none). The identity sample (55 labelled player-frames there) is too thin after the end change: QC adds
  labels there with the ≥ 200 extension.
- **Event `conf` is a constant 1.0** (builder's note): fill it in round 4 from the fit (depth agreement, residual).
- F-v2-19 (inserts: 0 events inside; 1 / 2 events inside outros), F-v2-15 throughput (ball + events 62 / 102 / 44 s on W).

## Data
`PBA_OWN_DIR` unset; at-spec D-OWN sessions/identity labels still missing. Own1 is **INTERIM**, not AC-2.4 evidence.
Fixed source: `runs/phase0-own1-before/detections.jsonl.gz`, 9,897 frames; never regenerated this round.
SHA256: `283ac61d21e20f85e5138e8218ae53d380ca79a5d3a863e3e920cd9fc84319ab`.
Roster: `qc/fixtures/own/own1_roster.json`, anchors at 457/6214. Round-5 .942/.972 used different detections.

## Builder log
(empty — M3 round 4; the round-3 log is in `archive/CURRENT_m3_round3_2026-11-13.md`)

## Questions - owner/QC
1. Owner decisions D16–D18 stand: v1 is accepted on the three public clips; low/corner cameras are in scope; runtime is reported.
2. After round 4: the events panel of the review page (AC-3.4); then **the owner labels ≥ 30 rallies of one clip** with it and
   signs them off — the only way AC-3.5 (precision AND recall) is really measured.
3. QC's own work: a fresh audit and fresh ball windows at the round-4 verdict; identity labels to ≥ 200 per clip with weight
   after Daytona's end change; a roster and ball labels for `pirates-women`.

## QC log / backlog
2026-11-13: M3 round 3 accepted on its gates; audit of 78 events; `pub_events.py` (label-free: reach, depth, dead-time handling,
inserts, anchors); AC-3.2 / AC-3.3 fail instead of skip; AC-3.5 measurement defined (ACCEPTANCE, QC_PROTOCOL §3b); SPEC §5.6 v2.7.
Backlog: M4 deletes the frozen identity activity; at-spec footage, second camera, PB Vision comparison, wall training.
