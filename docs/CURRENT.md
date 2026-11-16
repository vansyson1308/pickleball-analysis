# CURRENT — project state

Updated: 2026-11-16 (QC: M3 round 4 RETURNED — the 3-D fit is kept, half of the real contacts are not; **round 4b = recall with depth**). Branch `v2`. Owner: Anh Sơn. Builder: Codex. QC: Claude.
Authority: DECISIONS → SPEC → ACCEPTANCE/API_CONTRACT; plan: `prompts/BUILD_BRIEF.md`.

## Milestones (QC keeps this table; builder edits the Builder log only)
| Milestone | State | Gate status |
|---|---|---|
| M0 Foundation | PASS (2026-11-07) | AC-0.1–0.7 |
| M1 Calibration | PASS (2026-11-07) | AC-1.4 to re-run on at-spec footage |
| M2 Players v2 | CLOSED for v1 on D-PUB (2026-11-12) | AC-1.6, 1.7, 2.1–2.6, R15, R15b, R16 |
| M3 Ball — rounds 1–3: 2-D track, contacts | ACCEPTED (`1b70f6c`, `1c347c5`, `4e4f85c`) | AC-3.0a/b/c, AC-3.1 |
| M3 round 4: depth — the 3-D fit | **`e278744` RETURNED (QC 2026-11-16)** | AC-3.2 / 3.3 PASS, AC-3.5a PASS, no other-court ball in the audit; **crash under pandas copy-on-write; hit precision .71 / .70; crossings explained .33 / .43 / .16; ball + event stage ×16** |
| **M3 round 4b: recall with depth** | **current** | `test_env.py` fails on `e278744`; AC-3.5b fails in all three clips; audit precision < .85 |
| Events review / labelling tool + owner's labels (AC-3.4, AC-3.5) → M4 (+clips) → M5 → M6 → M7 | not started (ScoreEngine 82/82 merged) | — |

`qc/CURRENT_MILESTONE` = 3. Earlier state/logs: [`archive/`](archive/) (`CURRENT_m3_round4_2026-11-16.md` = the builder's round-4 log, verbatim; evidence `M3_ROUND4_EVIDENCE.md`).

## QC verdict — M3 round 4 (`e278744`): RETURNED
QC-owned paths untouched; ruff clean; budgets at their caps (ball keys 28/28 with `ball:` 14/14; ball + event lines 1,142/1,200).
What is kept: the fit (AC-3.2 / 3.3 on D-SYN), the removal of another court's ball (0 of 78 audited events), metric shots where the
flight is observed, `conf` that means something, identity untouched (players tables W = L to 1e-12; identity 129/130, 55/55).

| Check | Builder (W) | QC |
|---|---|---|
| Full suite | 541 P / 151 S / 0 F (W, pandas 2.3.3) | **L (pandas 3.0.5): every analysis with a fitted flight crashes** — `physics/flights.py:210` writes into a read-only `to_numpy()` view. With a one-line `.copy()` in a scratch worktree: unit tests 355 P / **26 F** on `e278744` → 381 P / 0 F; AC-3.1 + 3.2 + 3.3 16 / 16 PASS (the builder's claim holds); the full L suite was stopped at 22 % after 3 h (stage ×16) |
| Same build, W vs L (with the fix) | — | Orlando events identical (186 hits, 372 bounces, frames / types / players) |
| AC-3.5a (possible contacts) | P / P / P | P / P / P |
| Ball gates AC-3.0b/c | PASS | PASS (flight .991/.002 · .978/.009) |
| **QC audit, 78 fresh events** (`qc/audits/m3_round4_events_audit.json`) | not verified | hit precision **.71** (12/17) · **.70** (14/20) · 1.00 (11/11); hitter 25/25; bounces 9/9 · 8/8 · 4/4; no other-court ball; **all 11 false hits = ball in the hand** (drop-serve release, toss, catch) |
| Retention of round-3's verified events | — | true hits **14 of 30** still emitted (orlando 6/16, daytona 6/11, women 2/3); true bounces 15 of 17 |
| Crossings explained (`pub_crossings.py`, label-free recall) | — | `4e4f85c` .798 / .703 / .559 → **`e278744` .327 / .425 / .161**; 12/12 unexplained crossings judged on strobes = missed paddle contacts; 2 of 3 need a FAR-side hitter |
| D-SYN hit recall / precision (high_fps, end_change_match; clean / `weak_detector`) | AC-3.1 PASS | end_change_match (293 hits): `4e4f85c` clean .925 / .922, weak .819 / .842 → `e278744` .857 / .977, **.700** / .976 (new AC-3.1b fails on both); high_fps (44): .955 / .955, .977 / .896 → .909 / .952, .864 / 1.0 |
| Ball + event stage | 61.8 → 1,001 s (orlando, W) | L 38.7 → 633 s (orlando; with the fix) |
| Shots | speed for .71 / .74 / .59 of hits | speed median 10 m/s, p95 18, max 32; landing for 23 / 37 / 1 shots only |

## Open QC findings
- **F-v2-28 copy-on-write crash (round 4b, part A):** `pyproject.toml` allows pandas ≥ 2.0; pandas 3 makes `to_numpy()` views
  read-only. Reproduced on pandas 2.3.3 with `mode.copy_on_write`; `tests/acceptance/test_env.py` (new, QC-owned) fails on
  `e278744` there and on L, passes with QC's one-line scratch fix. The builder's machine cannot see it without the option.
- **F-v2-29 recall (round 4b, the hypothesis):** "no supported metric flight" removed true contacts along with false ones. The
  13 false hits that disappeared were removed mostly for that reason (builder's table: 10 of 13), not by depth contradicting
  them; the same rule removed 16 of 30 verified true hits. SPEC §5.6 v2.8: depth vetoes only what it contradicts.
- **F-v2-30 ball in the hand (round 4b):** 11 of 11 false hits of the fresh audit. Measured on them: contact z median 1.16 m
  (true hits 0.75), speed_out ≈ 5 m/s where measured (true hits median 9.7, but 2.6 and 4.9 occur), apex ≈ contact height. No
  single number separates them; what the ball does at the hand is the evidence. A real paddle tap before a serve stays a hit.
- **F-v2-31 runtime:** ball + event stage ×16 (W 61.8 → 1,001 s; L 38.7 → 633 s); full suite on W 2 h 12 min. Budget from
  round 4b: ≤ 3 × the round-3 time on the same machine (ACCEPTANCE M3).
- **F-v2-25 near the lens** (unchanged), **hitter after Daytona's end change** (builder: 3 wrong ids at 485–497 s; QC's audits:
  0 of 25 + 26 decidable), **`landing` for few shots** (23 / 37 / 1) and **net clearance < 0 for 10 / 9 / 2 shots** — reported.
- F-v2-19 inserts (0 events inside; 1 in daytona's outro), K20 / K22 contact KPIs empty (M5).

## Data
`PBA_OWN_DIR` unset; at-spec D-OWN sessions/identity labels still missing. Own1 is **INTERIM**, not AC-2.4 evidence.
Fixed source: `runs/phase0-own1-before/detections.jsonl.gz`, 9,897 frames; never regenerated this round.
SHA256: `283ac61d21e20f85e5138e8218ae53d380ca79a5d3a863e3e920cd9fc84319ab`.
Roster: `qc/fixtures/own/own1_roster.json`, anchors at 457/6214. Round-5 .942/.972 used different detections.

## Builder log
**M3 round 4b, A complete; B in progress.** A fixes the owned NumPy mask and compiles the same DOP853 physics with integrated sensitivities; no thresholds/contact rules changed. [Evidence and complete hashes](M3_ROUND4B_EVIDENCE.md).

| A check | Before → after (W) |
|---|---|
| Copy-on-write | FAIL → PASS; physics/reference/Jacobian + env: 22 P, 113.20 s |
| Ball+events seconds O / D / women | 1001.43 / 783.42 / 615.51 → **123.42 / 128.63 / 74.23** (within 185 / 305 / 132); own1 160.59 → 17.51 |
| Outputs | Hit frames/ids and shot keys unchanged. Numerical values differ; women bounce 20578 and own1 bounce 6645 lose metric support; women ball rows 3809–3814 removed. Exact differences/hashes in evidence. |
| Identity / inputs / budget | Four players and four detection hashes unchanged; M2 25/1023, M3 28/1200 (2-D 148); ruff PASS |

B hypothesis: absent depth does not veto supported 2-D contacts; hand handling is not a paddle hit. Baseline AC-3.1b recall/precision .857/.977 and .700/.976; crossings .327/.425/.161. Final gates, retention, full suite and visual limits pending B. Actual pandas 3 on L: **not verified by builder**.

## Questions - owner/QC
1. Owner decisions D16–D18 stand: v1 is accepted on the three public clips; low/corner cameras are in scope; runtime is reported.
2. After round 4b: the events panel of the review page (AC-3.4); then **the owner labels ≥ 30 rallies of one clip** with it and
   signs them off — the only way AC-3.5 (precision AND recall) is really measured.
3. QC's own work: a fresh audit, a retention check and fresh ball windows at every verdict; identity labels to ≥ 200 per clip
   with weight after Daytona's end change; a roster and ball labels for `pirates-women`.

## QC log / backlog
2026-11-16: M3 round 4 returned; audit of 78 events + 16 crossings; `pub_crossings.py` (label-free recall, validated on sim
truth and by strobe); `test_env.py` (copy-on-write); runtime budget; ACCEPTANCE M3 (AC-3.5b, round 4b), SPEC §5.6 v2.8,
QC_PROTOCOL §3c, BUILD_BRIEF §1.4.
Backlog: M4 deletes the frozen identity activity; at-spec footage, second camera, PB Vision comparison, wall training.
