# CURRENT — project state

Updated: 2026-12-03 (QC: **after-M7 round 4 accepted — release 1.1.0, the report on the owner's design; PR #2 merged by QC (D40); Answers 94–96 → after-M7 round 5 current: the print as the prototype (F-v2-76), no token in addresses, release 1.1.1; then the product waits for the club's footage**)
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
| M6 round 1 (D28): technique on D-SYN + K22 / K23 (A), out ends from the ray bound (B) | **A, B ACCEPTED (QC 2026-11-27, D29)** | AC-6.2 all eight ≥ .90 (serve 9/10), AC-6.5 34/34, AC-6.4 24 / 37 / 22 %; winner 40 of 42 paired; D-PUB keyframes 20/20 on the hitter but every knee shown implausible |
| M6 round 2 (D29): technique on real footage (A) | **ACCEPTED (QC 2026-11-27, D30)** | high ≥ .90, low ≥ .85 (early_prep 9/10, knee .889), confident wrong .016; D-PUB QC keyframes 1/34, 0/32 implausible; no serve FAULT; knee verdicts 2/9 wrong, bands too narrow |
| M6 round 3 (D30, last): honest technique (A), the carry (B) | **A ACCEPTED, B traced · M6 CLOSED (QC 2026-11-28, D31)** | D-PUB knee verdicts 0 wrong, 1 of 3 covered → SPEC v2.18; QC scenes as round 2; carry unchanged |
| M7 round 1 (D31): SPEC v2.18 depth bound (A0), clips + overlay + index (A) | **A0, A ACCEPTED (QC 2026-11-28, D32)** | AC-6.2 both scenes PASS; D-PUB knees 0 wrong, 1/1 covered; 147 clips, index L = W, overlays frame-exact, eye review 10/10; plain clips up to 6.5 s early; score vs broadcast 7/10 disagree |
| M7 round 2 (D32): exact H.264 clips, score label, Answers 66 / 68 (A0); the report AC-7.1 (A) | **A0 ACCEPTED; A contract ACCEPTED, 2 D-PUB gates FAIL (QC 2026-11-28, D33)** | `test_m7` 8 / 8 on L; clips 147 H.264, sampled first frames 15 / 15 = the cut; cards hide values (F-v2-71); fixes link rallies not faults (F-v2-70) |
| M7 round 3 (D33): evidence, line margins, K20, cut band, layout (A0); trends (A) | **A0, A ACCEPTED (QC 2026-11-29, D34)** | `test_m7` 17 / 17 on L; L = W; fixes by eye: Daytona 3 / 3, women 2 / 3, Orlando 1 / 3 (K6 without a margin, QC's gap) |
| M7 round 4 (D34): K3 / K6 rules (A0); the coach's page v1 (A) | **A0, A ACCEPTED; M7 CLOSED (QC 2026-11-29, D35)** | `test_m7` 26 / 26 on L; first screen, AA contrast, A4; fixes by eye: Daytona 3 / 3, Orlando 1 / 3, women 1 / 3 → K20 out of the default targets, K12 out of the strengths |
| QC's customer run (D36): `pirates-daytona` from the raw file | **done 2026-11-29** | 3 h 24 min, 7 commands + manual calibration; fixes A1 / B1 pop-ups, B2 kitchen arrival; film 7:40 (`runs/stage`, private) |
| After M7, round 1 (D36): D35 config, trust line (A0); `pba run`, the film, overlay fixes (A) | **A0, A ACCEPTED (QC 2026-11-30, D37)** | `test_m7` 31 / 31 on L; film 52 chapters, 10 by eye: "Pha N" only, no trail across a gap; page links 52 / 52; one command 12,236 s, re-run 2.2 s; winners 25 / 41: 7 of 16 misses `last_flight` |
| After M7, round 2 (D37): Answers 80–83 (A0); "Xem lỗi" (A); vertical clips `pba share` (B); winners on frames (measure) | **A0 + A, B ACCEPTED (QC 2026-11-30, D38)** | `test_m7` 39 / 39 on L; the player on the real page in Chromium (5 moments, each window twice, keys, 0.5×, 390 px); 5 vertical clips by eye; F-v2-74 (plain clips, no name); winners on frames: 7 of 16 a missed contact / dead-ball touch |
| After M7, round 3 (D38): version 1.0.0 — Answers 84–85 + F-v2-74 (A0); `pba app`, `pba doctor`, progress (A); installer, README, CI (B); PR `v2` → `main` (C) | **ACCEPTED (QC 2026-12-01, D39); PR #1 merged (`0eb7ca8`)** | QC tests 48 / 48 on L; CI green (735 unit + 48); the shortcut cold start and the app in Chrome on the real desktop; F-v2-75 (the court step's controls) |
| After M7, round 4 (D39): the report on the owner's design; Answers 87–93; the app's court step | **ACCEPTED (QC 2026-12-03, D40); PR #2 merged (`09d29aa`)** | QC tests 53 / 53 on L; CI green (744 unit + 53); the print beside the prototype page by page: the design right, F-v2-76 (type 15 % small, split pages, continued pages untitled) |
| **After M7, round 5 (D40): the print as the prototype (F-v2-76); no token in addresses (Answer 96); release 1.1.1** | **current** | ACCEPTANCE "After M7, round 5"; `test_m7.py` 42 passed, 1 failed; `test_app.py` 10 passed, 2 failed (baseline) |

`qc/CURRENT_MILESTONE` = 7. Earlier state/logs: [`archive/`](archive/) (`CURRENT_after_m7_round4_2026-12-03.md` = the builder's after-M7 round-4 log and questions 94–96, verbatim; `CURRENT_after_m7_round3_2026-12-01.md` = the builder's after-M7 round-3 log and questions 87–93, verbatim; `CURRENT_after_m7_round2_2026-11-30.md` = the builder's after-M7 round-2 log and questions 84–86, verbatim; `CURRENT_after_m7_round1_2026-11-30.md` = the builder's after-M7 round-1 log and questions 80–83, verbatim; `CURRENT_m7_round4_2026-11-29.md` = the builder's M7 round-4 log and questions 78–79, verbatim; `CURRENT_m7_round3_2026-11-29.md` = the builder's M7 round-3 log and questions 76–77, verbatim; `CURRENT_m7_round2_2026-11-28.md` = the builder's M7 round-2 log and questions 70–75, verbatim; `CURRENT_m7_round1_2026-11-28.md` = the builder's M7 round-1 log and questions 65–69, verbatim; `CURRENT_m6_round3_2026-11-28.md` = the builder's M6 round-3 log and questions 62–64, verbatim; `CURRENT_m6_round2_2026-11-27.md` = the builder's M6 round-2 log and questions 59–61, verbatim; `CURRENT_m6_round1_2026-11-27.md` = the builder's M6 round-1 log and questions 56–58, verbatim; `CURRENT_m5_round3_2026-11-27.md` = the builder's M5 round-3 log and questions 51–55, verbatim; `CURRENT_m5_round2_2026-11-26.md` = the builder's M5 round-2 log and questions 47–50, verbatim; `CURRENT_m5_round1_2026-11-26.md` = the builder's M5 round-1 log and questions 43–46, verbatim; `CURRENT_m4_round3_2026-11-25.md` = the builder's M4 round-3 log and questions 41–42, verbatim; `CURRENT_m4_round2_2026-11-24.md` = the builder's M4 round-2 log and questions 37–40, verbatim; `CURRENT_m4_round1_2026-11-23.md` = the builder's M4 round-1 log and questions 33–36, verbatim; `CURRENT_m3_round10_2026-11-21.md` = the builder's round-10 log and questions 26–32, verbatim; evidence `M3_ROUND10_EVIDENCE.md`, sample `M3_ROUND10_AUDIT.jsonl`).

## QC verdict — after M7, round 4 (`1ab7631`, `3831757`, `ff766f9`, `c96ab03`, `b7bd296`, `32efa9e`): ACCEPTED — 1.1.0, PR #2 merged (D40)
Review `qc/audits/after_m7_round4_review.json`; the verdict and Answers 94–96 in ACCEPTANCE M7 › "After M7, round 4".

| After M7, round 4 | Value | Gate | Reading |
|---|---|---|---|
| QC's `test_m7` + `test_app` on L · CI on the PR | 53 / 53 · ruff, 744 unit, 53 acceptance, none skipped | all | **PASS** |
| The print beside the prototype (21 / 19 pages), the screen at 1440 / 390 | the design is the prototype's; type ~15 % small, strengths and player cards on extra pages, continued pages untitled | SPEC v2.25 | **PASS**; F-v2-76 → round 5 |
| Answer 91 (builder) | torch 2.6.0 vs 2.14.1 on Daytona's 180 s: boxes within 0.01 px, 135 / 135 events identical | measure | torch 2.6.0 + cu124 stays |
| Engine; D-PUB guards (builder) | untouched since `b8f52b1`; 21 / 21 byte-identical; `pub_score` .878 / .879 | guards | **PASS** |

## Open QC findings
- **F-v2-76 the print is smaller and longer than the prototype (after M7 round 4, QC; round 5):** every type ~15 % small (cover 54 / 66 pt,
  titles 22 / 24, tables 8 / 9.4, header 7.5 / 8.2); "Điều đang làm tốt" and the player cards on extra pages; continued pages without the
  section title; "Cách đo" without its green bar.
- **F-v2-75 the court step of "Trận mới" is the review page's tool (after M7 round 3, QC; round 4):** three frame pickers (slider,
  list, frame number), a "Mở video gốc" file box and review wording ("Camera được giải khi chạy lại bằng points.json"); the library row
  names its clips "Clip chia sẻ, Clip 2 … Clip 5".
- **F-v2-74 the guided review shows unmarked players (after M7 round 2, QC; round 3 A0):** "Xem lỗi" plays the plain clips, so the
  coach cannot tell which of four players is the fix's; the dialog never names the fix. Round 3: the overlay clip and a title.
- **F-v2-73 (re-aimed after the frames, round 2):** of the 16 wrong Daytona winners a missed contact or a dead-ball touch decides 7, an
  unjudged last flight 3 (QC's table-only reading said 7). Engine work later, the rally's end first (Answer 86, D38). Was:
  **the last flight is never judged (after M7 round 1, QC's decomposition):** on Daytona
  `r1run` 7 of the 16 wrong winners are rallies whose `t_end` is the last contact (`end_gap` 0, `end_reason` unknown) while the detector
  still sees the ball 18–68 times in the next 2.5 s; and 3 of 4 double-bounce calls credit the wrong team. `qc/probes/m3/pub_winner_causes.py`.
- **F-v2-72 K20 reads a still ready stance as "not set" (M7 rounds 3–4; out of the default targets, D35; D-OWN decides):** also Orlando B2 (fixed camera, far) and women A2 (near) in round 4; women B2 standing still at the kitchen line
  at 8.1 and 9.5 s read 1.11 and 0.83 m/s by the pose; the women's camera pans. K20 passes on Orlando (5 / 5) and women A1 (4 / 5). Checked
  on D-OWN's fixed camera with the coach (AC-7.5).
- **F-v2-70 (closed in M7 round 3: evidence moments, margins; K6's margin in round 4) "3 điều cần sửa" shows rallies, not faults, and reads two lines inside their error (M7 round 2 → round 3 A0; QC's own rule,
  SPEC v2.19):** items link the KPI's denominator rallies (K6 always rallies 1–5; K10 3 of 12 links show a pop-up); Orlando's top item
  (B2 server back at the return .50) counts 4 serves where he stands on the baseline, read 0.00–0.15 m inside; half the pop-ups sit
  within 0.2 m of the 1.1 m line. SPEC v2.20: `evidence` moments, links at the moment, line margins.
- **F-v2-71 (closed in M7 round 3: no value hidden at 390 / 1440 on L) the player cards hide their values (M7 round 2 → round 3 A0):** each card's table (~600 px) scrolls inside a ~337 px card, at
  1440 and at 390 px, so a coach sees KPI names only; four more sections hide columns at 1440 px.
- **F-v2-68 (labelled in M7 round 2: "ước tính" on the overlay and the report; the score itself stays AC-4.4) the decoded score shown as fact (M7 round 1 → round 2 A0):** the overlay's panel shows the table's score, which disagrees with the
  broadcast scoreboard on 7 of 10 QC-sampled rallies; `score_mismatch` flags most rallies, so it cannot mark the trusted ones. Label it an
  estimate wherever shown (SPEC v2.19); the score itself is the carried AC-4.4.
- **F-v2-69 (closed in M7 round 2: H.264, first / last frames = the cut on L) plain clips start early and are AV1 (M7 round 1 → round 2 A0):** stream copy from AV1 sources with sparse keyframes, trimmed by an edit
  list ffmpeg 6.1 does not apply: 4–388 frames before the cut (up to 6.5 s); AV1 does not play on many iPads. Frame-exact H.264 (SPEC v2.19).
- **F-v2-67 (closed in M6 round 3 / SPEC v2.18: 0 wrong; the coverage cause is geometric — depth from height unseen below tan θ 0.4 — M7 round 1 A0) the knee's band understates its error (M6 round 2 → round 3 A):** on D-PUB the three knee flags on straight legs are right; of six `ok`,
  two are straight legs read ~130° (Orlando 151, Daytona 266) and four read 25–40° deeper than the frame with bands of ± 5–16°. Captions print
  out-of-range values beside `chưa rõ`. contact_in_front `ok` values of 1.30 m and 1.35 m on balls ~0.5 m ahead (Answer 60).
- **F-v2-65 (mostly closed in M6 round 2: per-player build, physical range; QC keyframes 1/34, 0/32 implausible; the knees go on as F-v2-67) the technique on real footage (M6 round 1 → round 2):** QC's review of the builder's 20 D-PUB keyframes: the skeleton is on the
  hitter 20/20, but every knee shown reads far deeper than the frames (Daytona 32°, 35°, 67°, 77°; 87° borderline) and two contact_in_front values
  lie beyond reach (Orlando #15 −2.66 m, Daytona #276 2.89 m). Low cameras, non-anatomical keypoints and the simulator's shoulder width
  (SHOULDER_HALF_M) — round 2: per-player body, the physical range (SPEC v2.16).
- **F-v2-66 (closed in M6 round 2: a FAULT needs the paddle seen at the contact; no FAULT left on D-PUB) a serve FAULT on a non-serve (M6 round 1 → round 2):** women's shot 103 (869.37 s) is called FAULT; the frames show no service swing (a
  ball tossed between points, the carried retention issue). Round 2: every D-PUB FAULT confirmed by QC on the frames.
- **F-v2-62 (closed in M5 round 3: an inferred point needs a formation of either team; Orlando 344.83 and 849.32 gone) an inferred point in dead time (M5 round 2 A → round 3 A):** Orlando 344.83 s (rally 61, `inferred`, `score_mismatch`)
  between 341.66 and 349.23 with one formation only; the scoreboard holds. Round 3: an inferred point needs its own formation.
- **F-v2-64 (closed in M5 round 3: unit 562 passed on pandas 3.0.5) `popup_converted` differs by pandas version (M5 round 2 B → round 3, builder):** on L (pandas 3.0.5, allowed by
  `pandas>=2.0`) `test_shot_columns.py::test_shots_outside_a_rally_or_without_a_team_get_null_columns` fails: an answer with no team
  (NaN, not None) counts as the opponent's, so a pop-up reads converted. Fix with `pd.isna`, as F-v2-54.
- **F-v2-63 out / net ends decoded `unknown` (M5 round 2 → round 3 A → M6 round 1 B: 3 of 9 fixed by the ray bound; the net end and two far lobs → M6 round 3):** 9 wrong simulator winners where the next serve decides; the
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
_(after M7, round 5 — builder writes here; after-M7 round 4's log and questions 94–96: [`archive/CURRENT_after_m7_round4_2026-12-03.md`](archive/CURRENT_after_m7_round4_2026-12-03.md))_

**2026-12-22 — the owner's ask: a research upgrade. Contacts as the breaks between flights.** Hypothesis: contacts lost
to a pixel of ball noise come from testing one candidate time at a time (`hits.turns`); weighing every segmentation of
the track at once fixes that upstream, where `r2-wp1-wip` said it must be fixed. `events/flight_breaks.py` (exact Bayesian
change points, flight prior from the clip's own camera and drag, floor or paddle by the likelihood of the two
velocities), config `flights:`, default on; `flights.breaks: local` = 1.1.1 byte for byte. Unused simulated scenes, whole
pipeline: bounces F1 .932 → .956, hits .964 → .969, at +1 px .922 → .955 and .955 → .961, rallies changed by the noise 17 / 118
→ 12 / 116; winner 55 → 54 of 60. Real hand-checked ball centres (Daytona, Orlando) at +2 px and 10 % gaps: 35.9 % → 8.2 % of
the breaks change. Acceptance M3–M5: 5 carried failures → 4 (parity passes; two-bounce 16 → 15 of 18). Not measured: the
D-PUB clips end to end (their detections are not in the repo). Method, papers, limits: `docs/FLIGHT_BREAKS.md`.

**2026-12-18 — the owner's ask, round 2: a real metric depth model.** MoGe-2 ViT-S (Microsoft, MIT, official ONNX)
in `metric3d/depth.py` (onnxruntime, numpy post-processing, no torch) and `calib/depth_check.py`: court lines as MAGE
rulers fix the depth model's scale, then the reconstructed court plane gives camera height, pitch and focal to compare
with the calibration → `metrics.json › calibration › depth_check`, config `depth_check` (off by default), extra
`[depth]`. Diagnostic only. Synthetic numbers in `docs/METRIC3D.md` §5; real weights not run here (Hugging Face blocked
in this session).

**2026-12-18 — the owner's ask: MAGE + WildTrack3D (arXiv:2612.17342, 2612.12963) written from the papers.**
`pickleball_analysis/metric3d/` (MAGE log-scale posterior, RANSAC, grid + golden MAP; WildTrack3D depth anchor, robust
RTS smoother, jitter and Eq. 6 metrics) and `calib/scale_check.py`: the players' standing heights as rulers of the
calibration's metric scale, written to `metrics.json › calibration › scale_check` with config `scale_check`. Diagnostic
only, no table or KPI changes. Spec, paper equations, own choices and synthetic numbers: `docs/METRIC3D.md`. Not
measured on D-PUB (no footage in this session).

**2026-12-03 — after M7, round 5 handed back: the print as the prototype, no token in the browser's address; 1.1.1.**
Evidence: [`AFTER_M7_ROUND5_EVIDENCE.md`](AFTER_M7_ROUND5_EVIDENCE.md). Commits A `c764e7e`, B `1a1acc2`, release
`286f57d`, docs (this). PR [#3](https://github.com/vansyson1308/pickleball-analysis/pull/3) v2 → main "Pickleball
Analysis 1.1.1", not merged; CI on `286f57d` green (ruff, unit 746, QC 55, none skipped); this push runs it again.
- **A:** the prototype's type in print (cover 66 / 18.8 pt, titles 24, header 8.2, long tables 9.4, card rows 8.6
  regular; 18 of 19 pages exactly its sizes, page 4 adds 6.9 for "chưa kiểm chứng"); page 3 the fixes, strengths, method; the four cards on
  one page; "Cách đo" titled; a continued section titled again (a `<thead>` frame: Chromium repeats no CSS header
  group). runs/r1run at `286f57d`: **19 pages**, `check_print_like_prototype` **0 findings** (1.1.0: 21 / 50),
  **report.html 463,595 bytes**; screens at 1440 / 390 px 0 differing pixels against 1.1.0's code.
- **Page 3's reading order:** both titles painted first so QC's v2.25 print test still passes; Question 97.
- **B:** `?t=` on a page or file → 303 without it + the cookie; a wrong `t` 403; no `t` in links or script; the API
  by its header only. The console still prints the start address with its token: Question 98.
- **Gates at `286f57d`:** QC test_m7 43 + test_app 12 = **55 / 55**, none skipped (baseline 42 + 10); unit 746;
  acceptance (.venv) 372 / 5 carried (unchanged) / 20 skipped (12 Playwright, run above); ruff clean; keys OK
  (report 978 / 1,000, report.css 317 / 600, app 799 / 800); engine and QC paths untouched. D-PUB guard (reanalyze +
  keyframes, the same package code): **21 / 21 tables byte-identical**; pub_score Daytona **.878 / .879, 21 / 41**
  (PASS). Install updated to 1.1.1 (doctor "sẵn sàng").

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
56–58. Answered 2026-11-27 in ACCEPTANCE M6 › "Answers (Questions 56–58)": (b) a paddle fault only beyond what a legal paddle can show
   (L · tan θ; QC's serve truth made camera-aware); split — five verdict thresholds to config (cap 13) and a `band` column, estimation
   internals stay named constants; (b) K20 reads the set check's foot speed (SPEC v2.16).
59–61. Answered 2026-11-27 in ACCEPTANCE M6 › "Answers (Questions 59–61)": (a) camera-honest "mostly uncertain" accepted, but a knee
   verdict that remains must be right with an honest band, else `uncertain` (round 3); (b) stances between points allowed under AC-6.4;
   (c) no; contact_in_front's band (b), round 3; both readings confirmed (SPEC v2.17).
62–64. Answered 2026-11-28 in ACCEPTANCE M6 › "Answers (Questions 62–64)": one rule for all three — depth read from height is decided only
   where tan θ ≥ 0.4 at the point (SPEC v2.18; QC's scene truth follows it); a straight leg's flag stands at any θ.
65–69. Answered 2026-11-28 in ACCEPTANCE M7 › "Answers (Questions 65–69)": clips ≤ 500 lines, report ≤ 700 / 3 keys; (a) edge-cut feet not
   measured (round 2 A0); (a) the wrist's ray, as built; (b) a too-deep ready knee unseen below the bound; (a) `clip_path` null, the index links.
70–75. Answered 2026-11-28 in ACCEPTANCE M7 › "Answers (Questions 70–75)": (b) popup margin 0.2 m and a server-back margin 0.5 m;
   (c) + (a) `technique.edge_cut_frac`, sides not cut, knee window / build as built; SPEC v2.20 records the re-encode; (b) K20's
   tracker only without a set row; (b) evidence moments; (a) QC runs Playwright on L.
76–77. Answered 2026-11-29 in ACCEPTANCE M7 › "Answers (Questions 76–77)": (b) K3's evidence and rally_ids are its arrivals, the
   never-arrived their own list; (b) K6 margin 0.5 m on both edges (SPEC v2.21).
78–79. Answered 2026-11-29 in ACCEPTANCE M7 › "Answers (Questions 78–79)": (a) QC updated `test_K6_transition`; (c) the trust line shows
   events read clearly and identity sure as two numbers.
80–83. Answered 2026-11-30 in ACCEPTANCE M7 › "Answers (Questions 80–83)": (b) K20 back in the cards with `verified: false`, "chưa kiểm
   chứng", never a fix or strength; (b) identity-sure needs no `inferred`; (a) the film's audio re-encode approved; (b) the trail's limits
   to config, counted in processed frames (SPEC v2.23).
84–86. Answered 2026-11-30 in ACCEPTANCE M7 › "Answers (Questions 84–86)": (b) a fix without evidence links its rallies at their start;
   (b) share clips from the plain clip, the overlay's marks inside the window, no minimap; (b) later — engine work waits for D-OWN and
   starts with the rally's end (D38).
87–93. Answered 2026-12-01 in ACCEPTANCE M7 › "Answers (Questions 87–93)": names in `names.json`; the court limit 6 px; `pid` kept;
   orchestration out of the digest (next round); torch 2.6.0 + cu124 kept, checked on Daytona; `app.log` and a console that stays;
   the cookie accepted.
94–96. Answered 2026-12-03 in ACCEPTANCE M7 › "Answers (Questions 94–96)": the test's UTF-8 fixed by QC; the docs name no version; no
   token in any visible address (round 5).
97. (QC) Two of your print rules disagree on page 3. `test_v2_25_print_pages` wants every section's title among the first
   lines of some printed page; v2.26 prints "Điều đang làm tốt" under the fixes. With the PDF's text in the order the
   page shows (fixes, then the strengths' title), that test fails on "Điều đang làm tốt" (measured while building:
   54 / 55, not saved), and CI runs it. I kept CI green: the page looks as v2.26 says, but its grid paints both titles
   first (`report.css`, the `.p3` rules: `order` 1 and 2 for the two titles), so copy, search or an untagged screen
   reader meet "Điều đang làm tốt" before the fix cards, and that test reads it as starting a page (v2.26's own check
   passes either way). Choose: (a) update `test_v2_25_print_pages` for v2.26 and I set `order` equal to the grid rows
   (fixes 2, hint 3, strengths' title 4; one unit test changes with it); (b) keep this order.
98. (QC / owner) The browser's address no longer holds the token, but the console window does: it prints the start
   address with its token ("Pickleball Analysis: …" and, on a second start, "Ứng dụng đang chạy: …",
   `app/__init__.py`), which is how one opens the app when no browser started; the instance file keeps it too (your
   test reads it). Also, by SameSite=Strict, the page after the 303 opens only if the browser sends the cookie: not when
   the start address is clicked on another web site, nor when cookies are blocked for 127.0.0.1 (both were 200 before);
   the cookie lasts the browser's session, so a tab reopened after the browser restarts gets 403 while the app still
   runs (its address no longer carries `?t=`); and Chrome's history may keep the pre-303 address with `?t=`
   (unverified). Keep the console line, or print the address without its token (then a browser the app did not open
   cannot get in)?
99. (2026-12-22) `keys.py` caps the ball and event code at 1,750 lines, already full. `events/hits.py` stays inside it; the
   new `events/flight_breaks.py` (about 350 code lines) and the six `flights:` keys are not counted by the probe. Do you
   want a cap of their own, as for the scorer and the decoder? If segmented passes on D-PUB, `turns`, `classify` and
   `contact_turns.local_breaks` can go, about 200 lines.
100. (2026-12-22) To decide on the owner's PC: `pba reanalyze` the D-PUB clips with `flights.breaks: segmented` and `local`,
   score the events, then refit `scorer_model.json` on the new candidates (`tools/train_contact_scorer.py`).

## QC log / backlog
2026-12-03: after-M7 round 4 verdict — accepted, release 1.1.0; PR #2 merged at `66fb770` (merge commit `09d29aa`, D40); review `after_m7_round4_review` (QC tests on L, the CI
log, the builder's Daytona print beside the prototype page by page with the type sizes read from both PDFs, the screen at 1440 / 390);
Answers 94 and 95 done by QC; F-v2-76. SPEC v2.26; `check_print_like_prototype` (passes on the prototype's PDF, 50 findings on 1.1.0's);
`test_app.py` follows the 303 as a browser does; round 5 is the last on public footage (D40).
2026-12-01: after-M7 round 3 verdict — accepted, version 1.0.0; PR #1 merged at its green head `a00d14a` (merge commit `0eb7ca8`, D39); review
`after_m7_round3_review` (QC tests on L, CI log, the app in Chrome on the real desktop, the shortcut's cold start); Answers 87–93; the
owner's design `qc/design/report_v2_prototype.pdf` (WeasyPrint, 960 × 540 pt, Open Sans) for round 4; SPEC v2.25 (the design's tokens
read from the PDF's own fills); `test_m7.py` 42 and `test_app.py` 11 (the new tests checked against a QC prototype of the design first).
2026-11-30: after-M7 round 2 verdict — accepted; review `after_m7_round2_review` (the player driven in Chromium on the real page, the five
vertical clips by eye, F-v2-74); Answers 84–86; SPEC v2.24 (version 1.0.0: the app, doctor, progress, installer, CI, pull request);
API_CONTRACT `make_app`; `test_app.py` (8 tests, the app checked against a QC prototype first); `test_m7.py` 40 tests; DECISIONS D38.
2026-11-30: after-M7 round 1 verdict — accepted; review `after_m7_round1_review` (test_m7 31 / 31 on L, the film by eye at 10 chapters,
the page's links and trust line); winners decomposed (`pub_winner_causes.py`, F-v2-73); SPEC v2.23; API_CONTRACT `write_share`, `follow_x`,
`trail_joins`; `test_m7.py` +8 tests (unverified row, trust with inferred, trail config and stride, moments, guided review, follow_x, share
clips); `keys.py` player / share / overlay budgets; DECISIONS D37; ACCEPTANCE "After M7, round 2".
2026-11-29 (3): QC's customer run — `pirates-daytona` from the raw file on the owner's PC (`runs/stage`, audit `stage_run_daytona`):
timings, calibration stop, score probe vs the frozen run, the page's fixes by eye, a chip click in Chromium, the 52 overlay clips joined
into a 7:40 film; SPEC v2.22; API_CONTRACT `write_reel`; `test_m7.py` +5 tests (D35 config, strength flag, trust two numbers, reel x2);
DECISIONS D36; ACCEPTANCE "The customer run" and "After M7, round 1".
2026-11-29 (2): M7 round 4 verdict — accepted, M7 closed; review `m7_round4_review` (Playwright on W's reports on L: first screen,
contrast, PDF; QC frames at the new K20 items' moments); `test_metrics.py::test_K6_transition` → v2.21; DECISIONS D35; ACCEPTANCE
verdict, answers 78–79, the close; BUILD_BRIEF. The customer run (one D-PUB video from the raw file) runs on the owner's PC.
2026-11-29: M7 round 3 verdict — A0, A accepted; review `m7_round3_review` (L re-run with W's pose, evidence / links L = W, Playwright on
the three reports, QC's frames at every linked moment of the nine fixes); research for the coach's page (Goudsmit 2022, Few, bullet graph
spec, Callinan 2023, video-feedback studies) → SPEC v2.21 and `qc/design/report_v1_reference.html`; `test_m7.py` +9 tests; `keys.py`
report 900 lines; DECISIONS D34; ACCEPTANCE verdict, answers 76–77, round 4; BUILD_BRIEF.
2026-11-28 (3): M7 round 2 verdict — A0 accepted, A's contract accepted, screenshots and the fixes' eye check fail; review `m7_round2_review`
(L re-run with W's pose, `pba clips` on L with a frame-number check against the source's own timestamps, Playwright screenshots and a
hidden-column count, frames of Orlando B2 at the returns and women A1 at opponent contacts); `test_m7.py` +9 tests (evidence, layout,
popup margin, trends, rolling mean); SPEC v2.20; API_CONTRACT; `keys.py` technique 15 keys, trends 300 lines; DECISIONS D33;
ACCEPTANCE verdict, answers 70–75, round 3; BUILD_BRIEF.
2026-11-28 (2): M7 round 1 verdict — accepted; review `m7_round1_review` (L reproduction and `pba clips` on L, 10 overlays by eye, plain-clip
pre-roll measured); `tests/acceptance/test_m7.py` (AC-7.1, validated 8/8 on a compliant mock) and conftest gating; SPEC v2.19; API_CONTRACT
`write_report`; `keys.py` clips / report caps; DECISIONS D32; ACCEPTANCE verdict, answers 65–69, round 2; BUILD_BRIEF.
2026-11-28: M6 round 3 verdict and **M6 CLOSED** (D31); review `m6_close_review` (L = W technique, recall misses re-judged 31, the depression
measured on D-PUB and both scenes); `qc/sim/technique_gt.DEPTH_TAN_MIN`; SPEC v2.18; API_CONTRACT clips; `keys.py` technique 800 / 14;
`qc/CURRENT_MILESTONE` = 7; ACCEPTANCE verdict, AC-6.2 amended, answers 62–64, M6 close, M7 round 1; BUILD_BRIEF.
2026-11-27 (3): M6 round 2 verdict — accepted; review `m6_round2_review` (L reproduction = W, QC's 30 keyframes, all 9 knee verdicts); SPEC v2.17;
DECISIONS D30; ACCEPTANCE verdict, answers 59–61, round 3 (M6's last); BUILD_BRIEF.
2026-11-27 (2): M6 round 1 verdict — A, B accepted; review `m6_round1_review` (L reproduction, technique tables = W, 20 keyframes, Orlando 890.52,
two serves); `qc/sim` `technique_cases_low` (D-PUB-like camera), camera-aware serve truth and a legal level-paddle case; `test_m6.py` (serve on found
serves, low-camera gates); SPEC v2.16; `keys.py` technique 760 / 13; DECISIONS D29; ACCEPTANCE verdict, AC-6.2 amended, answers 56–58, round 2;
BUILD_BRIEF.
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
