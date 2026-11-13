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

## QC verdict - M3 round 3
Accepted on its gates; AC-3.5 on real footage remains open. The complete QC verdict, tables and audit summary are
preserved verbatim in [the opening-state archive](archive/CURRENT_m3_round4_opening_2026-11-13.md).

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
2026-11-13 - M3 round 4, **Depth**. Fit gravity/quadratic drag plus independently calibrated box-size depth. Players validate contacts without constraining the fit. Publish supported XYZ/shot measurements; withhold ambiguous contacts. Ten new unit cases; existing/QC tests unchanged.

| Gate / invariant | Before -> after |
|---|---|
| AC-3.2 / 3.3 | 8 FAIL (no shots/XYZ) -> 8 PASS |
| AC-3.1 / ball tests / smoke | 8/11 P; smoke 57 P / 3 S -> unchanged |
| AC-3.5a O/D/W; AC-3.0b/c O/D | P/P/F -> P/P/P; PASS -> PASS |
| Full suite; G.4 | 523 P / 159 S (QC L) -> 541 P / 151 S / 0 F (W); G.4 56/56 table hashes identical |
| Own1 L5; public identity / coverage | .705/.812; 129/130, 55/55; .852/.904 -> unchanged |

| D-PUB | Hits/bounces before -> after | Flight+second correct/wrong before -> after | Ball + events W seconds |
|---|---|---|---|
| Orlando | 594/397 -> 186/372 | .991/.002 -> .991/.002 | 61.8 -> 1001.4 |
| Daytona | 492/348 -> 203/348 | .960/.012 -> .963/.008 | 101.6 -> 783.4 |
| Women | 553/341 -> 56/193 | no ball GT | 43.9 -> 615.5 |

Every hit has a shots row; speed coverage O/D/W = .710/.744/.589. All four players.parquet and detection-stream SHA256 hashes unchanged; `pba qc` 4/4 PASS. Ball/event budget 24 keys/688 lines -> 28/1,142 (2-D: 148); identity unchanged at 25/1,023.

Published audit: **13/15 false hits gone** (E2, E12, E13, E34, E37, E38, E49, E50, E64, E65, E66, E68, E70), including all eight foreign-ball hits. E33 (catch) and E46 (late) remain: valid depth does not prove paddle contact. Nine rally stretches inspected; near-camera serves still missed, and three post-end-change Daytona hitter ids remain wrong. Fresh QC audit and formal AC-3.5 precision/recall: **not verified by builder**. No new owner decision requested.

Full before/after tables, all 15 keys/reasons, residual/speed distributions, removed rows, rally counts, per-window probes, hashes and visual findings: [M3_ROUND4_EVIDENCE.md](M3_ROUND4_EVIDENCE.md). Evidence files/images: `runs/m3r4/` (untracked). Protected paths unchanged; no inference/downloads or review/M4 work.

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
