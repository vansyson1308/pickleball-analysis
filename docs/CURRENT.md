# CURRENT — project state

Updated: 2026-11-26 (QC: **M5 round 2 — A, B accepted; MVP-eight fixtures 26/26 and kitchen without ankles PASS; AC-4.7 short (4 of 5); M5 round 3 current, M5's last (D27)**)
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
| M3 round 5: candidates, typing, evidence + `pba label --mode contact` | **`676a2b8` C ACCEPTED · `d760dea` A+B ACCEPTED as the candidate layer (QC 2026-11-19)** | crossings .894 / .845 / .679 (new probe); hit precision 8/14 · 10/14 · 2/5; AC-3.5c FAIL → round 6 |
| M3 round 6: pose (A), rally decoder (B), depth (C), verify mode (D) — no manual labels (D20, D21) | **A, D ACCEPTED · B gates FAIL · C open (QC 2026-11-19)** | hits .55 / .84, bounces 5/9 · 4/10, hitter 11/12 · 19/19, crossings PASS |
| M3 round 7: serve + players segment the match (A), paddle ↔ floor (B), anchored depth (C), self-training (D) | **A, B ACCEPTED as steps · gates FAIL · C, D not shipped (QC 2026-11-20)** | hits .70 / .75, bounces 4/9 · 6/9, hitter 18/21 · 20/21, retention .884, dead 19/50 |
| M3 round 8: point segmentation serve to serve (A), typing inside the point (B) | **A, B ACCEPTED as steps · gates FAIL (QC 2026-11-21)** | hits .67 / .90 (in play .83 / .96), bounces 9/10 · 5/8, recall .82 / .81, retention .830, `pub_score` Daytona PASS |
| M3 round 9 (D22): one rally per point (A), a candidate for every contact (B) | **A, B ACCEPTED · D22 gates FAIL (QC 2026-11-21)** | recall .80 / .69, in-play hits .85 / .80, bounces .94 / 1.00, hitter .98 / .91, retention .866 |
| M3 round 10 (D23): learned contact scorer, leave-one-clip-out | **ACCEPTED · M3 CLOSED (QC 2026-11-21)** | in-play hits .99 / .86, bounces 1.00 / .90; short → AC-4.6: recall .77 / .78, hitter Daytona .89, retention .80, sim recall .90 / .77 |
| M4 round 1: learned transitions (A), outcome and score (B) | **A, B ACCEPTED as steps · gates FAIL (QC 2026-11-23)** | AC-4.1 82/82; D-SYN winner 33/43, two-bounce 7/18, finals 0/3; D-PUB in-play hits .92 / .93, bounces 1.00 / .85, hitter .96 / .93 (PASS), recall .83 / .81, retention 172/216, dead 22/81; Daytona overlay winner .585 |
| M4 round 2 (D24): simulator domain (A), score from the serves + kitchen from ankles (B) | **A, B ACCEPTED (QC 2026-11-24)** | AC-4.6 sim recall .952 / .826 PASS, shot idx .993 PASS; winner 37/43, two-bounce 14/18, finals 0/3, parity 2/12 false, kitchen 7/9 + 0/15 with ankles; D-PUB in-play hits .95 / .90, bounces 1.00 / 1.00, hitter .96 / .92 (PASS), recall .80 / .71, retention 173/216; Daytona winner 21/41 |
| M4 round 3 (D24, last): shot types (A), the simulator's point accounting (B) | **A, B ACCEPTED · M4 CLOSED (QC 2026-11-25, D25)** | shot types .908, kitchen with ankles 13/15, AC-4.1, shot idx, AC-4.6 sim recall PASS; carried as AC-4.7: winner 40/43 paired, two-bounce 14/18, finals 0/3, parity 2/12, kitchen 8/9; D-PUB carried to M5's close |
| M5 round 1 (D25): serves and rally edges (A, AC-4.7), the first KPIs (B) | **A0, A, B ACCEPTED (QC 2026-11-26)** | K1, K3, K4, K5, K11, K15, K18–K20 fixtures 18/18, AC-5.3 K3 .025 s / K18 .009 m PASS; AC-4.7: winner 38 of 41 paired, two-bounce 15/18, finals 0/3, parity 2/12, kitchen 8/9; stage time women 78.3 s |
| M5 round 2 (D26): AC-4.7 (A), the rest of the MVP eight (B) | **A, B ACCEPTED (QC 2026-11-26)** | fixtures 26/26; kitchen without ankles 9/9 PASS; AC-4.7: winner 39 of 42 paired, two-bounce 16/18, finals 1/3, parity 1/4 · 1/12; D-PUB events = round 1 |
| **M5 round 3 (D27, last): AC-4.7 (A), KPIs on real footage and the last KPIs (B)** | **current** | ACCEPTANCE M5 round 3; then M5 closes |
| M5 closes (D26, D27) → M6 (pose, technique incl. K22 / K23) → M7 | not started | — |

`qc/CURRENT_MILESTONE` = 5. Earlier state/logs: [`archive/`](archive/) (`CURRENT_m5_round2_2026-11-26.md` = the builder's M5 round-2 log and questions 47–50, verbatim; `CURRENT_m5_round1_2026-11-26.md` = the builder's M5 round-1 log and questions 43–46, verbatim; `CURRENT_m4_round3_2026-11-25.md` = the builder's M4 round-3 log and questions 41–42, verbatim; `CURRENT_m4_round2_2026-11-24.md` = the builder's M4 round-2 log and questions 37–40, verbatim; `CURRENT_m4_round1_2026-11-23.md` = the builder's M4 round-1 log and questions 33–36, verbatim; `CURRENT_m3_round10_2026-11-21.md` = the builder's round-10 log and questions 26–32, verbatim; evidence `M3_ROUND10_EVIDENCE.md`, sample `M3_ROUND10_AUDIT.jsonl`).

## QC verdict — M5 round 2 (`a4a84df` A, `ed63894` B): A, B ACCEPTED → round 3, M5's last (D27)
L reproduces the hand-back exactly (roster hits and bounces = round 1, women +1 hit; rallies 62 / 52 / 35; players byte-identical); `test_m4.py` + `test_score.py` + `test_metrics.py` (the builder's 26) + `test_m5.py` + AC-3.1b: 121 passed, 4 failed — exactly AC-4.7's four; unit 551 passed, 1 failed on pandas 3.0.5 (F-v2-64);
re-judge 20/24 with one difference where the builder is more lenient → the round-2 sample is not used; round 1's reading stands (same events),
QC's own full sample at M5's close. Audit `qc/audits/m5_round2_events_audit.json`.

| M5 round 2 | Value | Gate | Reading |
|---|---|---|---|
| KPI fixtures (MVP eight) · schema · AC-5.3 | 26/26 · valid · pass | all | **PASS** (5 new QC fixtures for round 3 fail by design) |
| Kitchen without ankles | **9/9** | .90 | **PASS** (AC-4.7 item closed) |
| AC-4.7: winner · two-bounce · finals · parity injected · false | 39 of 42 paired · 16/18 · 1/3 · 1/4 · 1/12 | 43 paired ≥ .95 · .90 · .90 · all · ≤ .10 | FAIL → round 3 A |
| Daytona overlay winner · server | 21/41 · 15/22 | .85 at close | unchanged |
| D-PUB coverage: serve landings · typed shots after the return | 1 / 5 / 0 · 7–11 % | targets 50 % (round 3) | F-v2-58 |

## Open QC findings
- **F-v2-62 an inferred point in dead time (M5 round 2 A → round 3 A):** Orlando 344.83 s (rally 61, `inferred`, `score_mismatch`)
  between 341.66 and 349.23 with one formation only; the scoreboard holds. Round 3: an inferred point needs its own formation.
- **F-v2-64 `popup_converted` differs by pandas version (M5 round 2 B → round 3, builder):** on L (pandas 3.0.5, allowed by
  `pandas>=2.0`) `test_shot_columns.py::test_shots_outside_a_rally_or_without_a_team_get_null_columns` fails: an answer with no team
  (NaN, not None) counts as the opponent's, so a pop-up reads converted. Fix with `pd.isna`, as F-v2-54.
- **F-v2-63 out / net ends decoded `unknown` (M5 round 2 → round 3 A):** 9 wrong simulator winners where the next serve decides.
- **F-v2-60 one-shot serve faults the scorer rates out of play (M5 round 1 → round 2 A):** 10 of the 16 unpaired true simulator
  rallies; P(play) .15–.72 against .84 in play; the serve-fault prior then wins.
- **F-v2-61 identity swaps decide two simulator calls (M5 round 1 → round 2 A, Answer 45; parity 53.00 and 249.43 remain, reported to the owner 2026-11-26):** two_bounce 109.70, parity 53.00 (and
  full_game_201 451.2); identity stays frozen, the outcome reads `identity_doubt`.
- **F-v2-58 shot types `unknown` on real footage (M4 round 3):** 91 / 89 / 93 % of the shots after the return; 122 / 146 / 53 of them have
  no fitted outgoing flight (`speed_out`): the 3-D fit's coverage on D-PUB (with F-v2-36). Limits every KPI that reads shot types.
- **F-v2-59 (closed in M5 round 1: women 78.3 s) stage time up with the typing (M4 round 3):** women 79.4 → 113.6 s (≤ 132), roster clips about +63 s each, half of women's
  rise from refitting flights; Answer 41's reuse is M5 round 1 A0.
- **F-v2-56 dead-time bounces right after a point (M4 round 2 A, Daytona):** QC's difference audit: 3 added (889.4, 859.1, 124.4 s,
  each within 2 s after a score change), 0 removed; Orlando unchanged. Carried with AC-4.5; round 3 must not grow it.
- **F-v2-57 (closed in M4 round 3: 13/15, 0 false) the kitchen rule never fires with ankles (M4 round 2 B → round 3 B):** `test_nvz_faults_called_with_pose`: 0 of 15 gross
  faults (0.48–1.08 m inside) called; seed 7 with pose: 9/9 `unknown`.
- **F-v2-50 kitchen faults from the tracker's foot point (M4 round 1 → round 2 B: ankles at their height, 3 / 1 / 0 per clip; open with F-v2-57):** 5 / 12 / 2 per clip; on Daytona 6 of the
  12 decide the wrong winner. SPEC 5.7 reads pose ankles.
- **F-v2-51 net-tape balls credited to the far player (M4 round 1, open):** 3 of Orlando's 5 false hits (OR41P052, P064, P079;
  QC M41O09); they now sit in the corpus as `none`. A wrong hit there also turns a `net` end into a wrong winner.
- **F-v2-52 simulator serve-fault rallies missed (M4 round 1 → round 2 A):** P(play) .30–.35 for the simulator's serves
  against a median .84 inside rallies — the D-PUB-only scorer's domain gap; it binds every D-SYN score gate and AC-4.6.
- **F-v2-54 (closed in M4 round 2) unit test tied to pandas 2 (M4 round 1, builder):** `test_rally_decode.py::test_the_receiver_of_one_rally_is_not_the_next_rallys`
  fails on L (pandas 3.0.5, allowed by `pandas>=2.0`): `server_id` is NaN, not None. Use `pd.isna`; L: unit 505 passed, 1 failed.
- **F-v2-53 pirates-women is rally scoring to 21 (QC, 2026-11-23):** its runs used side-out to 11, so its score and parity
  numbers are not meaningful; from round 2 its runs pass `score: {scoring: rally, game_to: 21, win_by: 1}`.
- **F-v2-32 dead-time handling (round 5 → 6):** 8 of 13 false hits, 10 of 11 round-4 hand hits still emitted. Not separable by one
  number (height above the feet: hand median 1.17 m, true 0.71, true p90 1.22; speed out overlaps); the next-bounce side and the
  rally around the contact are the evidence; fitted on labels in round 6.
- F-v2-33 Daytona regression — closed in round 5 (11 of 16 explained, 4 pairs changed, 1 wrong side).
- **F-v2-34 unambiguous mistypes (round 5):** floor bounce typed hit (G209, G236), ring without contact (G238, G253), another
  court's ball back (round-3 keys E37, E38, E46, E49, E50 and others).
- **F-v2-36 3-D contact depth overconfident on D-PUB (round 5 → 3-D on real):** at true contacts the fit puts the ball 2–6 m from
  the hitter with σ 0.05–0.5 m (Daytona D05–D12, 8 of 8 strobe-checked; audits 3/56), while on the simulator the same test only
  removes false hits. Until fixed, depth may not veto or retype a contact; AC-3.1b `weak_detector` precision 0.85 (0.90 returns
  with the fix). Speeds and landing points use the same fit: their accuracy on real footage is unverified (M4/M5 risk).
- **F-v2-37 missed far-side contacts at the net (round 5):** 17 of 32 judged unexplained crossings (audit `m3_round5_wip`,
  X401–X416 + the round-4b keys still open); 2 more are contacts typed floor (X412, X414).
- **F-v2-38 QC fixture gap, closed 2026-11-19, corrected 2026-11-20:** 9 promo overlays were missing (one made a false bounce);
  added from a 1-frame-per-3-s scan that ended ~2 s early: 8 overlay ends corrected and Daytona 187.5–195.5 added at a 1-fps
  rescan (the builder found it, and Orlando's 186–194 → 197.5). Probe numbers barely move (crossings .910 → .909).
- **F-v2-41 dead time at a rally's edges (rounds 7–8 → round 9 A, then M4 AC-4.5):** dev 38 → 19 → 22 of 68; `pub_score`
  0.90 → 0.56 → 0.05 per point; still 12 of QC's 17 false events (rally's last 5, inside 5).
- **F-v2-46 whole points lost (round 8 → round 9 A):** with no pickup, 39 of 51 lost true events of the audits sit in points
  where a setup was found but no rally opened (`runs/m3r8/lostwhy_final.txt`); retention .912 → .830.
- **F-v2-49 rally-edge transitions sized for the old emissions (round 10 → M4 round 1 A: fit recorded, not used → round 2 A):** 13 of 20 newly lost hits lie
  outside a decoded rally with a confident candidate (E3, J7O26, E20).
- **F-v2-48 the decoder drops offered candidates (round 9 → round 10, partly; rest F-v2-49):** 25 of 29 lost audit hits have a paddle candidate within
  3 frames (17 outside a rally, 8 inside); hand-tuned emission costs at their budget caps.
- **F-v2-47 no candidate for the contact (round 8 → round 9 B, partly; rest → AC-4.6 if short):** 12 of Daytona's 16 window misses; 3 more are a bounce and
  a hit 2–5 frames apart given as one floor candidate.
- **F-v2-42 paddle contact typed bounce / floor typed hit (round 7 B → open):** B ships the paddle → bounce path; H636, H680,
  G501, G534 still wrong (pose does not show them); fresh floor-typed hits J7O03, J7O19, J7D03, J7D42.
- **F-v2-43 hitter (round 7 → round 8 B):** serve returns typed to the receiver's partner in front of him (J7O40; the builder's
  OR035 = J7O48), partner (J7O06), across the net (J7O14, J7D48).
- **F-v2-44 per-camera depth scale on Daytona (round 7 C):** bounce-anchored λ .76–.86 on D05–D12 — calibration (focal / k1)
  suspected; checked at M5 with a net-tape reprojection probe.
- **F-v2-45 confidence no longer ranks hits on Orlando (round 7):** tertiles 6/10 · 8/10 · 7/10 (round 6: 2/9 · 4/7 · 6/7).
- **F-v2-39 ball at rest or rolling makes events (round 6 B → still open, round 7 A):** G538 (hit on a still ball), G539 (bounce on a still ball), G527.
- **F-v2-40 hitter on Orlando (round 6 C, labels):** fresh sample 5/7 decidable right (G505 same side, G508 across the net);
  dev audits 77/78. Measured on the owner's labels.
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
### M5 round 3 (builder, 2026-11-27) — A `eb379b9`, B `56d9cae`; evidence [`M5_ROUND3_EVIDENCE.md`](M5_ROUND3_EVIDENCE.md)
M5 round 2's log and questions 47–50: [`archive/CURRENT_m5_round2_2026-11-26.md`](archive/CURRENT_m5_round2_2026-11-26.md).
- **A, AC-4.7** (each change on the 8 simulator scenes and LOCO on D-PUB):
  - (a) parity reads every team: injected flagged 1/4 → 4/4, false alarms 1/12 → 2/12;
  - (b) an inferred point needs a formation (either team, Question 54): simulator inferred 7 → 1 (6 false removed,
    the true one kept); Orlando 344.83 (F-v2-62) and 849.32 removed (dead time on the frames); Daytona's real 865.00 kept;
  - (d) the next floor point, as written: one simulator end; F-v2-63's nine have no floor candidate (Question 52);
  - (c) serve-fault constant fitted 1.16 / 0.50 / 0.77: pairs 2 of 10 faults, breaks Daytona (one per point .879 →
    .848, winner 21 → 19/41); recorded, not used (Question 51; A's commit body says "1 of the 9").
- **At M5's close:** AC-4.1, AC-5.1 (32/32), AC-5.2, AC-5.3 PASS; AC-4.7 FAIL (to the owner, root causes traced);
  AC-4.4 .512 carried; AC-4.5 / 4.6 events unchanged, QC's sample decides.
- AC-4.7 still short: winner 39 of 42 paired, two-bounce 16/18, finals 1/3, parity false 2/12; kitchen 9/9. Every miss
  traced: serve faults (F-v2-60), out balls the picture does not show landing, the candidate layer, unseen serves, two
  identity swaps (owner's report).
- **B:** F-v2-64 fixed; Answer 50's readings; b1 landings from bounces; b2 `typed_2d`; QC's fixtures 32/32.
  - b2 with the fits withheld: macro .874 / .850 / .811 (≥ .75). Normal typing .912 → .940 (23 of 25 new types right);
    fitted shots change through the speed-up rule (1 simulator, 4 D-PUB): "unchanged" not met literally (Question 53).
  - D-PUB: serve landings 1 / 5 / 0 → 47/54, 31/32, 10/16; typed shots after the return .09 / .11 / .07 → .34 / .31 /
    .26 (target .50: not reached).
- **Final runs** (`pba reanalyze` at `56d9cae`, LOCO, idle): hits and bounces identical to round 2's on all three clips,
  players byte-identical; rallies 60 / 52 / 35; Daytona `pub_score` .878 / .879 / .05 PASS, winner 21/41; dev 173/216,
  22/81, 13/52; stage O / D / W 140.1 / 145.7 / 81.1 s. No sample: nothing moved.
- Tests: unit 562; acceptance 287 passed, 5 failed (AC-4.7's four and `test_ac_4_2_rally_count_exact`, which round 2
  passed through a false inferred point: a guard, Question 55), 39 skipped. Budgets OK.
- Diff reviews: A twice, B once; findings fixed or in Questions 51–54.

## Questions - owner/QC
1. Owner decisions D16–D19 stand.
2. ~~Owner labels 30 rallies per clip~~ — cancelled 2026-11-19 (D20). The owner's only task: once per milestone, re-judge 20 of
   QC's verdicts with `pba label --mode verify` (~10 min) when QC sends the sample.
3. ~~D20 learned classifier~~ — decided under D21 (c): allowed, trained only on the decoder's confident events of the other clip.
4. QC's own work: fresh audit + crossings strobes at every verdict; roster and ball labels for `pirates-women`; identity labels.
5. ~~Bounce F1 gate~~ — answered 2026-11-19: `end_change_match` ≥ 0.89 until round 6 A; then 0.90.
6. ~~Out-of-frame hitters~~ — answered: option (a), in `pub_crossings.py` (≥ half the frames without a players row); M4 infers
   those shots (`inferred`). Hits for unseen players are not emitted in M3.
7. ~~Box-size lift~~ — answered: kept (no false hit of QC's fresh sample is a lift); re-measured on the labels.
8–13. Answered 2026-11-19 in ACCEPTANCE M3 › "Answers (Questions 8–13)": pose ≤ 2 × clip; frame set accepted; dead time emits
   nothing (QC_PROTOCOL 3b amended); fitted speed positive-only until a depth-free liveness replaces it; retention pooled; no
   server-side column.
14–18. Answered 2026-11-20 in ACCEPTANCE M3 › "Answers (Questions 14–18)": both gates stay (decide per point, not per contact);
   players' motion prices going on past a contact, never the contact; bounce precision stays 0.90 (its misses are dead time);
   depth stays evidence, Daytona's scale checked at M5 (F-v2-44); the floor-height vote stays out, AC-3.1 stays 0.89.
19–25. Answered 2026-11-21 in ACCEPTANCE M3 › "Answers (Questions 19–25)": a rally may start without a found serve once per
   setup group; E11 false; women's factor not tuned; constants as is, documented; 2-D hitter for serve and return (roles in
   M4); the end is free when the players relax; round 9 = A then B, M3's last round (DECISIONS D22).
26–32. Answered 2026-11-21 in ACCEPTANCE M3 › "Answers (Questions 26–32)": AC-3.1b → AC-4.6, simulator corpus from
   other streams allowed; favour retention; transitions + prior fitted by ML, LOCO, inside the model; caps as is + record
   feature config; corpus conflicts settled (48504 unclear, 10241 dead, item-id keys, four in-play); sampling from M4.
33–36. Answered 2026-11-23 in ACCEPTANCE M4 › "Answers (Questions 33–36)": (b) the simulator as a second domain, one model
   at inference, round 10's constants until every guard holds; corrected-label heads stay, AC-4.6 floor re-based once to .894 / .761;
   the score may infer a point from the serve sequence only, positions only flag parity; overlay states added, kitchen from ankles,
   women is rally scoring to 21; drills exemption approved for `rally.points` only.
37–40. Answered 2026-11-24 in ACCEPTANCE M4 › "Answers (Questions 37–40)": (b) positions may name the server where his serve
   was not decoded (`server_from_position`), never a point; (a) ankles seen at least once, `nvz_seen_frac` recorded; (a) the ball's
   end stands; (b) A stands — QC's difference audit clears Orlando, Daytona's +3 dead bounces are F-v2-56.
41–42. Answered 2026-11-25 in ACCEPTANCE M4 › "Answers (Questions 41–42)": shot types join the ball + event group, cap 1,750,
   reuse of `reconstruct`'s fits allowed (M5 round 1 A0); keep Answer 37's literal formation rule.
43–46. Answered 2026-11-26 in ACCEPTANCE M5 › "Answers (Questions 43–46)": (c) a split-guard only if every D-PUB guard holds;
   (b) the ball-flight start, bounded and flagged; (c) identity frozen, the outcome reads `identity_doubt`; your KPI readings are SPEC
   v2.13 §7, the MVP splits join round 2 on QC's new fixtures.
47–50. Answered 2026-11-26 in ACCEPTANCE M5 › "Answers (Questions 47–50)": (b) drop the parity clause; (b) one fitted serve-fault
   constant under guards; (a) keep the flight start; the readings of SPEC v2.14 §7.
51. **(c) Answer 48: the fitted serve-fault constant breaks Daytona's guards. It is recorded, not used. What next?**
    - Fitted alone by ML (miss, start, end at round 10's values; priors 0; LOCO): 1.159 / 0.498 / 0.771, against round
      10's 2.944.
    - In use, on the simulator it pairs two of the ten one-shot serve faults (201 4.73, nvz_faults_pose 130.50). The
      other eight have candidates at P(play) ~.56, which bring ~0.5 in log-odds, below even 0.77.
    - In use on Daytona: one rally per point .879 → .848 and winner per point 21 → 19 / 41. Contacts inside a point open
      one-shot rallies (547.1–565.7, 858.1–869.7). Rallies 62 / 52 / 35 → 63 / 57 / 43; finals Daytona 6–8 → 8–10,
      women 20–11 → 6–7.
    - Shipped: the fourth constant and its fit. The models keep the start cost in use, so decoding is round 2's;
      `--transitions round10_serve_fault` reproduces the variant.
    - (a) Leave it: the serve faults stay unpaired, root cause the scorer's P(play) for them (F-v2-60), to the owner.
      (b) Ship it with a guard against a one-shot rally inside a live point (a new rule). (c) Another direction.
52. **(d): the brief's floor point exists for none of F-v2-63's nine. Allow other evidence?**
    - Shipped as written: a decoded bounce, else a floor candidate that is the first candidate within
      `rally.lost_ball_s`. A far-half point read in after a near-side hit is left out, since a ball at the net shows
      there too.
    - It changes one simulator end and no D-PUB rally.
    - Why the nine have no floor point:
      - drives behind the near baseline leave the picture at their bounce (no velocity change after it, so no floor
        candidate);
      - lobs leave the picture in flight;
      - two are decoded with their last hits missed.
    - Measured, not shipped:
      - (i) the ball's ray bound. The ball lies between the camera and its ray's floor point, so a far player's ball seen
        wholly beyond the camera-side baseline is out. On the simulator it gives 10 out ends, all ten true (winner 39 →
        40 of 42; 202's final 9–0 → 10–0). On D-PUB it changes two Orlando ends (39.71 → net, 890.52 → out; winners
        unchanged; not checked on the frames). It projects airborne detections through the floor plane, as an upper
        bound, and AGENTS.md forbids that outright.
      - (ii) the last shot's physics fit carried to the floor (allowed). It would also reach the lobs, but its depth on
        D-PUB is unverified (F-v2-36). Not measured.
    - (a) Leave it. (b) Allow (i) as an exception to the rule. (c) Allow (ii).
53. **b2's "normal typing unchanged": the simulator's macro rises. Is that your reading?**
    - With `typed_2d` the macro is .940 / .975 / .970 (was .912 / .939 / .962). Shots without a fit now get types: 25
      changes on the 8 scenes, 23 of them the truth.
    - Fitted shots change through the rules that read the shots before them: on the simulator one (full_game_203
      4932, `unknown` → `speedup`, the truth); on D-PUB four (Orlando 17086, 18537; Daytona 3508, 8146: `unknown` →
      `drive`). Read literally, "unchanged" is not met.
    - With the fits withheld (the ship bar): .874 / .850 / .811.
    - (a) Accept: no fitted shot's own evidence is read differently. (b) Require fitted shots to read only fitted types
      before them (a code change; the ball + event group is at its cap, 1,750 / 1,750).
54. **(b): an inferred point needs a formation of either team, not only the server's. Keep that?**
    - As written ("a setup of the team that would have served it"), Daytona's real missed point 858.1–869.7 goes:
      - the engine's server number had drifted and names B, while the formation in the gap is A's (863.5–869.75);
      - one rally per point then falls .879 → .848, a guard.
    - Shipped: any formation after the rally's end and before the next serve's own (a team's setups less than
      `rally.min_dead_s` apart are one).
      - Removed: Orlando 344.83 (F-v2-62) and 849.32, both dead time on the frames, and all six false simulator points.
      - Kept: the true simulator point (nvz_faults_pose 212.53) and Daytona 865.00.
    - Its risk: a receiving team standing deep and still before the next serve's formation counts as a formation, so a
      dead-time inference can pass where receivers wait at the baseline.
    - (a) Keep either team. (b) The server's team only, with Daytona's guard read without that point.
55. **A guard breach: `test_ac_4_2_rally_count_exact` passed in round 2 and fails now (42 vs 43). Accept it?**
    - In round 2 it passed only through two errors that cancel: end_change_match's 42 decoded rallies plus one false
      inferred point (426.12: no true rally in its gap) made 43, while the true serve fault 250.50 stayed unpaired.
    - A removes the false point. Its "formation" (B, 423.5–424.75) is a piece of the formation B served 419.83 from,
      1 s apart. Merging such pieces (as `point.groups` does) was the diff review's finding.
    - The count is now 42: the decoded rallies, short by 250.50, the same unpaired serve fault the winner gate fails on
      (F-v2-60).
    - Passing it again would mean keeping a point the frames of the simulator do not have.
    - (a) Accept: the gate fails for its true cause. (b) Do not merge formation pieces: 426.12 comes back and the count
      reads 43 again.

## QC log / backlog
2026-11-26 (2): M5 round 2 verdict — A, B accepted; audit `m5_round2_events_audit`; SPEC v2.14 (§7 readings, landing from bounce, flight
start); `test_metrics.py` 5 new fixtures (K7, K9 / K13, K14, K21, K24) plus K16 / K17 locked; `keys.py` outcome 520 / `rules:` 5;
DECISIONS D27 (round 3 last; K22 / K23 → M6); ACCEPTANCE verdict, answers 47–50, round 3; BUILD_BRIEF.
2026-11-26: M5 round 1 verdict — A0, A, B accepted; audit `m5_round1_events_audit` (two-stage re-judge, 49 items); SPEC v2.13 (§3 KPI
zones, §4.2 shot columns, unseen-serve start, §7 readings); `test_metrics.py` 8 new fixtures (K2, serve in-rate, server back at the
return, K6, K8 by height, K10 converted, K11 by zone / shot type, K12, K5 by receivers at line); QC_PROTOCOL 3d two-stage re-judge;
DECISIONS D26 (M5 rounds 2–3, then close); ACCEPTANCE verdict, answers 43–46, round 2; BUILD_BRIEF. Owner's calibration check still open.
2026-11-25: M4 round 3 verdict and **M4 CLOSED** (D24, D25: five D-SYN shortfalls carried as AC-4.7 to M5 round 1 by the owner's
direction); audit `m4_round3_events_audit`; `keys.py` decoder 560, ball + event + shot types 1,750; ACCEPTANCE M4 close, AC-4.7, M5
round 1; `qc/CURRENT_MILESTONE` = 5; BUILD_BRIEF. QC to write fixtures for the rest of the MVP eight before M5 round 2. Owner's
10-minute calibration check still open.
2026-11-24: M4 round 2 verdict — A, B accepted; audit `m4_round2_events_audit` (27 builder items blind, 45-bounce difference audit);
`qc/sim/scenarios.py` `nvz_faults_pose` + `test_m4.py::test_nvz_faults_called_with_pose` (control: the scene's feet); QC_PROTOCOL 3d
difference audit; ACCEPTANCE verdict, answers 37–40, round 3; BUILD_BRIEF. Owner's 10-minute calibration check still open.
2026-11-23: M4 round 1 verdict — A, B accepted as steps, gates fail; audit `m4_round1_events_audit` (24 builder items blind, 23/23);
overlay states in `pirates-{daytona,women}_score.json`, `pub_score.py` winner + server per point (control 41/41, flipped 0/41);
`keys.py` outcome ≤ 450 lines, `rules:` ≤ 4; `test_m3.py` / `test_m4.py` AC-4.6 floor .89 / .76 (Answer 34); DECISIONS D24 (M4 round
budget: rounds 2–3, then M4 closes); ACCEPTANCE verdict, answers 33–36, round 2; QC_PROTOCOL 3d (paired never-worse, winner
referee); BUILD_BRIEF. Owner's 10-minute calibration check (M3) still open, at his convenience.
2026-11-21: M3 round 10 verdict — accepted, **M3 closed (D23)**; audit `m3_round10_events_audit` (24/24 blind); corpus fixes
(Question 30) in rounds 4b/5/7/8 audits; AC-3.1b recall floors at round 10, gate → `test_m4.py::test_ac_4_6_sim_hit_recall`;
`qc/CURRENT_MILESTONE` = 4; ACCEPTANCE verdict r10, answers 26–32, M4 round 1; QC_PROTOCOL sampling + "never worse";
BUILD_BRIEF. Demo (video + page) built from L's LOCO runs; nothing of it committed (public footage).
2026-11-21: M3 round 9 verdict — A, B accepted, D22 gates fail; audit `m3_round9_events_audit` (24 builder items blind,
19/20); DECISIONS D23 (round 10 = learned scorer, LOCO, then M3 closes; builder's sample = measurement while agreement ≥ 85 %);
ACCEPTANCE round-9 verdict, round 10, AC-4.6; QC_PROTOCOL 3d; `keys.py` scorer budget; BUILD_BRIEF.
2026-11-21: M3 round 8 verdict — A, B accepted as steps, gates fail; audit `m3_round8_events_audit` (80 events + 20 blind);
E11 re-judged false (dead time); DECISIONS D22 (M3 closes on the contact layer, the rally's edges move to M4 AC-4.5);
ACCEPTANCE round-8 verdict, answers 19–25, round 9, AC-4.5; QC_PROTOCOL 3d (15-frame exclusion, context strips, in-play
precision); BUILD_BRIEF.
2026-11-20: M3 round 7 verdict — A, B accepted as steps, gates fail; audit `m3_round7_events_audit` (80 events + 20 blind
re-judged builder verdicts); new referee `qc/probes/m3/pub_score.py` + `qc/tools/score_changes.py` + `<clip>_score.json`
(Daytona, women); timelines: 8 overlay ends corrected, Daytona 187.5–195.5 added; `keys.py` round 8 (520 lines with
`events/point*.py`, `rally:` ≤ 8); ACCEPTANCE round-7 verdict, answers 14–18, round 8; SPEC v2.12; QC_PROTOCOL 3d.
2026-11-19 (d): M3 round 6 verdict — A, D accepted; B gates fail (dead time); audit `m3_round6_events_audit`; probe
`pub_rallies.py`; QC_PROTOCOL 3b (dead-time events false), 3d (half sample to confirm a FAIL; rallies by probe + owner video);
audits flag `dead_time`; ACCEPTANCE round-6 answers + round 7; SPEC v2.11.
2026-11-19 (c): DECISIONS D20 (verify, don't annotate) and D21 (pose + rally decoder + self-training); SPEC §5.6 v2.10, §5.8;
QC_PROTOCOL §3d (verification sampling); ACCEPTANCE round 6 rewritten; keys.py cap 1,500 + decoder 450 / rally 6 / pose 6.
2026-11-19 (b): M3 round 5 verdict — C accepted, A+B accepted as the candidate layer; audit `m3_round5_events_audit` (58 events);
`pub_crossings.py` leaves out unseen-hitter crossings (Q6); AC-3.1 bounce F1 `end_change_match` 0.89 (Q5); ACCEPTANCE round 6.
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
