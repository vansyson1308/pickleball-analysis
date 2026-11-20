# CURRENT — project state

Updated: 2026-11-20 (QC: **M3 round 7 — dead time halved, gates FAIL; round 8 = one point, one rally (segment serve to serve, then type)**). Branch `v2`. Owner: Anh Sơn. Builder: Claude Code (local; Codex until round 5). QC: Claude (cloud).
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
| **M3 round 8: point segmentation serve to serve (A), typing inside the point (B)** | **current** | ACCEPTANCE M3 round 8; new referee `pub_score.py` |
| M3 closes → M4 (shot types, faults, score; rallies already decoded) → M5 → M6 (reuses pose) → M7 | not started | — |

`qc/CURRENT_MILESTONE` = 3. Earlier state/logs: [`archive/`](archive/) (`CURRENT_m3_round7_2026-11-20.md` = the builder's round-7 log and questions 14–18, verbatim; evidence `M3_ROUND7_EVIDENCE.md`).

## QC verdict — M3 round 7 (`bcc0589` A, `7624855` B): A, B ACCEPTED as steps; gates FAIL; C, D not shipped
QC paths untouched (only Builder log and Questions). L re-ran the clips with round 6's frozen `pose.parquet`: events and
rallies identical (739 / 694 / 491; 69 / 53 / 44), probes and keys identical. Audit `qc/audits/m3_round7_events_audit.json`.

| Gate | Builder (own sample, new rule) | QC (fresh, half size, dead-time events false) |
|---|---|---|
| Hit precision (≥ .85) | .728 / .669 | **.700 (21/30) / .748 (21/28)** — tertiles no longer rank on Orlando (6/10 · 8/10 · 7/10) |
| Bounce precision (≥ .90) | .618 / .659 | **4/9 · 6/9** — all 8 false bounces are dead time |
| Hitter (≥ .90) | .925 / .889 | **18/21** · 20/21 — errors: a serve return and a shot typed to the partner, two across the net |
| Recall, miss-check windows (≥ .85) | .890 / .855 | not re-sampled (FAIL decided) |
| Retention pooled / dead-time emitted (dev set) | .884 / 19 of 50 | same on L: **.884** (round 6 .961), 19/50 (38), true bounces 48/63 (58) |
| `pub_score.py` (new) Daytona: end matched / one per point / events in the dead 3 s | — | .805 / .697 / **0.56 per point** (round 6 .780 / .788 / 0.90); women .432 / .657 / .73 |
| Crossings, AC-3.0b/c, 3.5a, `pub_rallies` | PASS | same, PASS (serve from behind now partly by construction: reported) |
| Builder as judge | — | blind re-judge of 20 of its verdicts: 14/16 agree, both differences QC stricter |

Why: 17 of 24 false events are still dead time — feeds over the net, pickups, dribbles, catches — inside decoded rallies.
Every contact-level rule that removed more of them also removed true play (Question 14). A point has one serve and one end;
round 8 finds the serves, then chooses one end per point with hindsight, and types contacts only inside it.

## Open QC findings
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
- **F-v2-41 dead time leaks into rallies (round 7 A → round 8 A):** round 7 halved it (dev 38 → 19 of 50; `pub_score` 0.90 →
  0.56 events in the 3 s after a point) at the cost of retention .961 → .884; still 17 of QC's 24 false events.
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
**M3 round 8 — one point, one rally** (builder, 2026-11-20). Evidence: [`M3_ROUND8_EVIDENCE.md`](M3_ROUND8_EVIDENCE.md).
Commits: A `dbf2353` point segmentation (`events/point.py`; round 7's resume / pickup / clock / serve votes out; one serve per
setup group; `--no-score`); B `fa79230` typing inside the point (crossing bound `rally.cross_s`, confidence tie-break); docs: the commit adding this log.
- Dev set r3–r7 (round 7's audit added), round 7 → A → B: retention .912 → .854 → **.830** (142/171); dead-time contacts
  emitted 37 → 21 → **22** of 68; other false 31 → 25 → 21 of 47; true bounces 58 → 50 → 51 of 73; hitter 137/142.
- `pub_score` Daytona end matched .805 → .927 → **.951**, one rally per point .697 → .818 → **.818**, events in the dead 3 s
  .56 → .05 → **.05** per point: PASS. Women .432 / .657 / .73 → .432 / .400 / .08 (reported).
- Own sample (seeds 20261126 / 20261127, dead time false; Orlando / Daytona): hit precision **.718 / .792**, bounce **.730 /
  .785**, hitter .976 / .957, recall **.816 / .805**: FAIL. 26 of 38 false events are dead time (21 a rally's first, second
  or last event); 12 of Daytona's 16 missed contacts have no contact candidate (2-D layer).
- Crossings .932 / .855 / .714, 0 events outside rallies, AC-3.0b/c, AC-3.5a (far .006 / .003 / .016) PASS; players.parquet
  identical; stage 124.0 / 151.7 / 77.7 s (idle, `fa79230`); keys OK (490 / 520 lines, `rally:` 8).
- Simulator (A → B): AC-3.1 F1 .894 → **.897**; AC-3.1b clean P .930 → **.943**, R .956 → **.952**; weak P .884 → **.910**,
  R .860 → .863; rallies 42 → **43** / 43.
- F-v2-42: J7O03, G534 gone; J7O19, J7D42, G501, H636, H680 remain. F-v2-43 tried and removed (Question 23).
- Tests on `fa79230`: unit 472 passed (13 min); acceptance 163 passed, 151 skipped, 0 failed (30 min, `-n 6`); ruff check + format clean. diff-reviewer: no blocking finding; fixes applied (tests, a
  docstring, `--no-score`), the rest in Questions 22 and 24.
- Processes: my runs (final 14524, timing 6536, test suites) all exited; none left. Trial folders under `runs/m3r8/` removed (kept `final/`, `own/`, `windows/`, scripts, logs).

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
19. **Retention without pickups.** Pooled r3–r7 retention .912 (round 7) → .830, dead-time contacts emitted 37 → 22 of 68.
    Of 51 lost true hits and bounces, 42 lie between decoded rallies, 39 of them with a setup found around them: no rally was
    opened there (`runs/m3r8/lostwhy_final.txt`). Round 8 has no pickup. Is a rally start without a found serve acceptable
    (e.g. three in-play shots in a row, priced one unit like round 7's pickup, outside a setup's dead time), or does the
    retention gate move to the per-point measure (`pub_score`)?
20. **E11** (round-3 audit, verdict correct) reads as a pre-serve dribble on its context: B1 behind his baseline bounces the
    ball (floor 483.32 s, 483.77 s; paddle 483.65 s with the ball in hand by pose, 483.95 s) and serves at 486.70 s. Re-judge?
21. **Women: one rally per point .657 → .400** (reported clip): a contact-free stretch ≥ `rally.min_dead_s` separates two
    points (SPEC 5.7; without it 5 of the simulator's 43 rallies merge), and women's sparse far-side candidates leave such
    stretches inside a point. Twice `min_dead_s` gives women .600 and the same simulator, but that factor would be chosen on
    women's overlay; the SPEC value is kept. Keep it?
22. **Constants without a config key** (unitless or derived; chosen once, compared on the audit set, not tuned): `TIE` 0.1
    vote × the candidate's confidence (two candidates of one contact); setup bins `min_dead_s / 8`, gaps up to 3 bins bridged
    (0.75 s), ≥ 4 bins kept (1.0 s), a setup's side by majority; "deep" = beyond half-way between the kitchen line and the
    baseline; `serve_line_m` reused as the relaxed cue's tolerances (beyond a sideline by more than it; partners ≥ court
    width − 2 `serve_line_m` = 5.1 m apart) — changing the serve-line tolerance moves the cue (review #3, #4). Keys, or as is?
23. **F-v2-43 (server serves, receiver returns) removed after evidence.** Relabelling the serve and return from the
    formation moved hits to players 2.3–4 m from the ball where the 2-D nearest player was 0.2–0.6 m away: women's AC-3.5a
    far hits .016 → .032 (FAIL); the dev hitter is 137/142 without it, 136/142 with it; J7O40 is ambiguous in the frame (A1
    0.32 m, A2 1.0 m). Keep the 2-D hitter for the serve and return in M3 and leave the roles to M4's shot model?
24. **The players' walk-off prices going on, not ending (Q15 as read).** Ending a rally before `lost_ball_s` keeps its
    price (one piece of evidence) when the cue fires. The diff review's computed case: a winner, the players walk off, a pickup
    tap ~1 s later: going on with the tap as a volley ≈ −0.08 (the cue's cost against the paddle candidate's emission), ending 1.47:
    the tap becomes a hit. Waiving the early-end price when the players relax would price the **end** (not the contact). Allowed
    under Q15? (Not changed this round: the own sample was judged on these events.)
25. **What limits the gates now** (own sample): of Daytona's 16 missed contacts, 12 have no contact candidate within 6
    frames and 3 are a bounce and a hit 2–5 frames apart given as one floor candidate — upstream of the decoder (2-D contact
    layer). Of 38 false events 26 are dead time; by position 21 sit at a rally's ends, 17 inside. Is round 9 the contact
    layer (a second candidate after a bounce, far-side dinks), the rally's ends (Question 24), or both in order?

## QC log / backlog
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
