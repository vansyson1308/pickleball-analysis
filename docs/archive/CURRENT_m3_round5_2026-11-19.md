# CURRENT — project state

Updated: 2026-11-19 (QC: round-5 work in progress checked; **builder from now on = Claude Code on the owner's PC**, DECISIONS D19). Branch `v2`. Owner: Anh Sơn. Builder: Claude Code (local; Codex until round 5). QC: Claude (cloud).
Authority: DECISIONS → SPEC → ACCEPTANCE/API_CONTRACT; plan: `prompts/BUILD_BRIEF.md`.

## Milestones (QC keeps this table; builder edits the Builder log only)
| Milestone | State | Gate status |
|---|---|---|
| M0 Foundation | PASS (2026-11-07) | AC-0.1–0.7 |
| M1 Calibration | PASS (2026-11-07) | AC-1.4 to re-run on at-spec footage |
| M2 Players v2 | CLOSED for v1 on D-PUB (2026-11-12) | AC-1.6, 1.7, 2.1–2.6, R15, R15b, R16 |
| M3 Ball — rounds 1–3: 2-D track, contacts | ACCEPTED (`1b70f6c`, `1c347c5`, `4e4f85c`) | AC-3.0a/b/c, AC-3.1 |
| M3 round 4: depth — the 3-D fit | `e278744` RETURNED; fit kept | AC-3.2 / 3.3 / 3.5a PASS |
| M3 round 4b: recall with depth | **`8f68f74` A ACCEPTED · `db8da2a` B RETURNED (QC 2026-11-16)** | env PASS, runtime PASS, identity unchanged; **crossings .842 / .626 / .531; hit precision 7/13 · 5/10 · 3/5** |
| **M3 round 5: candidates, typing, evidence + `pba label --mode contact`** | **current** — work in progress uncommitted on the owner's PC (QC check 2026-11-19) | AC-3.5b .808 / .706 / .562 (FAIL / FAIL / PASS); AC-3.1b weak .849; AC-3.4 tool built |
| Owner's labels (≥ 30 rallies × 2 roster clips) → M3 round 6 (AC-3.5 on labels; M3 closes) → M4 → M5 → M6 → M7 | not started | — |

`qc/CURRENT_MILESTONE` = 3. Earlier state/logs: [`archive/`](archive/) (`CURRENT_m3_round4b_2026-11-16.md` = the builder's round-4b log, verbatim; evidence `M3_ROUND4B_EVIDENCE.md`).

## QC verdict — M3 round 4b (`8f68f74` + `db8da2a`): A ACCEPTED, B RETURNED
QC-owned paths untouched; ruff clean; budgets at their caps (27 keys; ball + event lines 1,200 / 1,200). Audit log:
`qc/audits/m3_round4b_events_audit.json` (58 fresh events, 24 crossings, Daytona's lost hits, paddle evidence).

| Check | Builder (W) | QC (L, pandas 3.0.5) |
|---|---|---|
| A: copy-on-write | PASS | **PASS** — reanalyze of all three clips exits 0 (143 / 121 / 79 s) |
| A: ball + event stage | 120 / 138 / 72 s ≤ 185 / 305 / 132 | **90.8 / 78.9 / 46.8 s ≤ 116 / 187 / 64 — PASS** |
| Identity / players | unchanged | players hashes unchanged on L; identity 129/130, 55/55 |
| AC-3.0b/c, AC-3.5a | PASS | PASS / PASS (behind-hitter .000 / .000 / .010) |
| **AC-3.5b crossings** | .843 / .626 / .545 FAIL | **.842 / .626 / .531** (probe corrected: overlays, end changes, jump cuts — changes 1 crossing); `4e4f85c` .797 / .703 / .545 |
| **Fresh audit, hit precision** | not verified | **7/13 · 5/10 · 3/5** decided (3 / 6 / 5 unclear); round 4 .71 / .70, round 3 .84 / .61 |
| False hits (13) | — | 8 ball in the hand / at the feet in dead time · 2 floor bounces typed hit · 2 rings with no contact · 1 another player's contact |
| Retention | R3 hits 25/30, R4 hits 36/37 | R3 true hits orl 15/16, day 8/11, wom 1/3; R4 true hits 36/37; **R3 false events back: 14 (6 another court's ball); R4 hand hits 10/11** |
| Unexplained crossings, 24 on strobes | — | **13 a visible missed contact** · 2 hitter out of frame / occluded · 6 false bounce (net 4, overlay 1, other court 1) · 3 unclear |
| Daytona regression | — | 16 crossings where round 3 had a hit and round 4b has **no event at all** (list in the audit) |
| Paddle evidence | — | a paddle box within 40 px of the ball at **2 of 67** verified hits; 0 of 13 hand events; pose not stored |
| Shots with a speed | 94 / 114 / 40 of 503 / 406 / 363 | reported (round 4: 132 / 151 / 33 of 186 / 203 / 56) |

**Why M3 does not close — objective vs. method (QC + PM, 2026-11-16).**
- *Objective (the inputs cannot tell):* a ball in the hand vs. on the paddle — the stored paddle boxes are no evidence and pose
  is not stored, and dead time is about half of every clip; hitters at the frame edge or behind a near player (2 of 24);
  `pirates-women`: the ball is tracked in a median 0.47 of the frames between two bounces (0.99 / 0.86 in the roster clips).
- *Method (the information is in the frames):* 13 of 24 unexplained crossings are contacts a person sees; Daytona lost 16 of
  round 3's crossings outright; round 4b dropped the depth veto without putting evidence in its place, so floor bounces and
  rings without contact are typed hit and another court's ball is back; one decision does two jobs (is there a contact / what
  touched it), and three rounds of tuning moved errors between precision and recall (.84/.61 → .71/.70 → .54/.50 vs.
  crossings .80/.70 → .33/.43 → .84/.63).
- *QC:* one probe flaw (overlays) — corrected; the women's 0.70 is moved to the M3b ledger (≥ 0.53, no regression).
- **Decision:** keep A; split the event stage (SPEC §5.6 v2.9): **round 5** candidates (recall) + typing of the unambiguous kinds
  + evidence in `contacts.parquet` + `pba label --mode contact` / `pba eval-events`; then the owner labels ≥ 30 rallies of the
  two roster clips; **round 6** fits the typing on one clip's labels and is measured on the other's (AC-3.5 ≥ 0.85). No gate is
  lowered for the roster clips; the formal precision gate moves to where the evidence exists (labels).

## Open QC findings
- **F-v2-32 dead-time handling (round 5 → 6):** 8 of 13 false hits, 10 of 11 round-4 hand hits still emitted. Not separable by one
  number (height above the feet: hand median 1.17 m, true 0.71, true p90 1.22; speed out overlaps); the next-bounce side and the
  rally around the contact are the evidence; fitted on labels in round 6.
- **F-v2-33 Daytona regression (round 5):** 16 crossings (audit `daytona_lost_r3_hits`) — no event at all where round 3 had a hit.
- **F-v2-34 unambiguous mistypes (round 5):** floor bounce typed hit (G209, G236), ring without contact (G238, G253), another
  court's ball back (round-3 keys E37, E38, E46, E49, E50 and others).
- **F-v2-36 3-D contact depth overconfident on D-PUB (round 5 → 3-D on real):** at true contacts the fit puts the ball 2–6 m from
  the hitter with σ 0.05–0.5 m (Daytona D05–D12, 8 of 8 strobe-checked; audits 3/56), while on the simulator the same test only
  removes false hits. Until fixed, depth may not veto or retype a contact; AC-3.1b `weak_detector` precision 0.85 (0.90 returns
  with the fix). Speeds and landing points use the same fit: their accuracy on real footage is unverified (M4/M5 risk).
- **F-v2-37 missed far-side contacts at the net (round 5):** 17 of 32 judged unexplained crossings (audit `m3_round5_wip`,
  X401–X416 + the round-4b keys still open); 2 more are contacts typed floor (X412, X414).
- **F-v2-38 QC fixture gap, closed 2026-11-19:** 9 promo overlays were missing from the three timelines (one made a false bounce);
  added from a 1-frame-per-3-s scan. Every probe number before 2026-11-19 used the older timelines.
- **F-v2-35 false bounces at the net (round 5, reported):** 4 of 24 judged crossings start or end on a "bounce" at the net
  (ball into the net / net cord). Bounce precision on the fresh sample 3/5 · 2/3 · 2/2.
- **F-v2-25 near the lens**, **hitter after Daytona's end change**, **`landing` for few shots**, **net clearance < 0** — reported.
- F-v2-19 inserts (0 events inside), K20 / K22 contact KPIs empty (M5). Closed: F-v2-28 (copy-on-write), F-v2-31 (runtime).

## Data
`PBA_OWN_DIR` unset; at-spec D-OWN sessions/identity labels still missing. Own1 is **INTERIM**, not AC-2.4 evidence.
Fixed source: `runs/phase0-own1-before/detections.jsonl.gz`, 9,897 frames; never regenerated this round.
SHA256: `283ac61d21e20f85e5138e8218ae53d380ca79a5d3a863e3e920cd9fc84319ab`.
Roster: `qc/fixtures/own/own1_roster.json`, anchors at 457/6214. Round-5 .942/.972 used different detections.

## Builder log
**M3 round 5 hand-back (Claude Code, 2026-11-19)** — evidence: [`M3_ROUND5_EVIDENCE.md`](M3_ROUND5_EVIDENCE.md). Commits `c5c93fb`
(xdist), `676a2b8` (part C, pushed first), `d760dea` (A+B), docs. Hypothesis: candidates + typing from depth-independent evidence.
- **C (AC-3.4):** `contacts_complete` (key `C`); verdict only on the candidate within ±3 frames, frame stays, Space pauses on
  candidates; `eval-events` recall in complete rallies, precision in all, coverage printed; owner protocol + commands in LABELS.md.
- **A (F-v2-36):** fitted depth is evidence only (no veto, no retype); hitter reassignment kept — cross-net 24 / 20 / 14
  (Orlando / Daytona / women; QC D01, D03, D04 among them, right); dev hitter 77/78.
- **B:** duplicates of one impulse merged whoever each copy names (2-D F-test); a 2-D upward turn in a player's reach becomes
  his contact when the box size excludes the floor and fits him and the two depths are separable (per-clip box scale from
  floor contacts away from players). Tried and rejected, with numbers: feet rule, reverse size rule, vertical reach.
- **Sim:** AC-3.1b clean .927 / .959 PASS, weak .853 / .874 PASS (WIP .849); **AC-3.1 bounce F1 `end_change_match` .898 FAIL**
  (Part A: the fit had retyped 2-D hits as floor) — Questions 5. Acceptance suite (`-n 6`): 161 passed, 151 skipped, 2 failed (those two).
- **D-PUB final (`pba reanalyze`, idle):** crossings **.828 / .777 / .594** (WIP .808 / .706 / .562; gates .85 / .85 / .53:
  FAIL / FAIL / PASS); AC-3.5a, AC-3.0b/c PASS; stage 116.5 / 136.2 / 67.1 s ≤ 185 / 305 / 132; players hashes unchanged;
  hits 600 / 499 / 416, shots with a speed 163 / 170 / 75.
- **Dev audits:** true hits still `hit` 78/82 (95.1 %); true bounces floor 44/45; contact typed floor 1/3 fixed (E59); floor
  typed hit 0/4, ring 0/2, hand 0/23 caught (not separable in 2-D: round 6); other court 4/8 (E70 lost with `flights_outside`).
- **F-v2-37 (17 crossings):** track gap 6, smooth path 1, reach 1.6 m 1, hitter without players row 1, fixed by part A 3,
  by the size lift 4, one dissolved by a wrong lift (X314). Daytona's 16: explained 11, pair changed 4, wrong side 1 (26195).
- **Part D:** error along the camera ray; far contacts 0.67–0.84 of the hitter's depth; not size term, drag or focal (court
  points pin it); σ is pixel noise only; leading hypothesis spin — test and fix proposed in the evidence.
- Not verified: QC's fresh audit (AC-3.5c); owner labels. Questions 5–6.

## Questions - owner/QC
1. Owner decisions D16–D18 stand: v1 is accepted on the three public clips; low/corner cameras are in scope; runtime is reported.
2. **As soon as part C (the labelling tool) is pushed, the owner labels ≥ 30 rallies of `pirates-orlando-men` and of
   `pirates-daytona`** with `pba label --mode contact` (QC estimate: 1–1.5 h per clip; mark each rally `C` = all contacts done) and signs them off — the only way AC-3.5 is measured
   and the only data the round-6 typing may be fitted on. QC labels one rally first to check the tool.
3. Owner decision requested (DECISIONS): may round 6 fit a small learned contact classifier (on stored evidence + a ball crop)
   if rules on the labels do not reach AC-3.5? QC recommends yes, with the held-out-clip rule and no new detector run.
4. QC's own work: a fresh audit, retention, crossings strobes and fresh ball windows at every verdict; a roster and ball labels for
   `pirates-women`; identity labels to ≥ 200 per clip with weight after Daytona's end change.
5. **Builder (round 5): AC-3.1 bounce F1 on `end_change_match` is .898 (≥ .90), auto and roster.** It passed in the WIP only
   because the fitted depth retyped 2-D "hits" at a bounce as floor — the retype QC's 2026-11-19 change forbids (F-v2-36).
   Simulator decomposition: 18 missed bounces are 2-D breaks typed hit within a player's reach; 5 false bounces are far
   contacts outside the 1.5 m reach sphere. No 2-D evidence I measured separates them without costing D-PUB (evidence doc).
   Same situation as AC-3.1b weak precision: QC to decide the gate until the depth fix (e.g. ≥ 0.89 like 0.85 there).
6. **Builder: AC-3.5b Orlando .828 / Daytona .777.** Of the unexplained crossings, 9 / 15 are a visible break at the image edge
   whose hitter has **no players row** (out of frame at the near corners); 6 of the 17 judged ones are a track gap ≥ 8 frames at
   the contact. Emitting a hit for an unseen hitter (his position interpolated between his rows: 28 / 26 breaks per clip) would
   break AC-3.5a "hits without a players row ≤ 0.02". Options: (a) exclude from AC-3.5b the crossings whose first-side player has
   no players row at the hit (a camera limit, like `near_camera`); with them excluded: 101/113 = .89, 87/97 = .90;
   (b) allow such hits and count them apart in AC-3.5a; (c) keep both gates — then 0.85 is out of reach on Daytona this round.
7. **Builder: keep the box-size lift (floor → paddle)?** It retypes 14 / 19 / 9 candidates (Orlando / Daytona / women) and
   explains X301, X404, X317, X406. My strobes of 8 of its lifts: 5 contacts, 2 floor bounces made hits (Daytona 24693, 45486),
   1 unclear (27565); on the dev audits it fixes E59 and costs none. AC-3.5c counts floor bounces typed hit; without the lift the
   crossings read about .81 / .73 (part A alone). Your fresh audit decides; dropping it is a one-line revert.

## QC log / backlog
2026-11-19: round-5 work in progress (owner's PC, uncommitted) staged and re-run on L — identical; audit `m3_round5_wip` (16 crossings,
12 Daytona contacts); 9 overlays added to the timelines; AC-3.1b weak precision 0.85 (F-v2-36); AC-3.4 `contacts_complete`;
DECISIONS D19 recorded; `CLAUDE.md` role split, `.claude/skills` + `.claude/agents` for the Claude Code builder.
2026-11-16 (b): M3 round 4b — A accepted, B returned; audit of 58 events + 24 crossings + Daytona's 16 lost hits + paddle
evidence; `pub_crossings.py` corrected (overlays, end changes, jump cuts; women ≥ 0.53); `keys.py` cap 1,350 with
`events/contact*.py`; SPEC §4.2 `contacts`, §5.6 v2.9; ACCEPTANCE round 5 / round 6; API_CONTRACT; QC_PROTOCOL §3c; BUILD_BRIEF §1.
2026-11-16: M3 round 4 returned; audit of 78 events + 16 crossings; `pub_crossings.py` (label-free recall, validated on sim
truth and by strobe); `test_env.py` (copy-on-write); runtime budget; ACCEPTANCE M3 (AC-3.5b, round 4b), SPEC §5.6 v2.8,
QC_PROTOCOL §3c, BUILD_BRIEF §1.4.
Backlog: M4 deletes the frozen identity activity; at-spec footage, second camera, PB Vision comparison, wall training.
