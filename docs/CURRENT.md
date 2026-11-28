# CURRENT — project state

Updated: 2026-11-28 (QC: **M7 round 1 accepted — depth bound closes AC-6.2, clips + overlays pass; plain clips start early (AV1) and the shown score disagrees with the broadcast (F-v2-68, 69) → M7 round 2 current: the report (QC's test_m7.py)**)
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
| **M7 round 2 (D32): clips / score label / Answers 66, 68 (A0), the report AC-7.1 (A)** | **current** | ACCEPTANCE M7 round 2; `test_m7.py` 8 errors (baseline) |
| M7 round 3 (trends AC-7.3) → M7 closes | not started | — |

`qc/CURRENT_MILESTONE` = 7. Earlier state/logs: [`archive/`](archive/) (`CURRENT_m7_round1_2026-11-28.md` = the builder's M7 round-1 log and questions 65–69, verbatim; `CURRENT_m6_round3_2026-11-28.md` = the builder's M6 round-3 log and questions 62–64, verbatim; `CURRENT_m6_round2_2026-11-27.md` = the builder's M6 round-2 log and questions 59–61, verbatim; `CURRENT_m6_round1_2026-11-27.md` = the builder's M6 round-1 log and questions 56–58, verbatim; `CURRENT_m5_round3_2026-11-27.md` = the builder's M5 round-3 log and questions 51–55, verbatim; `CURRENT_m5_round2_2026-11-26.md` = the builder's M5 round-2 log and questions 47–50, verbatim; `CURRENT_m5_round1_2026-11-26.md` = the builder's M5 round-1 log and questions 43–46, verbatim; `CURRENT_m4_round3_2026-11-25.md` = the builder's M4 round-3 log and questions 41–42, verbatim; `CURRENT_m4_round2_2026-11-24.md` = the builder's M4 round-2 log and questions 37–40, verbatim; `CURRENT_m4_round1_2026-11-23.md` = the builder's M4 round-1 log and questions 33–36, verbatim; `CURRENT_m3_round10_2026-11-21.md` = the builder's round-10 log and questions 26–32, verbatim; evidence `M3_ROUND10_EVIDENCE.md`, sample `M3_ROUND10_AUDIT.jsonl`).

## QC verdict — M7 round 1 (`a8a3946`, `4e6e918`): ACCEPTED → M7 round 2 (D32)
L reproduces the hand-back (events, players, rallies = M6 round 3; `pba clips` on L: index = W on all three clips, overlays frame-exact); review
`qc/audits/m7_round1_review.json`; answers 65–69 and round 2 in ACCEPTANCE M7.

| M7 round 1 | Value | Gate | Reading |
|---|---|---|---|
| AC-6.2 low scene (A0) · D-PUB knee verdicts | ready .983, contact .909, knee .889 · 0 wrong, 1/1 covered | .85 · ≤ 1 wrong, ≥ 80 % | **PASS** (M6 carry closed) |
| AC-7.0 clips: one plain + one overlay per rally · index · overlay frames | 60 / 52 / 35 · L = W · exact | all | **PASS** |
| QC's eye review of 10 overlays | trail, ids, landing, panel = table: 10/10 | all | **PASS** |
| Plain clips start at the cut | 4–388 frames early (up to 6.5 s), AV1 | exact, playable | round 2 A0 (F-v2-69) |
| Shown score vs the broadcast scoreboard | disagrees 7 of 10 | labelled estimate | round 2 A0 (F-v2-68) |

## Open QC findings
- **F-v2-68 the decoded score shown as fact (M7 round 1 → round 2 A0):** the overlay's panel shows the table's score, which disagrees with the
  broadcast scoreboard on 7 of 10 QC-sampled rallies; `score_mismatch` flags most rallies, so it cannot mark the trusted ones. Label it an
  estimate wherever shown (SPEC v2.19); the score itself is the carried AC-4.4.
- **F-v2-69 plain clips start early and are AV1 (M7 round 1 → round 2 A0):** stream copy from AV1 sources with sparse keyframes, trimmed by an edit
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
### M7 round 2 (builder) — A0 `11b3587`, A `9615f3c`, docstrings `67046fc`; [`M7_ROUND2_EVIDENCE.md`](M7_ROUND2_EVIDENCE.md)
- **A0 (a) clips:** re-encoded H.264 yuv420p +faststart, never copied; round((t_start − 1)·fps) and the
  round((t_end − t_start + 2)·fps) frames from it. D-PUB 147 / 147 h264 / yuv420p / faststart; decoded − (t_end − t_start
  + 2)·fps = +0.12 / +0.12 / +0.06; first / last frame = source k0 / k1 on 30 / 30 sampled. AC-7.4, seconds per clip
  (Orlando / Daytona / women): plain cut .09 → 2.42 / 2.94 / 1.55; stage 6.63 / 8.48 / 3.25 → 9.81 / 12.05 / 4.90.
- **A0 (b):** the overlay reads "Tỉ số (ước tính)", "(đã sửa)" at the end of a rally the owner corrected.
- **A0 (c):** Answer 66 as a bottom band, `BOTTOM_CUT` 0.013 of the height, a constant for QC to rule on (Question 71);
  Answer 68 as answered. Technique rows changed 93 / 70 / 9 (66: 78 / 39 / 8; 68: 15 / 31 / 1); ready flags 65 → 44,
  59 → 26, 12 → 11; Orlando #187 flag → uncertain. K20 Orlando A1 .500 → .508, Daytona A2 .434 → .421, B2 .500 → .494,
  the rest unchanged (its tracker fallback reads 27 cut feet back, Question 73); K23 unchanged. Simulator high and low:
  every score identical to round 1.
- **A (AC-7.1):** `write_report`, used by `pba report` and `pba clips`; twelve sections in order, `lang="vi"`, offline;
  one `<tr data-rally-id>` per rally in both lists (60 / 52 / 35). Fixes by SPEC v2.19 (QC's `expected_fixes` picks the
  same): Orlando B2 K1 .50, B1 K10 .47, A2 K6 2.48 s; Daytona A1 K10 .70, B2 K10 .58, B2 K6 2.76 s; women A1 K20 .26,
  B2 K20 .35, A2 K6 2.00 s. No horizontal scroll at 390 / 1440 px (`layout.log`). Reports only in `runs/m7r2/final/`.
- **Guards:** events, contacts, players, rallies, shots, ball byte-identical; probe logs identical; `pub_score` Daytona
  .878 / .879, 21 of 41; AC-4.1 passes; `test_m4.py`'s five carried failures with round 1's values; women ball stage
  79.5 s; technique 786 / 800, 14 / 14; clips 420 / 500; report 602 / 700, 3 / 3.
- **Tests (on `67046fc`):** ruff clean; unit 646 passed; acceptance 335 passed, 5 carried, 10 skipped (2,246 s);
  **test_m7 6 passed, 2 skipped: Playwright is not installed, so 8 / 8 is not met here** (Question 75; the layout
  measure passes by hand). Mutants: A0 13 / 14 (the survivor a test gap), A 15 / 15. diff-reviewer: A0 1, A 3, docs 1.
- **Questions 70–75** below: K10's line; the band, a constant, and the side edges; SPEC wording; K20's fallback; the
  fixes' clips; Playwright.
M7 round 1's log and questions 65–69: [`archive/CURRENT_m7_round1_2026-11-28.md`](archive/CURRENT_m7_round1_2026-11-28.md).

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
70. **K10's pop-up line sits inside the fit's height error, and K10 is an item of "3 điều cần sửa" (M7 round 2 A).** `popup` is a soft
    shot whose fitted flight stands ≥ `shots.popup_height_m` (1.1 m) over the opponent's side (SPEC v2.13–2.14). On D-PUB
    (`runs/m7r2/popup_heights.py`) the pop-ups' highest point there has a median of 1.28 / 1.29 / 1.53 m; 8 of 16, 19 of 38
    and 1 of 7 lie within 0.2 m of the line, about the fit's height error on D-PUB (F-v2-36), and most are of unknown type;
    the shots below the line have a median of 0.88 / 0.93 / 0.57 m. Under the default targets (K10 ≤ 0.15, one step 0.10)
    K10 is one of Orlando's three items (B1 .47 of 17) and two of Daytona's (A1 .70 of 20, B2 .58 of 19), none of the
    women's: a coach watching those clips may see ordinary dinks. Options: (a) keep as is (the SPEC's line; the
    clips are the denominator's rallies, SPEC v2.13); (b) `popup` null (unseen) within the fit's height error of the line,
    so K10 counts only clear pop-ups; (c) K10 out of `report.targets` until D-OWN measures it. I built (a).
71. **Answer 66's bottom edge is a band, and `BOTTOM_CUT` is a threshold in code (A0).** The detector ends the box of a
    body cut by the bottom edge short of it: D-PUB's person boxes pile up in the last 15 of 1080 rows (box bottoms
    ≥ 1066: 11,904 / 8,565 / 4,043 on Orlando / Daytona / women, ~790 / 570 / 270 per row, against 66.5 / 89.2 / 27.3
    per row at 1000–1059), and the tracker's own cut (within `players.meas_sigma_px` = 4 px of the last row) takes only
    .43 / .58 / .68 of them (`runs/m7r2/edge_rows.py` → `edge_rows.log`). On the tracked rows with pose whose foot is in
    the band both ankles are seen on .54 / .88 / .37 (.99 / .98 / .97 below 1060). Orlando #187 (round 1's last
    contact_in_front `flag`, A2's feet below the frame) was missed by the 4 px rule and is caught by the band.
    **Built, for QC to rule on:** `technique.checks.BOTTOM_CUT` = 0.013 of the frame height. It is a threshold, so the
    hard rule wants it in config, and the technique keys are at 14 / 14: a named constant is an exception only QC can
    grant (option c). Its cost is the band's rows whose feet do show (Daytona's .88), read `uncertain`.
    **The side edges are not built:** I built them from the players' detection boxes (`detect.pose.player_boxes`;
    D-PUB's side-cut boxes end within 2 px of the edge) and QC's low technique scene failed (gate .85): stationary
    .824, backpedal .829, knee .833, serve .800 in my run of that build, whose log I did not keep. What is saved
    (`runs/m7r2/sim_cut_diag.py` → `sim_cut_diag.log`): that scene's camera stands beside the court, and 1,048 rows of
    its near players (A1 507, A2 541) have a box clipped at a side; 306 of them are posed, with both ankles seen on
    all 306 and the foot at v ≈ 831 (mid-frame). The bottom band alone touches 6 rows of the scene and none of its
    scores. A side cut is not harmless either (the diff-reviewer's point): contact_in_front projects the foot on the
    shot's direction, which has a sideways part, and a body leaving the frame sideways shrinks its box and fakes a foot
    speed. Two more places still read a cut frame: the tracker's foot points in the band stand in `players.x / y` and
    in what reads them (K20's fallback, Question 73); and the knee's window and the player's build read a cut frame's
    ankles (only the foot point and the foot speed drop them).
    Options: (a) as built (bottom band, a constant; sides, knee window and build read); (b) sides too, with the scene's
    truth following Answer 66 there; (c) the band as a 15th `technique:` key; (d) the knee's window and the build drop
    cut frames too (not measured).
72. **SPEC wording after A0 (QC's paths).** SPEC §5.10's first bullet still reads "`clips/<rally_id>.mp4` (ffmpeg stream copy,
    ±1 s padding)": the plain clip is now re-encoded to H.264 everywhere (ACCEPTANCE's A0 (a)
    allows a copy only for an H.264 source cut on a keyframe; I never copy: a phone's keyframe falls on a cut about once a GOP, and a copy keeps the source's pixel format).
    The span is round((t_start − 1) · fps) and the round((t_end − t_start + 2) · fps) frames from it (round 1: to
    round((t_end + 1) · fps), one frame more, 1.12 frames over QC's count at 59.94 fps). §5.10's v2.19 technique bullet ("a
    person box cut by the frame's edge") is built for the bottom edge, as a band (Question 71).
73. **K20's tracker fallback reads the cut feet A0 drops (Answer 66, SPEC v2.16).** K20 reads the set check's foot speed,
    "else the tracker (a run without pose)"; the code falls back whenever the set check has no value, so a contact whose
    foot A0 left unmeasured goes back into K20 with the tracker's speed, read from the pseudo foot point of the same cut box
    (`track/candidates.py` `cut_box_point`). `n_track` after A0 (round 1): Orlando A1 13 (0), A2 6 (1); Daytona A1 4 (3),
    A2 6 (1), B1 2 (1), B2 5 (3); women A2 2 (0); 27 of these 38 contacts have the tracker's box in the band (round 1: 0;
    `runs/m7r2/k20_fallback.py`). Options: (a) as built (K20 Orlando A1 .508, A2 .400; Daytona A2 .421, B2 .494);
    (b) the fallback only for a contact with no set row (SPEC v2.16's words): K20 Orlando A1 .478 (55/115), A2 .387
    (46/119), B1 .493, B2 .455; Daytona A1 .429, A2 .410, B1 .477, B2 .497; women A1 .263, A2 .500 (19/38), B2 .333
    (moves round 1's few fallbacks too); (c) no fallback for a contact whose tracker box is in the band. A metrics change,
    outside A0's "technique only"; I built (a).
74. **"3 điều cần sửa" links the KPI's first rallies, which need not show the fault (SPEC v2.19, AC-7.1's eye check).**
    An item links the first `report.max_clips` of the KPI's `rally_ids` (SPEC v2.19), and those are the denominator's
    rallies (SPEC v2.13): K6's are every rally the player played, so each K6 item (one on every D-PUB clip) links
    rallies 1–5; K10's are the rallies with a soft shot of his, so 3 of the 12 K10 tiles show a pop-up of that player
    (`runs/m7r2/fixcheck.py`, the contact sheets in `runs/m7r2/final/`); K20's and K1's land on the moment more often
    (their rallies hold the contact counted). QC's eye check ("the clips show what the item says") may fail on K6 and
    K10 for this alone. Options: (a) as built (SPEC's rule); (b) an item links the rallies where the fault happens (K10
    his pop-ups, K20 a contact not set, K6 his longest transition dwells, K1 the returns he was not back for, K12 his
    unforced errors), the denominator's ids staying in metrics.json; (c) (b) only for the report, from the tables.
75. **test_m7's two layout tests skip on the builder's PC, so its 8 / 8 is not met here (M7 round 2 gates).**
    `test_ac_7_1_layout` needs `playwright` and its Chromium; neither is in `.venv` nor in pyproject's dev extras, and I
    do not download software without the owner's OK. Its measure taken by hand in the desktop app's Chromium 156
    (`runs/m7r2/m7_fixture.py` writes QC's `run_dir` page; `runs/m7r2/layout.log`): scrollWidth 390 at 390 × 900 and
    1,425 at 1440 × 900 (the test allows width + 1); the three D-PUB reports the same. Options: (a) QC runs the two on
    L at the verdict; (b) the owner OKs `pip install playwright` and `playwright install chromium` in `.venv` and I
    re-run them; (c) playwright joins the dev extras.

## QC log / backlog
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
