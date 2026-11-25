# M5 round 1 — evidence (builder, 2026-11-26)

M4's carry (AC-4.7, DECISIONS D25) and the first KPIs. Three code commits, each measured on its own:
- **A0** (`f56b1e9`): the shot types reuse `reconstruct`'s fits (Answer 41).
- **A** (`4dba6ca`): serves and rally edges (AC-4.7).
- **B** (`065a8be`): the KPIs QC's fixtures cover (AC-5.1 in part, AC-5.2, AC-5.3).

How everything was measured:
- Simulator numbers come from QC's `analyzed()` on the 8 gated scenes, scored as `tests/acceptance/test_m4.py` does
  (`runs/m5r1/sim_metrics.py`).
- Each variant was dumped from a frozen snapshot of the code (`runs/m5r1/simrun.sh`), so later edits never reached a
  running measurement.
- D-PUB numbers are leave-one-clip-out with M4's committed models (no retraining); women is rally scoring to 21.

## A0 — the shot types reuse reconstruct's fits

**What changed:** `reconstruct(..., keep_arcs=True)` hands back the arcs it fitted (after the size-model refit; `[]`
without a ball). `shot_types.flights()` reads them instead of refitting `physical_arcs` on the same inputs.

**Identical:** every table, shot types included, on the 8 scenes (before at 8e78c3a vs after) and the 3 clips
(against M4 round 3's final runs).

**Stage time** (`ball_events_seconds`): before / after back to back, one clip at a time, idle PC
(`runs/m5r1/timing.sh`: 8e78c3a and A0 worktrees).

| Clip | before | after |
|---|---|---|
| women | 103.7 s | 99.5 s |
| Orlando | 148.2 s | 127.1 s |
| Daytona | 153.2 s | 135.3 s |

The unit tests pin the kept arcs to the old refit (field by field, and by their fits' states), `flights()` on
hand-built arcs, and `reconstruct` without a ball.

## A — serves and rally edges (AC-4.7)

### The causes, one at a time (each on every `test_m4.py` gate)

| Variant (cumulative) | winner: correct of paired (43 true) | shot idx | two-bounce | finals 201 / 202 / 203 | parity false | kitchen no ankles | kitchen with pose |
|---|---|---|---|---|---|---|---|
| before A (`sim_0`) | 37 of 40 | .993 | 14/18 | 1–0 / 9–1 / 10–8 | 2/12 | 8/9 | 13/15, 0/124 |
| a1 contact rule + floor serve option (`A1`) | 37 of 40 | .993 | **15/18** | same | 2/12 | 8/9 | same |
| + a4 shot-3 setup rule (`A14`) | 37 of 40 | .993 | 15/18 | **11–8** / 9–1 / 10–8 | 2/12 | **9/9** | same |
| + own-serve override in the anchors (`A14b`) | **38 of 41** | **1.000** | 15/18 | 11–8 / … | 2/12 | 9/9 | same |
| + unseen-serve start at the ball's flight (`A14c`) | **39 of 42** | 1.000 | 15/18 | 11–8 / … | 2/12 | 9/9 | same |
| observed serve faults skip the fault prior (`A14d`, experiment) | 39 of 42 | 1.000 | 15/18 | 11–8 (48 rallies) | 2/13 | 9/9 | 0/126 |
| **shipped (`A18`)**: a1 contact rule + own-serve override (shot-type macro .908 → .912) | **38 of 41** | **1.000** | **15/18** | 1–0 / 9–1 / 10–8 | 2/12 | 8/9 | 13/15, 0/124 |

A later review attributed each rule by reverting it alone:
- `struck_behind` gives two-bounce 15/18 and Orlando's 138.42.
- The own-serve override gives the winner pair and shot idx 1.000; it changes nothing on D-PUB.
- The a4 rules give seed 201 and the 9th kitchen fault.
- The floor serve label and the dead-ball rule have no measured effect of their own, so they are not shipped.

### What ships
- **a1, `contacts.struck_behind`:**
  - The rule: a 2-D floor break off the court volume, in the reach of a player behind his own baseline, whose ground
    point lies farther from the camera than his feet and inside the court's width, is his paddle contact, not foreign.
  - Why: a far serve hit toward the camera turns vertically in the image, like a bounce; that ground point is the
    airborne ball's projection.
  - On the simulator: 3 far serves were typed foreign, 6 floor (`runs/m5r1/serve_census.py`).
  - No baseline tolerance: the simulator's far servers stand about 0.49 m behind the line, so `rally.serve_line_m`
    would undo the rule.
- **a1, the own-serve override in `point_anchors`:** the decoder's own serve counts as observed whatever its emission,
  so its crossed-and-landed check applies. The serving team's third shot in its formation no longer replaces it
  (end_change_match 84.87: the Viterbi path took B2's true serve, and the anchors replaced it with B1's third shot).

### What does not ship, and why
- **a4** (a rally split at a setup seen mid-rally; seed 201 198 s and 234.9 s): three formation rules each fix it on the
  simulator (finals 201 1–0 → 11–8, rallies 49 → 47, kitchen 8 → 9/9). Each changes D-PUB events (blind-judged:
  `runs/m5r1/judge_diff.json`, `judge_diff17.json`; Question 43):
  - **A14f** (shot-3 rule; its run is gone, the diff survives in `runs/m5r1/diff/`):
    - Daytona: +192.49 A2 hit, judged **dead** (a dead-time event on a roster clip); two true bounces lost (653.70,
      655.14);
    - women: +299.47 and +243.24, judged dead.
  - **A16** (shot-3 or a dead-ball gap):
    - Daytona: a false serve at 655.52 and an invented point (23 `parity_ok` flips); the two true bounces lost;
    - Orlando: rallies 63 → 61;
    - women: +335.74, true.
  - **A17** (only after a dead-ball gap):
    - Daytona: +394.04 true; +394.74, QC's false K8D47 (dev "other false" 13 → 14/52); two points merged across the
      137.0 change (end matched .878 → .854); rallies 52 → 51;
    - Orlando: rallies 63 → 61; a true bounce at 2.90 in place of a true one at 4.72;
    - women: +335.74 true, +762.50 true;
    - dev retention 174/216.
- **a2** (9 serves without a candidate; 7 are far serves):
  - Cause: the ball hangs almost still through the toss (1.3–1.9 px / frame), then leaves 3–18× faster. The hinge's
    grid stage passes (χ² 84, gain 2.8e-7 over a noise floor of 2.5e-7). The final test against a smooth cubic fails
    (gain ≈ 1.8e-7), so no candidate comes out (`runs/m5r1/turns_offline.py`; the docs review replicated the final stage).
  - The global threshold is not changed.
  - SPEC v2.12's start (the formation's break) gains nothing on the simulator; it was not measured on D-PUB, where
    that run crashed.
  - The ball-flight start (A14e) pairs one more rally on the simulator and moves 47 D-PUB rally starts (Question 44).
- **a3** (serve faults the decoder does not take):
  - Of the 16 unpaired true rallies at A18 across the 8 scenes (`runs/m5r1/points_trace_A18.log`), 10 are one-shot
    serve faults (net or out).
  - The other 6 open late: serves without a candidate (159.0, 89.4, 133.9), a far serve typed floor (52.1), 258.7
    opened at its fifth shot, and 212.5.
  - The scorer gives their serves P(play) .15–.72 (in-play serves: median .84); with the serve-fault prior
    (S = 2.94) the dead path wins.
  - Letting an observed fault skip the prior (A14d) gained no pair and added a false rally.
  - The cause is the scorer's emissions for serve faults.

### AC-4.7 at the close of this round (A18)

| Gate | Value | Status | Remaining causes (`runs/m5r1/points_trace.py`, `faults_list.py`) |
|---|---|---|---|
| rally winner (all 43 paired, ≥ .95) | 38 of 41 paired | FAIL | unpaired: 250.5 (serve fault, a3), 159.0 (serve without a candidate, a2); three wrong winners: 236.97 (a net end read wrong), 405.70 and 538.1 (out landings at the rally's end not decoded) |
| two-bounce faults ≥ .90 | 15/18 | FAIL | 46.43: a candidate the decoder drops; 109.70: B1 / B2 swap (identity, Q45); 183.03: serve without a candidate (a2) |
| final scores ≥ 90 % exact | 0/3 (1–0, 9–1, 10–8) | FAIL | the seed 201 split (a4, Q43); undecoded serve faults (a3); out landings at a rally's end not decoded; 451.2 identity swap |
| parity: all injected, false ≤ .10 | 4/4, 2/12 | FAIL | two false alarms: 40.63 (the score drifts from 29.77, an out end decoded `unknown` with the wrong winner, and an extra service-fault rally at 32.17); 53.00 (identity swap, Q45; fixing it alone gives 1/12 = .083) |
| kitchen faults without ankles ≥ .90 | 8/9 | FAIL | the 9th is decoded as shot 2: the a4 split (fixed by every Q43 variant) |
| still passing | AC-4.1, shot idx 1.000, shot types .912, kitchen with ankles 13/15 (0/124), AC-4.6 simulator recall | PASS | |

### D-PUB (A18 vs M4 round 3; LOCO)
- Orlando:
  - +1 hit, 138.42 B2 (`struck_behind`), blind-judged true and in play (`runs/m5r1/judge_diff.json`, ORDA01);
  - rallies, contacts and shots otherwise identical.
- Daytona: byte-identical.
- Women: one contact retyped (206.94), no event added or removed; event confidences move by ≤ 2.4e-12.
- Players are identical. No dead-time event is added.
- Daytona `pub_score` .878 / .879 / .05 PASS, winner 21/41, server 15/22. Dev set 173/216, 22/81, 13/52 (identical).

## B — KPIs (AC-5.1 in part, AC-5.2, AC-5.3)

**What changed:**
- `metrics/kpis.py` (new) computes K1, K3, K4, K5, K11, K18, K19 and K20 by SPEC §7 (K15 was already there).
  - Thresholds: from config only (`metrics.*`, `kitchen.at_line_max_m`, `zones.nvz_depth_m`).
  - Rates: num / den, and null when den = 0.
  - `rally_ids`: per block, KPI key → rallies.
  - Every key is in the empty layout.
- Readings where SPEC is open are in Question 46.

**Measured:**
- `tests/acceptance/test_metrics.py`: 18/18 (8 failed before).
- `test_m5.py`: 4/4.
  - K3 per-player median error .000 / .033 / .017 / .067 s, median .025 (gate ≤ .2).
  - K18 error .009 / .008 m (gate ≤ .15).
  - The simulator's metrics validate against the schema.
- Unit `test_kpis.py`: 8.

K5 counts the serving team's third shots only. The coverage line below counts every shot 3 (Daytona: K5 counts 39
of 40).

**D-PUB per clip**, from the final runs (`runs/m5r1/kpi_report.py`). Rates are num/den; distributions give n and the median; "coverage" is the share of rallies / shots / frames / contacts each KPI could be computed on (an `unknown` shot type counts as not computable).

#### pirates-orlando-men: 61 decoded rallies, 285 rally shots
- coverage: K1 serves with a landing point: 1/55 = 0.02; K3 rallies with a return / with a third shot: 49/61 = 0.80; 45/61 = 0.74; K5 third shots with a known type: 6/45 = 0.13; K11 rallies whose last shot has an outcome: 24/61 = 0.39; K4 rallies with both teams' pairs tracked: 57/61 = 0.93; K18 in-rally frames with both partners: A 18053/19822 = 0.91; B 16362/19812 = 0.83; K19 opponent contacts with both partners: A 120/134; B 127/151; K20 opponent contacts with the player seen: A1 128/134; A2 125/134; B1 142/151; B2 136/151
| KPI | A1 | A2 | B1 | B2 |
|---|---|---|---|---|
| K1_serve_depth_m | n 0 | n 0 | n 0 | n 0 |
| K3_kitchen_arrival_s | n 13, median 2.07 | n 4, median 1.93 | n 16, median 2.04 | n 24, median 1.84 |
| K11_error_counts | net 2 out 0 two_bounce 1 nvz 1 | net 1 out 3 two_bounce 0 nvz 1 | net 4 out 1 two_bounce 0 nvz 1 | net 2 out 3 two_bounce 1 nvz 0 |
| K20_set_at_contact_rate | 67/128 = 0.52 | 50/125 = 0.40 | 73/142 = 0.51 | 64/136 = 0.47 |
| K15_distance_m | 639.2 | 725.3 | 658.6 | 861.6 |
| team KPI | A | B |
|---|---|---|
| K4_line_first_rate | 9/57 = 0.16 | 12/57 = 0.21 |
| K5_third_shot_mix | drop 1 drive 1 unknown 24 | drop 2 drive 1 other 1 unknown 15 |
| K18_partner_distance_m | n 18053 frames, mean 2.96 | n 16362 frames, mean 3.25 |
| K19_split_rate | 17/120 = 0.14 | 27/127 = 0.21 |

#### pirates-daytona: 51 decoded rallies, 310 rally shots
- coverage: K1 serves with a landing point: 5/32 = 0.16; K3 rallies with a return / with a third shot: 34/51 = 0.67; 40/51 = 0.78; K5 third shots with a known type: 9/40 = 0.23; K11 rallies whose last shot has an outcome: 31/51 = 0.61; K4 rallies with both teams' pairs tracked: 50/51 = 0.98; K18 in-rally frames with both partners: A 19505/20894 = 0.93; B 19245/20851 = 0.92; K19 opponent contacts with both partners: A 141/148; B 147/162; K20 opponent contacts with the player seen: A1 144/148; A2 145/148; B1 155/162; B2 154/162
| KPI | A1 | A2 | B1 | B2 |
|---|---|---|---|---|
| K1_serve_depth_m | n 0 | n 0 | n 1, median 0.19 | n 4, median 1.43 |
| K3_kitchen_arrival_s | n 14, median 1.90 | n 17, median 2.07 | n 14, median 2.19 | n 12, median 2.98 |
| K11_error_counts | net 3 out 3 two_bounce 0 nvz 1 | net 3 out 2 two_bounce 0 nvz 0 | net 0 out 2 two_bounce 0 nvz 0 | net 1 out 1 two_bounce 0 nvz 0 |
| K20_set_at_contact_rate | 71/144 = 0.49 | 73/145 = 0.50 | 73/155 = 0.47 | 87/154 = 0.56 |
| K15_distance_m | 654.2 | 677.5 | 774.6 | 662.8 |
| team KPI | A | B |
|---|---|---|
| K4_line_first_rate | 16/50 = 0.32 | 7/50 = 0.14 |
| K5_third_shot_mix | drop 1 drive 3 unknown 16 | drop 1 drive 3 other 1 unknown 14 |
| K18_partner_distance_m | n 19505 frames, mean 2.92 | n 19245 frames, mean 2.84 |
| K19_split_rate | 17/141 = 0.12 | 16/147 = 0.11 |

#### pirates-women: 35 decoded rallies, 104 rally shots
- coverage: K1 serves with a landing point: 0/16 = 0.00; K3 rallies with a return / with a third shot: 18/35 = 0.51; 14/35 = 0.40; K5 third shots with a known type: 2/14 = 0.14; K11 rallies whose last shot has an outcome: 13/35 = 0.37; K4 rallies with both teams' pairs tracked: 30/35 = 0.86; K18 in-rally frames with both partners: A 4002/4260 = 0.94; B 3092/4139 = 0.75; K19 opponent contacts with both partners: A 38/39; B 46/65; K20 opponent contacts with the player seen: A1 38/39; A2 39/39; B1 56/65; B2 54/65
| KPI | A1 | A2 | B1 | B2 |
|---|---|---|---|---|
| K1_serve_depth_m | n 0 | n 0 | n 0 | n 0 |
| K3_kitchen_arrival_s | n 3, median 1.07 | n 2, median 6.41 | n 3, median 2.07 | n 3, median 1.33 |
| K11_error_counts | net 0 out 1 two_bounce 0 nvz 0 | net 0 out 3 two_bounce 0 nvz 0 | net 0 out 1 two_bounce 0 nvz 0 | net 1 out 1 two_bounce 0 nvz 0 |
| K20_set_at_contact_rate | 13/38 = 0.34 | 21/39 = 0.54 | 36/56 = 0.64 | 25/54 = 0.46 |
| K15_distance_m | 559.9 | 659.2 | 617.6 | 580.3 |
| team KPI | A | B |
|---|---|---|
| K4_line_first_rate | 0/30 = 0.00 | 5/30 = 0.17 |
| K5_third_shot_mix | drive 1 unknown 10 | drop 1 unknown 2 |
| K18_partner_distance_m | n 4002 frames, mean 2.60 | n 3092 frames, mean 3.39 |
| K19_split_rate | 2/38 = 0.05 | 12/46 = 0.26 |

## Final runs, guards, sample
**Final runs**
- Run: `pba reanalyze` at `065a8be` (`runs/m5r1/final_all.sh loco`, `runs/m5r1/loco`), idle PC, one clip after another.
- Every table is identical to A18's trial runs.
- Against M4 round 3's final runs:
  - Orlando +1 true hit; Daytona byte-identical; women one contact retyped;
  - rallies and players are identical.

**Guards**

| Guard | Result |
|---|---|
| AC-4.1 | 82/82 |
| every test_m4 / AC-4.6 simulator test that passed at M4's close | still passes (shot idx 1.000, shot types .912, kitchen with ankles 13/15, AC-4.6 simulator recall) |
| AC-4.5 / AC-4.6 never worse on D-PUB | Paired with M4 round 3's build: every sampled false or dead event is emitted there too. Daytona's events are byte-identical, and Orlando gains one true hit. One reading is worse by the sample rule; it is this draw (below). |
| no net dead-time event added on the roster clips | 0 (Orlando's one added event is judged true, in play) |
| `pub_score` Daytona gate | .878 / .879 / .05 PASS; winner 21/41, server 15/22 |
| players byte-identical | yes |
| budgets | `keys.py` OK |
| women stage ≤ 132 s idle | **78.3 s** |

**Own sample** (`docs/M5_ROUND1_AUDIT.jsonl`; QC_PROTOCOL 3d, fresh seeds 20261511 / 20261521)
- Drawn from the final LOCO runs:
  - precision: 60 hits + 20 bounces per roster clip, 30 + 10 for women;
  - windows: up to 30 inside and 10 outside per roster clip;
  - only ±15 frames of QC audit events are excluded.
- Seeds: precision 20261511 / 12 / 13, windows 20261521 / 22 / 23.
- Daytona is 14 inside windows short (it has no more spaced inside windows); Orlando is 1 short.
- Eight image-only judges, round 3's brief.
- 265 rows, sha256 `0721b0a6…`.

| | Orlando | Daytona | women |
|---|---|---|---|
| hits true / false / dead / unclear | 56 / 1 / 3 / 0 | 51 / 6 / 3 / 0 | 20 / 9 / 1 / 0 |
| in-play hit precision | .982 [.907, .997] | .895 [.789, .951] | .688 [.506, .826] |
| hits, dead time false (AC-4.5) | .933 [.841, .974] | .850 [.739, .919] | .666 |
| bounces true / false / dead / unclear | 14 / 0 / 6 / 0 | 17 / 0 / 3 / 0 | 7 / 0 / 3 / 0 |
| in-play bounce precision | 1.000 [.783, 1.000] | 1.000 [.815, 1.000] | 1.000 |
| bounces, dead time false (AC-4.5) | .708 [.488, .860] | .848 [.636, .947] | .717 |
| hitter | 54 / 56 = .964 | 45 / 51 = .882 [.766, .945] | 18 / 20 |
| recall, pooled windows | 55 / 71 = .775 [.665, .856] (inside alone 55 / 70 = .786: outside window OR51W33 holds a missed in-play bounce) | 32 / 47 = .681 [.538, .796] | — |

**Never worse (paired first; `runs/m5r1/paired_r3.log`, `paired_m3r10.log`).** Baselines are ACCEPTANCE's: AC-4.6
against M3 round 10 and AC-4.5 against the M3 close.
- **The one reading worse by the sample rule, Orlando bounces with dead time false:**
  - .708 against .952: worse by the sample rule (upper .860).
  - All 6 dead bounces are emitted by M4 round 3's build too, and 5 of them by round 10's.
  - The one new against round 10 (OR51P016) has been emitted since M4.
- **Daytona recall:**
  - .681 [.538, .796] against .778: not worse.
  - Every miss is missed by M4 round 3's and round 10's builds too.
  - Two windows (DA51W05, DA51W12) were re-judged blind. Their first lists contradicted the emitted frames: the
    signed ring labels "B+38" and "H−47" had been read as +58 and +47. The first judgement stays in the ledger beside
    the new one.
- Every other reading is not worse: Orlando hits .982 and recall .775; Daytona recall .681 and hitter .882 (upper .945 ≥ .887); dead
  time false hits .850 and bounces .848 (upper .947 ≥ .849).
- **Women** (reported): 9 false and 1 dead hit. All are emitted by M4 round 3's build; 2 are new against round 10.
- Judges' notes: a contact near ±3 frames (DA51P055, WO51P001), serve feeds and dribbles judged dead
  (OR51P019: a pre-serve drop bounce).

## Tests, budgets, runtime
- `ruff check .` and `ruff format --check .`: clean.
- Unit (at `065a8be`): 534 passed.
- Acceptance (`-n 6 --dist loadfile`, 45 min, at `065a8be`; `runs/m5r1/acceptance.log`): 273 passed, 5 failed, 39 skipped.
  - M4 round 3 had 251 / 5 / 61. `qc/CURRENT_MILESTONE` = 5 now runs `test_metrics.py` and `test_m5.py`, and every
    one of them passes.
  - The 5 failures are exactly the AC-4.7 gates at the values above.
- Budgets (`keys.py`: OK): ball + event + shot types 1,706 / 1,750; decoder 520 / 560; scorer 160 / 250; outcome
  427 / 450; keys 27 / 28; `rally:` 7 / 8, `pose:` 6 / 6.
- Stage runtime (final runs, idle PC, `run.json › ball_events_seconds`): Orlando 124.2, Daytona 135.8, women
  **78.3 s** (≤ 132; M4 round 3: 190.5 / 203.0 / 113.6).
- Players are byte-identical before and after every final run (sha256 458ae1e7…, f764a1ce…, 04a318c5…).

## Reviews
- **A0:** diff-reviewer, two passes. First pass: HIGH, a stream without a ball crashed on `pop("arcs")` (fixed); MEDIUM,
  time unmeasured (measured above) and the arcs' equivalence unpinned (tests added). Second pass: nothing wrong.
- **A:** diff-reviewer, five passes. They found:
  - the tree differing from the measured snapshot (fixed: every number above is from the snapshot that was
    committed);
  - the `quiet` anchor rule, the floor-serve label and its floor twin, the unseen-start's departure from SPEC: all
    taken out;
  - the a4 rules' Daytona costs: taken out (Question 43);
  - the override's missing test: added and mutation-checked.
- **B:** diff-reviewer, three passes. They found:
  - K1 measured to the wrong baseline;
  - K3's roles, its untracked players and its never-arrived count;
  - K4's denominator;
  - K5's third shots and its win rate;
  - a ±1-frame tolerance;
  - data-dependent keys.
  All fixed, with unit tests.
- **Docs:** diff-reviewer, one pass.
  - HIGH: two Daytona window rows contradicted the emitted frames. They were re-judged blind; Daytona recall is now
    .681, not worse.
  - MEDIUM:
    - Question 43 now gives each variant's full D-PUB footprint;
    - Question 44 now has the count (47), both gains and costs, and the measured scope of SPEC's start;
    - the parity causes and Question 45 now name the right rallies.
  - LOW, all fixed:
    - the winner row's three wrong winners;
    - the cubic test's gain;
    - Orlando's outside window;
    - the a3 count;
    - K5's shot-3 reading;
    - outputs saved (`serve_census_0.log`, `points_trace_A18.log`, `faults_list_A18.log`);
    - the table header.

## What is not verified
- The scorer's transition constants are round 10's (`transitions_fit.used = "round10"`); they are not refit on A's
  graph.
- K1 and K5 on D-PUB rest on few landing points and typed third shots (F-v2-36, F-v2-58).
- KPIs on D-PUB have no truth.
