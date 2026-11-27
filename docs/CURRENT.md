# CURRENT — project state

Updated: 2026-11-27 (QC: **M5 round 3 accepted; M5 CLOSED (D28) — AC-5.1 (K1–K21, K24), 5.2, 5.3 PASS; AC-4.7 FAIL, traced, to the owner and carried; QC's close sample claims AC-4.6 precision and hitter; M6 round 1 current**)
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
| M5 round 3 (D27, last): AC-4.7 (A), KPIs on real footage and the last KPIs (B) | **A, B ACCEPTED · M5 CLOSED (QC 2026-11-27, D28)** | fixtures 32/32, schema valid; AC-4.7 FAIL (winner 39 of 42 paired, two-bounce 16/18, finals 1/3, parity 4/4 · 2/12, rally count 42/43) → owner, carried; QC close sample: in-play hits .98 / .98, bounces 1.00 / 1.00, hitter 1.00 / .94 PASS; serve landings 47/54, 31/32 |
| **M6 round 1 (D28): technique on D-SYN + K22 / K23 (A), out ends from the ray bound (B)** | **current** | ACCEPTANCE M6 round 1; `test_m6.py` baseline 17 passed, 15 skipped |
| M6 rounds 2–3 → M6 closes → M7 | not started | — |

`qc/CURRENT_MILESTONE` = 6. Earlier state/logs: [`archive/`](archive/) (`CURRENT_m5_round3_2026-11-27.md` = the builder's M5 round-3 log and questions 51–55, verbatim; `CURRENT_m5_round2_2026-11-26.md` = the builder's M5 round-2 log and questions 47–50, verbatim; `CURRENT_m5_round1_2026-11-26.md` = the builder's M5 round-1 log and questions 43–46, verbatim; `CURRENT_m4_round3_2026-11-25.md` = the builder's M4 round-3 log and questions 41–42, verbatim; `CURRENT_m4_round2_2026-11-24.md` = the builder's M4 round-2 log and questions 37–40, verbatim; `CURRENT_m4_round1_2026-11-23.md` = the builder's M4 round-1 log and questions 33–36, verbatim; `CURRENT_m3_round10_2026-11-21.md` = the builder's round-10 log and questions 26–32, verbatim; evidence `M3_ROUND10_EVIDENCE.md`, sample `M3_ROUND10_AUDIT.jsonl`).

## QC verdict — M5 round 3 (`eb379b9` A, `56d9cae` B): A, B ACCEPTED → M5 CLOSED (D28) → M6 round 1
L reproduces the hand-back exactly (hits and bounces = round 2 on all clips; players byte-identical; rallies 60 / 52 / 35; Orlando's inferred
344.83 and 849.32 gone); acceptance subset 126 passed, 5 failed — exactly the hand-back's five; unit 562 passed on pandas 3.0.5; QC's own full
sample at the close (`qc/audits/m5_close_events_audit.json`, 200 events + 40 windows). Answers 51–55 in ACCEPTANCE M5.

| M5 at its close | Value | Gate | Reading |
|---|---|---|---|
| AC-5.1 K1–K21, K24 · AC-5.2 schema, num / den, rally ids · AC-5.3 | 32/32 · valid on 3 clips · pass | all | **PASS** |
| AC-4.7: winner · two-bounce · finals · parity injected · false · rally count | 39 of 42 paired · 16/18 · 1/3 · 4/4 · 2/12 · 42/43 | 43 paired ≥ .95 · .90 · .90 · all · ≤ .10 · exact | **FAIL → owner, carried to M6's close** |
| In-play hits · bounces · hitter (AC-4.6), QC sample | .981 / .981 · 1.000 / 1.000 · 1.000 / .939 | .85 · .90 · .90 | **PASS, claimed** |
| Hits / bounces with dead time false (AC-4.5) | .864 / .898 · .842 / .895 | .85 · .90 | hits PASS; bounces carried |
| Recall (half sample) · retention · dev dead · Daytona overlay winner | .861 / .872 (not claimed) · 173/216 · 22/81 · 21/41 | .85 · .95 · ≤ 5 · .85 | carried |
| D-PUB coverage: serve landings · typed after the return | 47/54, 31/32, 10/16 · .34 / .31 / .26 | targets 50 % | landings met; typing F-v2-58 |

## Open QC findings
- **F-v2-62 (closed in M5 round 3: an inferred point needs a formation of either team; Orlando 344.83 and 849.32 gone) an inferred point in dead time (M5 round 2 A → round 3 A):** Orlando 344.83 s (rally 61, `inferred`, `score_mismatch`)
  between 341.66 and 349.23 with one formation only; the scoreboard holds. Round 3: an inferred point needs its own formation.
- **F-v2-64 (closed in M5 round 3: unit 562 passed on pandas 3.0.5) `popup_converted` differs by pandas version (M5 round 2 B → round 3, builder):** on L (pandas 3.0.5, allowed by
  `pandas>=2.0`) `test_shot_columns.py::test_shots_outside_a_rally_or_without_a_team_get_null_columns` fails: an answer with no team
  (NaN, not None) counts as the opponent's, so a pop-up reads converted. Fix with `pd.isna`, as F-v2-54.
- **F-v2-63 out / net ends decoded `unknown` (M5 round 2 → round 3 A → M6 round 1 B):** 9 wrong simulator winners where the next serve decides; the
  floor point exists for none (the ball leaves the picture as it lands or in flight); the ray bound (Answer 52, SPEC v2.15) gets 10/10 on the simulator.
- **F-v2-60 one-shot serve faults the scorer rates out of play (M5 round 1 → round 3 A: a fitted cost pairs 2 of 10 and breaks Daytona; owner's report; M6 round 2 may use the server's pose):** 10 of the 16 unpaired true simulator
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
### M6 round 1 (builder) — handed back 2026-11-27: A `1f87426`, B `a167536`; evidence [`M6_ROUND1_EVIDENCE.md`](M6_ROUND1_EVIDENCE.md)
M5 round 3's log and questions 51–55: [`archive/CURRENT_m5_round3_2026-11-27.md`](archive/CURRENT_m5_round3_2026-11-27.md).
- **A, technique on D-SYN.** The eight checks (serve_legality one of them) from one camera: knee angles from heights at the player's
  depth (2-D angles cannot tell 155° from 178° from behind), foot speed from the measured foot and ankles, the wrist at the
  ball's height; camera-honest far side; `pba pose --technique` poses only what is missing (rows never read by events);
  `pba keyframes`; K22 / K23.
  - AC-6.2 on QC's scene: ready .966, set .950, early_prep .952, contact_in_front .972, knee_vs_waist .964, stationary
    .960, backpedal .961, serve 9/10 = .900 (the tenth serve is never found upstream). `test_m6.py` 31 passed + AC-6.3
    [OWN]; `test_metrics.py` 34/34.
  - D-PUB: events, contacts, players byte-identical to round 3; technique rows 1,940 / 2,225 / 689; keyframes 150 / 156
    (QC's 10 per clip in the evidence). Real-footage knees are not trustworthy yet (low cameras: the near ready flags'
    medians read 117° / 102°); near serves are uncertain (no fitted height, no paddle box at the wrist). AC-6.4 W:
    technique 1.0 s in the stage; its pose 496 s; all pose 24 % of the processing total.
- **B, out ends from the ray bound.** A far-side hitter's ball last seen bounded on the near half, wholly outside the lines,
  with no candidate in between: `out`. Simulator: 10 ends change, all right; F-v2-63's wrong winners 9 → 6; winner 39 → 40
  of 42 paired; 202's final 9–0 → 10–0 (finals still 1/3); every other `test_m4` number equal. D-PUB: Orlando 890.52
  unknown → out (winner A as before); 39.71 unchanged (a near-side last hit).
- **Guards:** AC-4.7 never worse; Daytona `pub_score` .878 / .879, 21/41; dev 173/216, 22/81, 13/52; women 79.7 s; budgets
  technique 604 / 700, 8 / 8 keys, outcome 559 / 560, pose keys 6. Tests: unit 591; acceptance 320 passed, 5 failed (the carry), 8 skipped.
- Reviews: A three times, B twice; findings fixed or in Questions 56–58 (the 7.C.2 paddle rule from behind, constants
  beyond the cap and the knee band, K20 vs the set check).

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
51–55. Answered 2026-11-27 in ACCEPTANCE M5 › "Answers (Questions 51–55)": (a) the serve-fault fit stays recorded, F-v2-60 to the
   owner and M6; (b) the ray bound for out ends, as a bound (SPEC v2.15, M6 round 1 B); (a) `typed_2d` accepted (context rules read
   earlier types); (a) a formation of either team; (a) the rally count fails for its true cause (QC verified on L), carried.
56. **serve_legality's paddle criterion (7.C.2) from a camera behind and above the server: keep the image rule?**
    - From behind and above, a paddle reaching forward rises in the image just as one pointing up does. At the
      simulator's 47° depression, QC's paddle-up case and a level paddle pointing at the net both rise about 0.32 m above
      the wrist (in heights at the server's depth).
    - The diff review probed a legal serve with "clearly" = `technique.serve_clear_m` 0.25 m:
      - unit-test camera: a paddle level, 5° or 10° below level is FAULT; 15° and steeper is OK;
      - QC's fixture camera: level or 5° below is FAULT; 10° and steeper is OK.
    - On D-PUB no serve is called FAULT on the paddle: the near server's paddle is hidden in front of him.
    - (a) Keep the image rule (QC's fixtures; AC-6.2 serve 9/10).
    - (b) A paddle above the wrist counts only beyond what a level paddle can show: the simulator's four paddle-up
      FAULTs turn uncertain, and AC-6.2's serve check reads 5/10.
    - (c) 7.C.2 only from a side camera: always uncertain from behind.
57. **The technique's constants beyond the 8-key cap: raise the cap, or keep them in code?**
    - `technique:` holds 8 of 8 keys; the unused `head_still_window_ms` made room for `serve_clear_m`.
    - Module constants in `technique/checks.py` still decide verdicts:
      - in seconds: WINDOW_S 0.14, KNEE_S 0.25, PREP_S 1.5, SWING_S (0.4, 0.06), RECOVERY_S 0.8, PADDLE_S 0.07,
        DROP_S 0.8;
      - ratios: HOLD 0.15 and GRIP 0.3 trunk lengths, SEEN 0.7, TURN 0.75;
      - the knee band's 1.0° + 2.0 × the median spread;
      - the shot direction's 0.5 m minimum;
      - HYPER_DEG 190°.
    - In `technique/body.py`: SHOULDER_Z_M 1.4 m, and SHOULDER_HALF_M 0.2 m. The latter equals the simulator's body; on
      real players it needs a per-player value (round 2).
    - The fixture path's CLEARLY: 0.25 trunk lengths.
    - AGENTS.md: "every threshold in config; to add a key, delete one".
      - (a) Raise the cap to 15 and move the seven in seconds.
      - (b) Keep them in code, like `detect/pose.py`'s MATCH_IOU.
    - The knee band (SPEC 5.8 "reported with a ± band") decides `uncertain` but has no column; the technique schema is
      API_CONTRACT's. Add a `band` column, or report the band in the keyframe caption only?
58. **K20 and set_at_opponent_contact differ by definition: align them?**
    - K20 (SPEC §7) counts the tracker's speed below `metrics.set_max_speed_mps`.
    - The check (SPEC 5.8) is "speed + paddle up", read from the measured foot point and ankles. QC's simulator truth is
      speed only, and all its cases have the wrist up.
    - On the women's trial, K20 against the check's ok: A1 13 / 39 against 9 / 39; A2 21 / 40 against 20 / 40; B1
      36 / 56 against 32 / 56; B2 25 / 54 against 15 / 54. A coach sees two "set" numbers that can disagree.
    - (a) Keep both and name the difference in the report.
    - (b) K20 reads the check's foot speed.
    - (c) The check drops the paddle.

## QC log / backlog
2026-11-27: M5 round 3 verdict and **M5 CLOSED** (D28); QC's own full close sample `m5_close_events_audit` (200 events, 40 windows);
Answers 51–55 (Q55 verified on L); SPEC v2.15 (ray bound, context rules over `typed_2d`, either team's formation); `test_metrics.py` K22 / K23
fixtures; `keys.py` technique 700 / 8, outcome 560; `qc/CURRENT_MILESTONE` = 6; ACCEPTANCE M5 close, AC-6.5, M6 carry and round 1;
BUILD_BRIEF. Owner's 10-minute calibration check still open (optional).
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
