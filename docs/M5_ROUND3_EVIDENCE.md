# M5 round 3 — evidence (builder, 2026-11-26 – 27)

AC-4.7 (A) and the KPIs on real footage with the last KPIs (B), DECISIONS D27; M5's last round. Two code commits, each
measured on its own:
- **A** (`eb379b9`): Answer 47 (parity reads every team), an inferred point's own formation, out / net ends from the
  next floor point; Answer 48's fitted serve-fault constant measured and recorded, not used.
- **B** (`56d9cae`): F-v2-64, Answer 50's readings, landings from bounces (b1), shot types from ground evidence (b2,
  `typed_2d`), and QC's 5 new fixtures (K7, K9 / K13, K14, K21, K24).

How everything was measured:
- Simulator: QC's `analyzed()` on the 8 gated scenes, scored as `tests/acceptance/test_m4.py` does
  (`runs/m5r3/sim_metrics.py`), each variant dumped from a frozen snapshot of the code (`runs/m5r3/simrun.sh`).
- D-PUB: `analyze_detections` on the frozen runs (`runs/m5r3/dpub_variant.sh`), LOCO; then the Daytona score probe, the
  dev set, the event diff (against round 2's final runs, equal to B0's events) and a rally-by-rally score diff against
  B0 (`runs/m5r3/score_diff.py`; every diff quoted here is in `runs/m5r3/score_diffs.log`).
- Windows paths ignore case: the runs named `VA` (A as committed) and `VB` overwrote `Va` ((a) alone) and `Vb` ((b)'s
  first form). `sim_Va.json`, `simdumpVa` and `fast_Va` are A as committed; the (a)-alone and (b)-alone rows below were
  read when they ran (this session's transcript) and (b)'s equals `sim_Vb2.json`, which survives.
- `B0` is HEAD `2a8983c` (round 2's build). It reproduces round 2's numbers exactly, on the simulator and on D-PUB.
- Final numbers come from `pba reanalyze` on fresh copies of the frozen runs (`runs/m5r3/final_all.sh loco`).

## A — AC-4.7

### Each change, then together (simulator, the 8 gated scenes)

"Rows" counts end_change_match's decoded rallies plus its inferred points; "inferred" sums all 8 scenes. (d) was not run
alone in its shipped form; its effect is read rally by rally from (a) + (b) to (a) + (b) + (d) (below).

| Variant | rows | winner (correct of paired) | two-bounce | finals exact | parity injected · false | kitchen without ankles | inferred |
|---|---|---|---|---|---|---|---|
| B0 | 42 + 1 | 39 of 42 | 16/18 | 1/3 (201 11–9) | 1/4 · 1/12 | 9/9 | 7 |
| (a) parity reads every team | 42 + 1 | 39 of 42 | 16/18 | 1/3 | **4/4** · 2/12 | 9/9 | 7 |
| (b) first form: the serving team's formation | 42 + 1 | 39 of 42 | 16/18 | 1/3 | 1/4 · 1/12 | 9/9 | 2 |
| (c) the fitted serve-fault constant in use | 42 + 1 | 39 of 42 | 16/18 | 1/3 | 1/4 · 1/12 | 9/9 | 6 |
| (a) + (b) + (d) = **A as shipped** (`sim_Va.json`) | 42 | 39 of 42 | 16/18 | 1/3 | 4/4 · 2/12 | 9/9 | **1** |

Shot idx 1.000 and the shot types' macro (.912) in every row; the 42 decoded end_change_match rallies are the same.

- **(b)** B0's 7 inferred points: 6 lie in gaps without a true rally, one (nvz_faults_pose 212.53) is a true missed point.
  A keeps that one and removes the six.
  - The first form of (b) removed 5 (201 447.42, 203 139.07, parity 246.0, two-bounce 105.78, nvz_faults_pose 147.7).
  - end_change_match 426.12 followed a B "setup" right after B's own rally (423.5–424.75: both players still and deep);
    merging one team's setups less than `rally.min_dead_s` apart (as `point.groups`, the diff review's finding) makes it
    part of the formation B served 419.83 from, so it no longer counts.
  - The shipped form reads a formation of either team (Daytona, below): on the simulator it gives the same tables as
    the team-specific form (`sim_Vabd2.json` = `sim_Vabd3.json`).
- **(d)** The brief's mechanism, with one reading: with no decoded bounce after the last hit, a floor candidate (a
  detected floor contact the decoder did not take) that is the first candidate after it within `rally.lost_ball_s` is
  its floor point, a "bounce event through the homography".
  - From (a) + (b) to (a) + (b) + (d), two rallies change: full_game_201 574.87 (`unknown` → `net`, winner unchanged:
    (d)) and end_change_match 426.12 (the inferred point goes: the formation merge of (b)).
  - It reaches none of the 9 wrong winners of F-v2-63: they have no floor candidate (Question 52).
- **(c)** in use pairs two more serve faults (full_game_201 4.73, nvz_faults_pose 130.50; the latter also removes the
  inferred point 147.7) and, through the score sequence, fixes 201 30.07's winner. It breaks Daytona's guards (below),
  so it is recorded, not used.

### (c) Answer 48: the serve-fault constant

- The decoder's cost vector gains `F` for the serve → end path: a serve that lands out, one that bounces on the server's
  side, and a serve whose rally ends before its bounce. Nothing else reads it. With `F = S` decoding is unchanged:
  the diff review compared the decoder's weights with HEAD's over 896 steps in its own scratch script (float32
  identical; float64 within 2e-15), and the final runs' hits, bounces and decoded rally spans equal round 2's (below).
- The trainer fits `F` alone by maximum likelihood on the training clips' corpus (D-PUB + the simulator domain, seeds ≥
  1000; LOCO), with miss, start and end held at round 10's values and both domains' priors at the product's 0 (each
  domain's label noise fitted with it):

| Model | trained on | fitted `F` | log-likelihood | full fit (recorded): start / serve fault |
|---|---|---|---|---|
| `scorer_daytona.json` (for Orlando) | Daytona + simulator | 1.159 | −342.24 | 2.293 / 2.996 |
| `scorer_orlando.json` (for Daytona) | Orlando + simulator | 0.498 | −415.07 | 0.000 / 3.307 |
| `scorer_model.json` (women, simulator) | O + D + simulator | 0.771 | −762.41 | 0.524 / 4.227 |

Round 10's `F` (the start cost) is 2.944.
- Variant "F in use" (`--transitions round10_serve_fault`), against B0:
  - simulator: two of the ten one-shot serve faults pair (full_game_201 4.73, nvz_faults_pose 130.50). The other eight
    have candidates at P(play) ~.56 (round 2's oracle): two such candidates bring ~0.5 in log-odds, below even 0.77.
    (Commit `eb379b9`'s body says "1 of the 9": its trace had left out the two kitchen scenes.);
  - D-PUB: Orlando +3 events, Daytona +7, women +8 / −1; retention 173/216 and dead time 22/81 as before; other false
    13 → 14 / 52. Rallies 62 / 52 / 35 → 63 / 57 / 43; inferred points 1 / 1 / 2 (Orlando 849.32; Daytona 862.06;
    women 620.72, 662.63); finals Orlando 3–5 unchanged, Daytona 6–8 → 8–10, women 20–11 → 6–7;
  - Daytona: end matched .878 → .902, but **one rally per point .879 → .848 and winner per point 21 → 19 / 41**: contacts
    inside a point open one-shot rallies (point 547.1–565.7 gets 3 rally starts, 858.1–869.7 two; added hits at 557.71
    and 865.00 / 868.70 s).
- Not shipped (Answer 48's guards). The committed models keep round 10's cost in use (`transitions.serve_fault` = the
  start's) and record the fit in `transitions_fit.serve_fault` (value, log-likelihood, label noise, the values held, the
  optimiser's status). Their heads are byte-identical to round 2's. The full fit now has eight parameters, so its
  recorded numbers changed too (`transitions_fit.fitted`). Question 51.

### D-PUB (LOCO trials against B0; events, players and hitters identical in every A variant but (c))

| Variant | Daytona end matched · one per point · winner per point | dev retention · dead time · other false | inferred O / D / W | parity violations O / D / W |
|---|---|---|---|---|
| B0 | .878 · .879 · 21/41 | 173/216 · 22/81 · 13/52 | 2 / 1 / 0 | 21 / 21 / 21 |
| (c) in use | .902 · **.848** · **19/41** | 173/216 · 22/81 · 14/52 | 1 / 1 / 2 | 21 / 15 / 22 |
| (a) + (b) as written + (d) | .878 · **.848** · 21/41 | 173/216 · 22/81 · 13/52 | 0 / 0 / 0 | 24 / 26 / 25 |
| **A as shipped** ((b) of either team) | .878 · .879 · 21/41 | 173/216 · 22/81 · 13/52 | 0 / 1 / 0 | 24 / 26 / 25 |

- (b), checked on the frames (`runs/m5r3/check/or849.png`; round 2's `or344.png`):
  - Orlando 344.83 (F-v2-62) and 849.32 go: one formation each, the next serve's own; dead time on the frames, the
    scoreboard holding (849: 826–852.5 s).
  - Daytona 865.00 (point 858.1–869.7 of the overlay) is a real point the decoder missed. The engine's server number had
    drifted (it names B server 2 after 850.25), so "the team that would have served it" is B, while the formation in
    the gap is A's (863.5–869.75). Read as written, (b) removes it and Daytona's one rally per point falls to .848, a
    guard. The shipped form needs a formation of either team besides the next serve's own; it keeps 865.00 (its winner,
    A, is the overlay's B: a wrong winner as before) and still removes both Orlando points. Question 54.
- (a): parity violations rise (21 → 24 / 26 / 25), as Answer 47 expects: rallies whose server read is in doubt are read
  again.
- (d): in the first trial it read two floor points after a near-side hit just past the net as in (Daytona 74.97 s at
  y 6.75 after A1's hit; Orlando 524.24 s at y 6.86 after A2's; found by the diff review in `fast_Vabd3`): a ball meeting
  the net shows just past it from a camera behind the near baseline, so it may be a net ball. Something else decided
  both rallies. The shipped rule leaves out a far-half point read in after a near-side hit (out and net lose for the hitter
  either way), stops at the first candidate whatever its kind (a `foreign` one may be this ball landing far out) and
  flags a floor point's uncertain line call. On D-PUB it then changes no rally (final runs).
- Orlando 827.98 now has no winner: with 849.32 gone, the next serve (B1, 851.70) contradicts both of its winners.
- The ray-bound form of (d) (Question 52 (i), `fast_Vabd`) changes two Orlando rallies against B0: 39.71 `unknown` →
  `net` and 890.52 `unknown` → `out`, the winners unchanged; not checked on the frames.

### AC-4.7 after A, and the trace of every remaining miss

| Gate | round 2 (B0) | A | needed |
|---|---|---|---|
| winner, all 43 paired | 39 of 42 | 39 of 42 | 43 paired, ≥ .95 |
| two-bounce faults | 16/18 | 16/18 | ≥ .90 |
| final scores exact | 1/3 (201 11–9) | 1/3 | ≥ 90 % |
| parity: injected · false alarms | 1/4 · 1/12 | **4/4** · 2/12 (FAIL: .17 > .10) | all · ≤ .10 |
| kitchen faults without ankles | 9/9 | 9/9 | ≥ .90 |

The traces are in `runs/m5r3/points_trace_A.log` (all 8 scenes; (c) in use: `points_trace_Vc.log`).
- **Unpaired true rallies (13, as round 2):** ten one-shot serve faults the decoder does not start (F-v2-60; (c) in use
  pairs two of them): end_change_match 250.50; 201: 4.73, 431.90; 202: 111.30, 134.73; 203: 101.17, 417.77; parity
  84.33, 218.70; nvz_faults_pose 130.50. The other three: 201 52.10 (a far serve typed floor), 203 258.70 (opened at its
  fifth shot), two-bounce 133.90 (a net end decoded 1 s late).
- **Wrong winners among the paired:**
  - end_change_match (the winner gate): 236.97 (its "net" end stands until the next serve, which follows the unpaired
    serve fault 250.50); 405.70 and 538.10 (out balls with no floor point: the drive leaves the picture at its bounce,
    the lob in flight; Question 52);
  - out balls with no floor point: 202 94.40, 298.97; 203 300.27; two-bounce 194.90; parity 29.77, 40.60;
  - last hits missed: 202 118.37 (an out ball credited to the wrong hitter), two-bounce 80.70;
  - 201 30.07 (a net ball at the net, typed paddle: no floor candidate); two-bounce 182.30 (an unseen serve);
  - identity swaps: parity 53.00, 249.43; nvz_faults_pose 150.93, 203.23 (the decoded server's track stands at the
    true partner);
  - nvz_faults 216.67 (a kitchen fault called `unknown` without ankles, as the kitchen gate counts it; the ball's end
    decides).
- **Two-bounce misses (2, as round 2):** 46.43 (no candidate for the return's volley) and 183.03 (after an unseen serve
  the volley cannot be told).
- **Finals** (side-out scoring: only a serving team's win scores):
  - 202 reads 9–0 against 11–1: A's points at 94.40 and 298.97 are lost (out balls without a floor point: B and no
    winner), B's at 118.37 is given to A (its last hit missed). Its unpaired serve faults are side-outs: no point.
  - 203 reads 10–9 against 11–9: A's point at 258.70 is unpaired (opened at its fifth shot). Its serve faults and the lob
    300.27 are side-outs.
- **Parity false alarms (2/12):** 40.63 is score drift (29.77's winner, an out ball without a floor point, and an extra
  service-fault rally at 32.17); 53.00 is an identity swap (the decoded server's track stands at the true partner),
  already in the owner's report with 249.43 (Answer 45).
- Every remaining miss is one of: the scorer's P(play) for one-shot serve faults (F-v2-60), out balls the picture does
  not show landing (F-v2-63), the candidate layer (30.07, 46.43, 52.10, 80.70, 118.37, 258.70), an unseen serve (182.30,
  183.03), or an identity swap (53.00, 249.43). None is in the outcome stage's rules.

## B — real footage and the last KPIs

**What changed**
- F-v2-64 (`events/shot_types.shot_columns`): an answer whose team is missing (None, or NaN on pandas 3) is no
  opponent's, so it converts no pop-up (`isinstance(team, str)`); the unit test runs both.
- Answer 50 / SPEC v2.14 §7:
  - `popup` only from the third shot on (serve and return null; K10's denominator follows);
  - `receivers_at_line` by §3's line zone: both receivers within `geometry.NVZ_DEPTH_M` + `kitchen.at_line_max_m` =
    2.7336 m of the net, the NVZ included (the KPIs' zone reads `zones.nvz_depth_m`, the same 2.1336 m);
  - `K1_serve_in_rate` over serves with a known outcome, with `n_unknown` (schema `rate_known`);
  - `K8_speedup_win_rate` per shot, as shipped.
- **b1, landings from bounces** (`events/outcome.apply`): each hit's first decoded bounce on the other half before the
  next hit (its floor point through the homography, `ground_m`) is its landing where the fit gives none; the hit's
  attrs carry `landing_from_bounce`. The outcome stage already gathers each hit's bounces for its calls; the point and
  time also go to the shot types (temporary columns, dropped after typing).
- **b2, `typed_2d`** (`events/shot_types.ground_flight`, `shot_types`): a shot after the return without a fitted flight
  is typed from ground evidence:
  - the evidence: the hitter's feet; the first bounce's floor point (b1) or, when the opponent takes it next in order
    and no bounce is known before (`is_volley` not false), the next hitter's feet; the time in between;
  - a drag-free flight from `shots.typed_2d_contact_z_m` (1.0 m, about waist height) to the floor, or to that height for
    a volley, gives the launch, the apex and the speed; a flight shorter than a drop from there is a high contact;
  - the incoming speed is the previous shot's (fitted, or its own ground flight: serves and returns included);
  - SPEC 5.7's rules, unchanged; the hit's attrs carry `typed_2d` where it gave a type;
  - the next shot's energy bound reads only fitted evidence (under the switch, none);
  - `shots.withhold_fits` (default false) is the test-only switch that types every shot after the return this way.
- **b3** (`metrics/last_kpis.py`): K7 (match and team), K9, K13, K14 (soft from the third shot on, drives, net errors
  included), K21 (v2: the pair midpoint, the pair on court read from the team's ids, `spacing_mean`), K24 (rates won
  on serve / on return; side-outs: a receiving team's win on the second server, or every one without a server number).
  Every block lists its rallies in `rally_ids` (the match block too). K22 / K23 stay null (M6).
- Budget: the ball + event group (`shot_types*.py` in it) 1,750 / 1,750; `classify`'s rules are written more compactly
  (the same rules in the same order: every fitted shot's type is identical on the simulator, below).

**Simulator** (B on A; `sim_BF.json` against `sim_VA.json`)
- Every `test_m4.py` number equal to A's (winner, two-bounce, finals, parity, kitchen, shot idx 1.000); every shot's idx
  and outcome identical on the 8 scenes.
- **b2's bar, the 3-D fits withheld** (`shots.withhold_fits: true`, `runs/m5r3/simrun_BFW.log`): macro accuracy
  end_change_match **.874**, two_bounce_faults **.850**, nvz_faults_pose **.811** (≥ .75). Weak types: overhead 3 of
  10 / 0 of 3 / 1 of 3 (the contact height is assumed); end_change_match reset .79; nvz_faults_pose drop .71, dink .75. (Before the diff review the switch
  still let the fitted speed reach the next shot's energy bound: .877 / .850 / .811.)
- **Normal typing** (fits as made): macro .912 → .940 (end_change_match), .939 → .975, .962 → .970.
  - The rise comes from shots without a fitted flight that are now typed. On the 8 scenes 25 types change (24 shots
    without a fit, one fitted): 23 match the truth; one does not (full_game_201 17560, a lob where the truth is a dink);
    one has no true shot (parity_errors).
  - One fitted shot changes too: full_game_203 frame 4932, `unknown` → `speedup`. The speed-up rule reads the two
    shots before it, and the one before is now typed dink from ground evidence. Both new types are the truth.
  - Every other fitted shot keeps its type. The next shot's energy bound reads fitted evidence only.
  - So "the normal typing (.912) is unchanged", b2's ship condition, holds only in the reading that no fitted shot's own
    evidence is read differently: the macro reads .940, and fitted shots change through the rules that read the shots
    before them (here one; on D-PUB four, below). Question 53 asks QC which reading applies; under the literal one b2
    does not meet its condition.
- The prototype that chose the evidence (`runs/m5r3/typed2d_proto.py`, offline; `typed2d_proto.log`): .842 / .860 /
  .859 pooled at an assumed contact height of 0.7 / 0.9 / 1.1 m. 1.0 m is a physical prior (about waist height), not a
  value tuned on the simulator; typed_2d's accuracy on real footage is unmeasured (QC's sample at the close).
- QC's fixtures: `tests/acceptance/test_metrics.py` 32 / 32.

**D-PUB** (LOCO trial, B on A, against A): events, rallies, players and scores identical; the shots table changes in
`landing_x / y`, `shot_type` and the shot columns, the hits' attrs gain the two flags.

| Coverage | Orlando | Daytona | women | target |
|---|---|---|---|---|
| serves with a landing point (of them from a bounce) | 1 → **47 / 54** (46) | 5 → **31 / 32** (26) | 0 → 10 / 16 (10) | ≥ 50 % |
| returns with a landing point | 44 / 48 | 30 / 34 | 12 / 19 | — |
| shots after the return typed (of them typed_2d) | 17 → 62 / 183 = **.34** (43) | 26 → 76 / 244 = **.31** (48) | 5 → 18 / 70 = .26 (13) | ≥ 50 % |

- The typing target is not reached on the roster clips.
  - Of the shots after the return without a fitted flight (124 / 146 / 53), 43 / 48 / 13 get a type from ground
    evidence. The rest have no decoded bounce on the other half and no next contact by the opponent in order, or a
    rule cannot be told: a volley's landing is unknown (dink, drop, reset), a speed-up needs the two shots before it
    typed.
  - The fitted shots are typed 17 → 19 / 59, 26 → 28 / 98, 5 → 5 / 17. Four of them change through the speed-up rule
    (Orlando frames 17086, 18537; Daytona 3508, 8146: `unknown` → `drive`): the shots before them are now typed from
    ground evidence (Question 53).
- The events' diff against round 2 shows women "hitter changed 1": an artefact of `dpub_diff.py` (two hits at frames
  5766 and 5768); hits, bounces and hitters are identical frame by frame, and B0 against itself shows the same "1".
  - The diff review's volley conditions cost reach (.38 / .33 / .44 before) for fewer false lobs.

### Every KPI per clip (final runs; `runs/m5r3/kpi_report.py`)

Numerator / denominator (or n) per KPI and player / team, and the coverage each KPI could be computed on. K22 / K23 (technique) stay null: M6.

#### pirates-orlando-men: 60 decoded rallies, 285 rally shots
- K1 serves with a landing point: 47/54 = 0.87 (46 from a bounce)
- K1 serves with a landing point and in play: 44/54 = 0.81
- K1 serves with a known outcome: 53/54 = 0.98
- K2 returns with a landing point: 44/48 = 0.92 (43 from a bounce)
- K7 / K14 shots after the return with a known type; with a fitted speed: 62/183 = 0.34; 59/183 = 0.32
- typed shots after the return (of them from ground evidence, typed_2d): 62/183 = 0.34 (43 typed_2d)
- K24 rallies with a known server and a winner: 52/60 = 0.87
- K3 rallies with a return / with a third shot: 48/60 = 0.80; 46/60 = 0.77
- K5 third shots with a known type: 24/46 = 0.52
- K5 third shots with receivers_at_line: 42/46 = 0.91
- K8 shots after the return with a known type: 62/183 = 0.34
- K10 shots with a fitted speed (soft or not): 84/285 = 0.29
- K10 soft shots with popup told: 39/45 = 0.87
- K11 rallies whose last shot has an outcome: 28/60 = 0.47
- K11 errors with a contact point: 15/23 = 0.65
- K12 shots after the serve whose incoming shot is typed: 124/231 = 0.54
- K4 rallies with both teams' pairs tracked: 56/60 = 0.93
- K18 in-rally frames with both partners: A 18235/20004 = 0.91; B 16507/19994 = 0.83
- K19 opponent contacts with both partners: A 120/134; B 127/151
- K6 / K20 opponent contacts with the player seen: A1 128/134; A2 125/134; B1 142/151; B2 136/151

| KPI | A1 | A2 | B1 | B2 |
|---|---|---|---|---|
| K1_serve_depth_m | n 16, median 1.92, pct_within_1_5m 0.31 | n 7, median 1.69, pct_within_1_5m 0.43 | n 9, median 1.84, pct_within_1_5m 0.11 | n 11, median 1.49, pct_within_1_5m 0.55 |
| K1_serve_in_rate | 18/18 = 1.00 | 7/7 = 1.00 | 11/11 = 1.00 | 15/17 = 0.88 |
| K1_server_back_at_return_rate | 14/17 = 0.82 | 7/7 = 1.00 | 1/7 = 0.14 | 6/12 = 0.50 |
| K2_return_depth_m | n 13, median 2.05, pct_within_1_5m 0.38 | n 6, median 3.71, pct_within_1_5m 0.17 | n 11, median 2.10, pct_within_1_5m 0.18 | n 12, median 2.66, pct_within_1_5m 0.17 |
| K3_kitchen_arrival_s | n 12, median 2.54, n_never 28.00 | n 4, median 1.93, n_never 28.00 | n 16, median 2.04, n_never 16.00 | n 25, median 1.92, n_never 10.00 |
| K6_transition_dwell_s | n 58, median 1.42, pct_at_opp_contact 0.40 | n 60, median 1.78, pct_at_opp_contact 0.55 | n 59, median 0.67, pct_at_opp_contact 0.33 | n 59, median 0.77, pct_at_opp_contact 0.22 |
| K8_speedup_count | 0 | 0 | 0 | 0 |
| K8_speedup_win_rate | 0/0 | 0/0 | 0/0 | 0/0 |
| K8_speedup_by_height | 0 | 0 | 0 | 0 |
| K10_popup_rate | 1/3 = 0.33 | 3/5 = 0.60 | 8/17 = 0.47 | 4/14 = 0.29 |
| K10_popup_converted_rate | 0/1 = 0.00 | 1/3 = 0.33 | 0/8 = 0.00 | 0/4 = 0.00 |
| K11_error_counts | net 3 two_bounce 1 nvz 1 | net 1 out 3 two_bounce 1 nvz 1 | net 4 out 1 nvz 1 | net 2 out 3 two_bounce 1 |
| K11_error_by_zone | 0 | line 1 transition 1 baseline 3 | line 3 transition 1 baseline 1 | line 3 transition 1 baseline 1 |
| K11_error_by_shot_type | return 1 unknown 4 | return 1 drive 2 reset 1 unknown 2 | drop 1 lob 1 unknown 4 | serve 2 return 2 unknown 2 |
| K12_unforced_error_rate | 2/65 = 0.03 | 3/60 = 0.05 | 1/53 = 0.02 | 1/53 = 0.02 |
| K20_set_at_contact_rate | 67/128 = 0.52 | 50/125 = 0.40 | 73/142 = 0.51 | 64/136 = 0.47 |
| K15_distance_m | 639.2 | 725.3 | 658.6 | 861.6 |
| K9_reset_success_rate | 1/1 = 1.00 | 0/1 = 0.00 | 2/4 = 0.50 | 1/1 = 1.00 |
| K13_winners | 0 | 1 | 2 | 1 |
| K21_center_recovery_m | n 120, median 1.13, spacing_mean 2.94 | n 120, median 1.13, spacing_mean 2.94 | n 127, median 1.31, spacing_mean 3.40 | n 127, median 1.31, spacing_mean 3.40 |
| K14_net_clearance_m soft | n 2, median 0.16 | n 3, median 0.30 | n 12, median 0.16 | n 11, median 0.08 |
| K14_net_clearance_m drive | n 2, median 0.42 | n 2, median 0.17 | n 2, median 0.57 | n 0 |

| team KPI | A | B |
|---|---|---|
| K4_line_first_rate | 9/56 = 0.16 | 12/56 = 0.21 |
| K5_third_shot_mix | drop 4 drive 10 unknown 12 | drop 4 drive 4 lob 1 other 1 unknown 10 |
| K5 by receivers_at_line true | drive 1 unknown 1 | 0 |
| K5 by receivers_at_line false | drop 3 drive 7 unknown 10 | drop 4 drive 4 lob 1 other 1 unknown 10 |
| K7_dinks_per_rally | n 60, median 0.00 | n 60, median 0.00 |
| K18_partner_distance_m | n 18235, median 2.64, pct_time_2_4m 0.69 | n 16507, median 2.52, pct_time_2_4m 0.63 |
| K19_split_rate | 17/120 = 0.14 | 27/127 = 0.21 |
| K24_points_won_on_serve | 12/24 = 0.50 | 14/28 = 0.50 |
| K24_points_won_on_return | 14/28 = 0.50 | 12/24 = 0.50 |
| K24_side_outs | 6 | 6 |

- K7 dinks per rally (match): n 60, median 0.00

#### pirates-daytona: 51 decoded rallies, 310 rally shots
- K1 serves with a landing point: 31/32 = 0.97 (26 from a bounce)
- K1 serves with a landing point and in play: 29/32 = 0.91
- K1 serves with a known outcome: 32/32 = 1.00
- K2 returns with a landing point: 30/34 = 0.88 (27 from a bounce)
- K7 / K14 shots after the return with a known type; with a fitted speed: 76/244 = 0.31; 98/244 = 0.40
- typed shots after the return (of them from ground evidence, typed_2d): 76/244 = 0.31 (48 typed_2d)
- K24 rallies with a known server and a winner: 26/51 = 0.51
- K3 rallies with a return / with a third shot: 34/51 = 0.67; 40/51 = 0.78
- K5 third shots with a known type: 22/40 = 0.55
- K5 third shots with receivers_at_line: 36/40 = 0.90
- K8 shots after the return with a known type: 76/244 = 0.31
- K10 shots with a fitted speed (soft or not): 124/310 = 0.40
- K10 soft shots with popup told: 73/75 = 0.97
- K11 rallies whose last shot has an outcome: 31/51 = 0.61
- K11 errors with a contact point: 9/16 = 0.56
- K12 shots after the serve whose incoming shot is typed: 112/278 = 0.40
- K4 rallies with both teams' pairs tracked: 50/51 = 0.98
- K18 in-rally frames with both partners: A 20068/21665 = 0.93; B 19792/21569 = 0.92
- K19 opponent contacts with both partners: A 141/148; B 147/162
- K6 / K20 opponent contacts with the player seen: A1 144/148; A2 145/148; B1 155/162; B2 154/162

| KPI | A1 | A2 | B1 | B2 |
|---|---|---|---|---|
| K1_serve_depth_m | n 7, median 1.31, pct_within_1_5m 0.57 | n 6, median 1.29, pct_within_1_5m 0.50 | n 4, median 1.59, pct_within_1_5m 0.50 | n 12, median 1.44, pct_within_1_5m 0.67 |
| K1_serve_in_rate | 7/7 = 1.00 | 7/8 = 0.88 | 4/5 = 0.80 | 12/12 = 1.00 |
| K1_server_back_at_return_rate | 4/5 = 0.80 | 5/5 = 1.00 | 4/4 = 1.00 | 9/9 = 1.00 |
| K2_return_depth_m | n 6, median 1.73, pct_within_1_5m 0.33 | n 11, median 1.46, pct_within_1_5m 0.55 | n 3, median 3.05, pct_within_1_5m 0.00 | n 7, median 1.58, pct_within_1_5m 0.43 |
| K3_kitchen_arrival_s | n 14, median 1.90, n_never 13.00 | n 17, median 2.07, n_never 15.00 | n 14, median 2.19, n_never 11.00 | n 12, median 2.98, n_never 14.00 |
| K6_transition_dwell_s | n 51, median 1.60, pct_at_opp_contact 0.26 | n 51, median 1.22, pct_at_opp_contact 0.28 | n 50, median 0.75, pct_at_opp_contact 0.25 | n 50, median 0.91, pct_at_opp_contact 0.47 |
| K8_speedup_count | 1 | 0 | 0 | 0 |
| K8_speedup_win_rate | 1/1 = 1.00 | 0/0 | 0/0 | 0/0 |
| K8_speedup_by_height | 0 | 0 | 0 | 0 |
| K10_popup_rate | 14/20 = 0.70 | 6/17 = 0.35 | 7/17 = 0.41 | 11/19 = 0.58 |
| K10_popup_converted_rate | 1/14 = 0.07 | 0/6 = 0.00 | 0/7 = 0.00 | 1/11 = 0.09 |
| K11_error_counts | net 3 out 3 nvz 1 | net 3 out 2 | out 2 | net 1 out 1 |
| K11_error_by_zone | line 3 | line 3 baseline 1 | 0 | line 1 baseline 1 |
| K11_error_by_shot_type | overhead 1 unknown 6 | serve 1 return 1 unknown 3 | serve 1 unknown 1 | return 1 unknown 1 |
| K12_unforced_error_rate | 0/83 = 0.00 | 1/64 = 0.02 | 0/66 = 0.00 | 0/65 = 0.00 |
| K20_set_at_contact_rate | 71/144 = 0.49 | 73/145 = 0.50 | 73/155 = 0.47 | 87/154 = 0.56 |
| K15_distance_m | 654.2 | 677.5 | 774.6 | 662.8 |
| K9_reset_success_rate | 0/2 = 0.00 | 2/2 = 1.00 | 0/2 = 0.00 | 2/2 = 1.00 |
| K13_winners | 1 | 2 | 1 | 2 |
| K21_center_recovery_m | n 141, median 1.27, spacing_mean 2.88 | n 141, median 1.27, spacing_mean 2.88 | n 147, median 1.05, spacing_mean 2.82 | n 147, median 1.05, spacing_mean 2.82 |
| K14_net_clearance_m soft | n 18, median 0.27 | n 12, median 0.13 | n 10, median 0.27 | n 16, median 0.28 |
| K14_net_clearance_m drive | n 2, median 0.51 | n 1, median 0.47 | n 2, median 0.68 | n 2, median 0.38 |

| team KPI | A | B |
|---|---|---|
| K4_line_first_rate | 16/50 = 0.32 | 7/50 = 0.14 |
| K5_third_shot_mix | drop 3 drive 6 lob 1 unknown 10 | drop 3 drive 8 other 1 unknown 7 |
| K5 by receivers_at_line true | unknown 1 | 0 |
| K5 by receivers_at_line false | drop 3 drive 4 lob 1 unknown 8 | drop 3 drive 8 other 1 unknown 7 |
| K7_dinks_per_rally | n 51, median 0.00 | n 51, median 0.00 |
| K18_partner_distance_m | n 20068, median 2.68, pct_time_2_4m 0.71 | n 19792, median 2.49, pct_time_2_4m 0.69 |
| K19_split_rate | 17/141 = 0.12 | 16/147 = 0.11 |
| K24_points_won_on_serve | 4/13 = 0.31 | 5/13 = 0.38 |
| K24_points_won_on_return | 8/13 = 0.62 | 9/13 = 0.69 |
| K24_side_outs | 4 | 5 |

- K7 dinks per rally (match): n 51, median 0.00

#### pirates-women: 35 decoded rallies, 105 rally shots
- K1 serves with a landing point: 10/16 = 0.62 (10 from a bounce)
- K1 serves with a landing point and in play: 5/16 = 0.31
- K1 serves with a known outcome: 14/16 = 0.88
- K2 returns with a landing point: 12/19 = 0.63 (12 from a bounce)
- K7 / K14 shots after the return with a known type; with a fitted speed: 18/70 = 0.26; 17/70 = 0.24
- typed shots after the return (of them from ground evidence, typed_2d): 18/70 = 0.26 (13 typed_2d)
- K24 rallies with a known server and a winner: 16/35 = 0.46
- K3 rallies with a return / with a third shot: 19/35 = 0.54; 14/35 = 0.40
- K5 third shots with a known type: 5/14 = 0.36
- K5 third shots with receivers_at_line: 9/14 = 0.64
- K8 shots after the return with a known type: 18/70 = 0.26
- K10 shots with a fitted speed (soft or not): 23/105 = 0.22
- K10 soft shots with popup told: 11/13 = 0.85
- K11 rallies whose last shot has an outcome: 12/35 = 0.34
- K11 errors with a contact point: 4/7 = 0.57
- K12 shots after the serve whose incoming shot is typed: 28/89 = 0.31
- K4 rallies with both teams' pairs tracked: 31/35 = 0.89
- K18 in-rally frames with both partners: A 4303/4585 = 0.94; B 3342/4464 = 0.75
- K19 opponent contacts with both partners: A 39/40; B 46/65
- K6 / K20 opponent contacts with the player seen: A1 39/40; A2 40/40; B1 56/65; B2 54/65

| KPI | A1 | A2 | B1 | B2 |
|---|---|---|---|---|
| K1_serve_depth_m | n 3, median 1.49, pct_within_1_5m 0.67 | n 2, median 1.27, pct_within_1_5m 1.00 | n 0 | n 0 |
| K1_serve_in_rate | 3/3 = 1.00 | 3/6 = 0.50 | 2/3 = 0.67 | 2/2 = 1.00 |
| K1_server_back_at_return_rate | 2/2 = 1.00 | 2/2 = 1.00 | 0/1 = 0.00 | 1/1 = 1.00 |
| K2_return_depth_m | n 2, median 1.16, pct_within_1_5m 0.50 | n 1, median 2.78, pct_within_1_5m 0.00 | n 3, median 1.73, pct_within_1_5m 0.33 | n 4, median 1.92, pct_within_1_5m 0.25 |
| K3_kitchen_arrival_s | n 3, median 1.07, n_never 9.00 | n 2, median 6.41, n_never 14.00 | n 3, median 2.07, n_never 6.00 | n 3, median 1.33, n_never 6.00 |
| K6_transition_dwell_s | n 34, median 0.90, pct_at_opp_contact 0.46 | n 35, median 0.17, pct_at_opp_contact 0.45 | n 34, median 0.00, pct_at_opp_contact 0.07 | n 33, median 0.00, pct_at_opp_contact 0.19 |
| K8_speedup_count | 0 | 0 | 0 | 0 |
| K8_speedup_win_rate | 0/0 | 0/0 | 0/0 | 0/0 |
| K8_speedup_by_height | 0 | 0 | 0 | 0 |
| K10_popup_rate | 1/1 = 1.00 | 2/3 = 0.67 | 2/2 = 1.00 | 2/5 = 0.40 |
| K10_popup_converted_rate | 0/1 = 0.00 | 0/2 = 0.00 | 0/2 = 0.00 | 0/2 = 0.00 |
| K11_error_counts | out 1 | out 3 | out 1 | net 1 out 1 |
| K11_error_by_zone | 0 | baseline 2 | transition 1 | line 1 |
| K11_error_by_shot_type | unknown 1 | serve 3 | serve 1 | unknown 2 |
| K12_unforced_error_rate | 0/21 = 0.00 | 0/33 = 0.00 | 0/13 = 0.00 | 0/22 = 0.00 |
| K20_set_at_contact_rate | 13/39 = 0.33 | 21/40 = 0.53 | 36/56 = 0.64 | 25/54 = 0.46 |
| K15_distance_m | 559.9 | 659.2 | 617.6 | 580.3 |
| K9_reset_success_rate | 0/0 | 1/1 = 1.00 | 0/0 | 0/0 |
| K13_winners | 0 | 1 | 0 | 1 |
| K21_center_recovery_m | n 39, median 1.63, spacing_mean 2.67 | n 39, median 1.63, spacing_mean 2.67 | n 46, median 1.44, spacing_mean 3.34 | n 46, median 1.44, spacing_mean 3.34 |
| K14_net_clearance_m soft | n 0 | n 0 | n 2, median 0.43 | n 3, median 0.72 |
| K14_net_clearance_m drive | n 0 | n 2, median 0.29 | n 0 | n 0 |

| team KPI | A | B |
|---|---|---|
| K4_line_first_rate | 0/31 = 0.00 | 5/31 = 0.16 |
| K5_third_shot_mix | drive 3 unknown 8 | drop 2 unknown 1 |
| K5 by receivers_at_line true | drive 1 unknown 2 | 0 |
| K5 by receivers_at_line false | drive 1 unknown 2 | drop 2 unknown 1 |
| K7_dinks_per_rally | n 35, median 0.00 | n 35, median 0.00 |
| K18_partner_distance_m | n 4303, median 2.48, pct_time_2_4m 0.79 | n 3342, median 2.62, pct_time_2_4m 0.61 |
| K19_split_rate | 2/39 = 0.05 | 12/46 = 0.26 |
| K24_points_won_on_serve | 3/11 = 0.27 | 0/5 = 0.00 |
| K24_points_won_on_return | 5/5 = 1.00 | 8/11 = 0.73 |
| K24_side_outs | 5 | 8 |

- K7 dinks per rally (match): n 35, median 0.00

## Acceptance at M5's close (the builder's reading; QC decides)

| Criterion | Result | Reading |
|---|---|---|
| AC-4.1 rules | `test_score.py` 82/82 | PASS |
| AC-4.2 / 4.3 / AC-4.7 on the simulator | winner 39 of 42 paired; two-bounce 16/18; finals 1/3; parity 4/4 flagged, 2/12 false; kitchen without ankles 9/9; rally count 42/43 | FAIL, root causes above (to the owner); rally count: Question 55 |
| AC-4.6 simulator recall, shot idx, shot types | as round 2 (`test_m4.py` passes them) | PASS |
| AC-5.1 K1–K21, K24 (K22 / K23 in M6) | implemented; `test_metrics.py` 32 / 32 (the brief says 31) | PASS |
| AC-5.2 schema, num / den, rally ids | the three final `metrics.json` validate against `schemas/metrics.schema.json`; every rate has num / den; every block has `rally_ids` | PASS |
| AC-5.3 K3, K18 on D-SYN | `test_m5.py` passes (K3 .025 s, K18 .009 m since round 1) | PASS |
| AC-4.4 Daytona overlay winner ≥ .85 (carried to M5's close) | 21 / 41 = .512 | not met: carried |
| AC-4.5 / AC-4.6 on D-PUB (carried, never worse) | hits and bounces identical to round 2's (round 1's on the roster clips) | readings unchanged; claimed or carried on QC's own sample at the close |
| AC-5.4 [OWN] | waits for D-OWN | — |

## Final runs, guards, sample

**Final runs**
- Run: `pba reanalyze` at `56d9cae` (`runs/m5r3/final_all.sh loco`), idle PC, one clip after another (38 min). A first
  attempt was discarded: a process of an earlier, stopped run was still writing into the same folders.
- Against round 2's final runs (`runs/m5r2/loco`):
  - hits and bounces identical on all three clips (frame, type, hitter, and `conf`);
  - players byte-identical (the same sha256 on all three);
  - rallies 62 / 52 / 35 → 60 / 52 / 35: Orlando's inferred points 344.83 and 849.32 gone (inferred 2 / 1 / 0 →
    0 / 1 / 0); the decoded rallies' spans, servers and ends equal round 2's; Orlando 827.98 loses its winner; parity
    flags change (Answer 47);
  - finals unchanged (Orlando 3–5, Daytona 6–8, women 20–11); parity violations 21 / 21 / 21 → 24 / 26 / 25 (Answer 47);
  - shots: B's landings, types and shot columns; metrics: B's KPIs.
- They equal the LOCO trial of A + B (`fast_BF`): hits and bounces with their attrs, rallies (review columns aside),
  shots, players and contacts.

**Guards**

| Guard | Result |
|---|---|
| AC-4.1 | 100 % (`test_score.py` 82/82) |
| every test_m4 / AC-4.6 / AC-5 test that passes now | **all but one**: `test_ac_4_2_rally_count_exact` (42 vs 43) passed in round 2 only through a false inferred point (end_change_match 426.12) that A removes; it now fails for the unpaired serve fault 250.50 (Question 55). AC-4.6, AC-5 and the other test_m4 tests pass |
| AC-4.5 / AC-4.6 never worse on D-PUB | hits and bounces identical to round 2's final runs (and so to round 1's on the roster clips): nothing to judge |
| no net dead-time event added on the roster clips | 0 (no event added or removed) |
| `pub_score` Daytona gate; end matched ≥ .878, one per point ≥ .879, winner per point ≥ 21/41 | .878 / .879 / .05 PASS; winner 21/41, server 15/22 |
| dev set | retention 173/216, hitter 163/170, dead 22/81, other false 13/52, true bounces 57/87 (unchanged) |
| players byte-identical | yes |
| budgets (`keys.py`) | OK: outcome 515 / 520, `rules:` 4 / 5, decoder 557 / 560, ball + event 1,750 / 1,750, scorer 160 / 250 |
| women stage ≤ 132 s idle | **81.1 s** (Orlando 140.1, Daytona 145.7; round 2 81.8 / 138.5 / 145.0) |

**Sample:** none drawn. Neither part moves a hit or a bounce on D-PUB (above), so round 2's events stand and round 1's
reading with them; QC draws its own full sample at M5's close (D26, D27).

## Tests, budgets, reviews
- Unit: 562 passed. Acceptance (`-n 6 --dist loadfile`, 35.6 min): 287 passed, 5 failed, 39 skipped
  (`runs/m5r3/acceptance.log`). The failures: AC-4.7's four (rally winner, two-bounce, finals, parity) and
  `test_ac_4_2_rally_count_exact` (Question 55).
- `ruff check .` and `ruff format --check .` clean.
- Diff reviews (the `diff-reviewer` agent, fresh context):
  - A, first: the decoder tests' rules, (d)'s ray bound against AGENTS.md (replaced by the brief's floor point), split
    formations (merged), the fit's convergence (recorded);
  - A, second: a ball at the net read in after a near-side hit (left out), the line-call flag, a `foreign` candidate
    (no longer skipped), docstrings, tests;
  - B: the test switch leaking the fitted speed into the next shot's energy bound (fixed, re-measured), the volley path
    after a missed contact or a known bounce (fixed), the flag on untyped shots, K14's rallies, K24's side-out without a
    call (fixed); "normal typing unchanged" is Question 53.
- Outside both diffs, from B's review, for QC: `events/point.py` tests `team is not None` on a players-table value; on
  pandas 3 a missing team would be NaN (the F-v2-64 pattern). Not changed (a fix could move rallies, outside B);
  whether `players.team` can be null was not checked.
