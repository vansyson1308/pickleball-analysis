# M5 round 2 — evidence (builder, 2026-11-26)

AC-4.7 (A) and the rest of the MVP eight (B), DECISIONS D26. Two code commits, each measured on its own:
- **A** (`a4a84df`): Answer 43's split guard (a4), Answer 44's flight start, Answer 45's identity doubt; a3 measured,
  not shipped.
- **B** (`ed63894`): the SPEC v2.13 shot columns and the KPIs of QC's 8 new fixtures.

How everything was measured:
- Simulator: QC's `analyzed()` on the 8 gated scenes, scored as `tests/acceptance/test_m4.py` does
  (`runs/m5r2/sim_metrics.py`; a null `parity_ok` is counted apart, `null`).
- Each variant was dumped from a frozen snapshot of the code (`runs/m5r2/simrun.sh`), so later edits never reached a
  running measurement.
- D-PUB: `analyze_detections` on the frozen runs (`runs/m5r2/dpub_variant.sh`), LOCO, HEAD's committed models. Then the
  Daytona score probe, the dev set and the event diff against round 1's final runs.
- `before` (`B0`) is HEAD (round 1's build). It reproduces round 1's numbers exactly.

## A — AC-4.7

### Each change on its own, then together (simulator, HEAD's models)

| Variant | rally count | winner: correct of paired (43 true) | shot idx | two-bounce | finals 201 / 202 / 203 | parity injected · false | kitchen no ankles |
|---|---|---|---|---|---|---|---|
| before (`B0`) | 43/43 | 38 of 41 | 1.000 | 15/18 | 1–0 / 9–1 / 10–8 | 4/4 · 2/12 | 8/9 |
| a4, dead-ball clock (`D43`) | 43/43 | 38 of 41 | 1.000 | 15/18 | 11–8 / 9–1 / 10–8 | 4/4 · 2/12 | 9/9 |
| a4, one setup across a broken formation, owners too (`D43b`) | 43/43 | 38 of 41 | 1.000 | 15/18 | 11–8 / 9–1 / 10–8 | 4/4 · **6/12** | 9/9 |
| **a4 shipped** (`D43c`) | 43/43 | 38 of 41 | 1.000 | 15/18 | **11–8** / 9–1 / 10–8 | 4/4 · 2/12 | **9/9** |
| **Answer 44** (`D44`) | 43/43 | **39 of 42** | 1.000 | 15/18 | 1–0 / 9–1 / 10–8 | 4/4 · 2/12 | 8/9 |
| Answer 45, blanking every doubted read (`D45broad`) | **42**/43 | 37 of 41 | 1.000 | 16/18 | 11–9 / 8–0 / 10–9 | 1/4 · 0/12 | 8/9 |
| Answer 45, doubt also stops inference (`D45`) | **42**/43 | 38 of 41 | 1.000 | 16/18 | 12–10 / 9–0 / 10–9 | 1/4 · 1/12 | 8/9 |
| Answer 45 without the parity clause (`D45ns`) | 43/43 | 38 of 41 | 1.000 | 16/18 | 12–10 / 9–0 / 10–9 | 4/4 · 2/12 | 8/9 |
| **Answer 45 shipped** (`D45c`) | 43/43 | 38 of 41 | 1.000 | **16/18** | 12–10 / 9–0 / 10–9 | **1/4 · 1/12** | 8/9 |
| **A = D43c + D44 + D45c** (`AC`; final `AG`, identical) | 43/43 | **39 of 42** | 1.000 | **16/18** | **11–9** / 9–0 / 10–9 | 1/4 · 1/12 | **9/9** |

Held in every row: kitchen with pose 13/15 with 0/124 false; shot types .912 (`end_change_match`; not dumped for
`D45broad`).

### D-PUB, each change on its own (LOCO, HEAD's models; against round 1's final runs)

| Variant | Daytona end matched · one per point | dev retention | dead | other false | hits / bounces changed (O / D / W) | rallies (O / D / W) |
|---|---|---|---|---|---|---|
| before | .878 · .879 | 173/216 | 22/81 | 13/52 | — | 63 / 52 / 35 |
| `D43` | **.854** · .879 | 174/216 | 22/81 | **14/52** | 0 / +2 / 0 | 63 / 51 / 35 |
| `D43b` | .878 · .879 | **171/216** | 22/81 | 13/52 | −5 / 0 / +2 −6 | 59 / 52 / 34 |
| **`D43c`** | .878 · .879 | 173/216 | 22/81 | 13/52 | 0 / 0 / +1 | 61 / 52 / 35 |
| **`D44`** | .878 · .879 | 173/216 | 22/81 | 13/52 | 0 / 0 / 0 | 63 / 52 / 35 |
| `D45` (narrow, stops inference) | .878 · **.848** | 173/216 | 22/81 | 13/52 | 0 / 0 / 0 | 63 / 51 / 35 |
| **`D45c`** | .878 · .879 | 173/216 | 22/81 | 13/52 | 0 / 0 / 0 | 64 / 52 / 35 |
| **A (`AG`)** | .878 · .879 | 173/216 | 22/81 | 13/52 | 0 / 0 / +1 | 62 / 52 / 35 |

The hitter reads 163/170 in every row that keeps every hit and bounce. "Changed" counts hits and bounces (frame, type,
hitter); a changed decoder also moves their posterior `conf` and the `rally_end` rows.

### What ships

**a4 (Answer 43), `point.groups` and `rally_decode.transitions` / `steps_of`**
- The rule:
  - One team's serve zones on one side less than `rally.min_dead_s` apart are one setup: the formation broken by its
    own serve.
  - They share one index for the decoder. Owners (`through_play`) and the scorer's `in_setup` are unchanged.
  - A candidate that comes back into that formation from outside it pays no setup cost while the rally is at its serve
    or its return. From the third shot on, a setup ends the rally as before.
- Why: seed 201's two splits (198.0 s and 234.9 s) came from the serving team standing set again, behind its baseline,
  for the return's bounce. The zones 195.0–197.0 and 198.2–199.8 are team A on side 0, 1.2 s apart.
- Simulator: seed 201 rallies 49 → 47 (= truth); its final 1–0 → 11–8 (truth 11–9). The 9th kitchen fault is found:
  `test_nvz_faults_reported` 9/9, PASS.
- D-PUB:
  - roster-clip hits and bounces are identical;
  - Orlando 63 → 61 rallies. 104.22 and 106.76 s were one point: the frames show B1's serve, the return, B2's fifth
    shot at the kitchen, play going on and the score unchanged at 3–0 (`runs/m5r2/check/or104.png`). The inferred
    point at 160.48 goes with that merge;
  - women +1 hit at 335.74 s, judged true blind (this round's difference audit; round 1's too, `runs/m5r1/judge_diff.json`).
- **Not shipped:**
  - **Dead-ball clock** (`D43`: a setup ends a rally only `rally.min_dead_s` after its last event, or after a bounce).
    Daytona's point at 137.0 merges again, as A17's did: no candidate for 6.7 s (ball detections stop 136.4–140.4 s),
    then a lone hit at 142.64 s.
    That gives end matched .854 and QC's false hit back (other false 14/52).
  - **One index for the owners too** (`D43b`). The anchors no longer reopen a second point in a merged formation, so
    Orlando's 550.95 point is lost (−5 events, retention 171/216). Women also loses a rally (167.83).
  - **A separate resumed-zone mask** (the diff review's suggestion). Entering the resumed zone at shot 3 then pays the
    setup cost. The decoder avoids it by turning A1's third shot at Daytona 655.52 s into a serve, and drops the true
    bounces at 653.70 and 655.14 s.
- **Known limit** (diff review, a constructed case; not seen on the 8 scenes or the 3 clips):
  - a one-shot serve fault whose landing lies in the first zone;
  - then dead-time candidates in a second zone of the same team within 2 s;
  - the next serve is then that setup's second, and is not decoded.

**Answer 44, `rally_decode.flight_starts`**
- The rule:
  - A rally opened without its serve (no server) starts at the ball's first observed flight that leads to its first
    event (detections linked back over gaps ≤ `hits.link_gap_s`).
  - Only after the formation of its point (the last setup since the previous rally; without one it does not move);
    never before the last contact candidate, nor more than `rally.lost_ball_s` before; only when the ball was seen
    within `hits.link_gap_s` of that first event. Drills move none.
  - Flagged `start_from_flight`. The pipeline keeps the decoder's flags: `annotate_identity` rewrites `review_flags`.
- Simulator: end_change_match 159.0 pairs (winner 38 of 41 → 39 of 42).
- Moves are short: 0.17–0.68 s on Orlando, 0.07–1.15 s on Daytona, 0.10–0.97 s on women plus one at the 2 s bound.
  A's commit body says 6 / 15 / 15 starts: that count came from a list cut at 30 entries. Its "events identical" means
  hits and bounces.
- D-PUB: no event changes; 6 / 19 / 18 rally starts move earlier (Orlando / Daytona / women, final runs).
- Round 1's unbounded start moved 47 starts and changed events; the bounds keep every event.

**Answer 45, `outcome.doubts` / `score` / `parity`, `rules.identity_doubt_m: 1.0`**
- The rule:
  - A seen serve's server read is in doubt where its team's two players came within 1.0 m of each other since that
    team's last seen serve.
  - Where the serve sequence infers no missed point, a doubted next serve reads a decoded fault (two-bounce, kitchen,
    out, net, service fault) by its team only, so the fault stands.
  - Parity does not read the doubted team in that rally, nor in its starting-server vote. Flag `identity_doubt`.
- Simulator: two-bounce 15 → 16/18 (109.70, Question 45's case). Parity injected 4/4 → 1/4, false 2/12 → 1/12: the
  parity clause (Question 47).
- D-PUB: no hit or bounce changes; every guard is unchanged. The scores change, checked on the frames and the scoreboard
  (side-out: only the serving team scores; `runs/m5r2/check/or320.png`, `or344.png`, `or765.png`):
  - Orlando, three winners fixed. A decoded fault now stands where HEAD let the next serve overrule it, and the
    scoreboard's B row goes up after each, with B serving:
    - 319.82 (net, 4–2 → 4–3);
    - 764.83 (two-bounce fault, 10–8 → 10–9);
    - 774.36 (double bounce, 10–9 → 10–10).
  - Orlando, one point invented at 344.83. The frames show dead time: the red player retrieves the ball and walks back
    to serve, and the scoreboard holds at 4–3 from 341.7 to 348.5 s. The engine's server numbering drifts.
  - Orlando's final score 3–3 → 3–5 (game 2); parity violations 25 / 29 / 19 → 21 / 21 / 21 (O / D / W).
  - Women (a4, `D43c`): the 320.69 rally gets a winner (A). Women's winner per point 16 → 17 / 36
    (`pub_score.py`); final 19–11 → 20–11.
- **Not shipped:**
  - Blanking every doubted read: the rally count breaks (42/43).
  - Doubt stopping the score's inference of a missed point: Daytona one per point .879 → .848. The overlay shows the
    inferred point at 865 is real.
- The trigger fires on most of the simulator's serves and on a third of D-PUB's rallies: partners pass each other when they
  switch courts after every point their team wins.
  - Simulator (A): 29 of 43 rallies (end_change_match), 11 of 20 (parity_errors).
  - D-PUB (final runs): 20 of 62, 20 of 52, 6 of 35.

### a3 — one-shot serve faults: measured, not shipped

- **Oracle** (`runs/m5r2/oracle_a3.py`, HEAD's decoder; P(play) of the 12 true fault rallies' candidates forced up):
  - as decoded: 2 of 12 pair;
  - the serve's own P(play) ≥ .84: 2; ≥ .95: 6;
  - every candidate of the fault rally (serve and landing) ≥ .95: **11 of 12**.
- **Refits** (LOCO, round 10's transitions in use; seeds 1009 / 1010 are two scenes at 40 % serve errors,
  `tools/sim_corpus.py`):

| Model | corpus | fault rallies' candidates, median P(play) | simulator with HEAD's decoder | simulator with A |
|---|---|---|---|---|
| HEAD | M4 round 2's 8 scenes | .56 | 43/43, 38 of 41, idx 1.000 | 43/43, 39 of 42 |
| R0 | the same 8 scenes, today's candidates | — | **44**/43, 39 of 41, idx **.921** | — |
| R1 | + 2 serve-fault scenes | .52 | **44**/43, 39 of 41, idx **.928** | — |
| R2 | R1, one-shot rallies' candidates ×10 | .79 | 43/43, 37 of 41, seed 201 50 rallies | 43/43, 38 of 42 |
| R3 | ×30 | — | — | **42**/43, 38 of 42 |

- Why none pairs:
  - A one-shot fault ends from the serve state at the start cost S = 2.94.
  - Two candidates at P(play) .79 bring about 2 × 1.3 in log-odds, so staying dead stays cheaper. At .95 they bring
    2 × 2.9: a serve alone at .95 already pairs 6 of 12.
  - Lowering that cost is a decoder-constant decision under Answer 33's guards (Question 48).
- The refreshed corpus alone (R0) breaks the rally count and the shot index (an extra rally at 287.7 s in
  end_change_match). It is today's candidate layer: the a1 rule changed far serves' kinds.
- On D-PUB (LOCO): R1 gives Daytona one per point .848; R0 gives retention 170/216, other false 14/52, hitter 160/167.
- With A, R2 and R3 pair the same 42 rallies but get one winner fewer right (38 of 42).
- The committed scorer models stay. The tools ship for reproduction (`--sim-one-shot-copies`; the model records its
  value only when it is used).
- `tools/sim_corpus.py` now builds the two serve-fault scenes by default, and the trainer reads every scene under
  `--sim-root`. To reproduce the committed models, name the 8 old scenes: a default rebuild and retrain gives R1, which
  breaks the guards above.

### AC-4.7 after A, and the trace of every remaining miss

| Gate | before | A | needed |
|---|---|---|---|
| winner, all 43 paired | 38 of 41 | **39 of 42** | 43 paired, ≥ .95 |
| two-bounce faults | 15/18 | **16/18** | ≥ .90 |
| final scores exact | 0/3 | **1/3** (201: 11–9) | ≥ 90 % |
| parity: injected · false alarms | 4/4 · 2/12 | 1/4 · 1/12 | all · ≤ .10 |
| kitchen faults without ankles | 8/9 | **9/9 PASS** | ≥ .90 |

The traces are in `runs/m5r2/points_trace_AG.log` and `faults_list_AG.log`.
- **Unpaired true rallies (12).**
  - Nine are one-shot serve faults (a3): end_change_match 250.50; full_game_201 4.73, 431.90; full_game_202 111.30,
    134.73; full_game_203 101.17, 417.77; parity_errors 84.33, 218.70.
  - The other three:
    - full_game_201 52.10, a far serve typed floor (decoded from 53.27);
    - full_game_203 258.70, opened at its fifth shot;
    - two_bounce_faults 133.90, a net end decoded from 134.97, more than 1 s late.
- **Wrong winners among the paired:**
  - out or net ends decoded `unknown`, the next serve deciding wrong or nothing: 236.97, 405.70, 538.10; 201: 30.07;
    202: 94.40, 298.97; 203: 300.27; two-bounce scene: 80.70, 194.90;
  - 202 118.37: an out decoded with the other winner;
  - parity_errors: 29.77, 40.60, 53.00 (identity, B1 standing at B2), 249.43 (identity);
  - two-bounce 182.30: an unseen serve, so the volley cannot be told.
- **Two-bounce misses (2):** 46.43 (no candidate for the return's volley) and 183.03 (after an unseen serve the volley
  cannot be told: `unknown`).
- **Finals:** 202 is short by its 2 unpaired serve faults; 203 by 2 serve faults and 258.70 (opened at its fifth
  shot); and both by the wrong winners above.
- **Parity:** the false alarm at 40.63 is score drift (29.77 and an extra service-fault rally at 32.17). Three injected
  errors are not flagged: their serving teams' reads are doubted (142.5 and 154.4 s right, 205.9 s a swap; Question 47).
- **Identity swaps left as the only cause:** parity 53.00 and 249.43 (the decoded server's track stands at the true
  partner). Their score effect is through the winner gate. Listed for the owner's report (Answer 45).

## B — the rest of the MVP eight

**What changed**
- Shot columns (SPEC v2.13 §4.2), `events/shot_types.shot_columns`, after typing:
  - `attack_height`: a speedup's contact above or below the net's height at its x;
  - `popup`: a soft shot (`speed_out` < `shots.popup_max_speed_mps` 10) whose fitted flight, carried forward, stands at
    least `shots.popup_height_m` (1.1 m) over the opponent's side; null when not soft or without a fit;
  - `popup_converted`: the opponent's next shot of a pop-up is a speedup / overhead / drive that won or drew an error;
  - `receivers_at_line`: on shot 3, both opponents within `kitchen.at_line_max_m` of their NVZ line (null unless both
    are seen at the contact; null for a shot without a team).
- KPIs (`metrics/shot_kpis.py`, `kpis.py`, `layout.py`, `schemas/metrics.schema.json`, which now requires every new key):
  - K1: `K1_serve_in_rate` and `K1_server_back_at_return_rate`;
  - K2;
  - K6: dwell per rally, and `pct_at_opp_contact`;
  - K8: count, win rate and `K8_speedup_by_height`;
  - K10: the pop-up rate and `K10_popup_converted_rate`;
  - K11: `K11_error_by_zone` and `K11_error_by_shot_type`;
  - K12 (v2 unforced);
  - K5 `by_receivers_at_line`;
  - K1's depth now reads SPEC v2.13 (the rules' call, a landing on the receiving side).
  - Every rate has numerator and denominator, and every KPI lists its rallies.
- Readings where SPEC leaves a choice: Question 50.

**Simulator**
- `tests/acceptance/test_metrics.py`: 18 → **26/26**.
- `test_m5.py` + `test_m0.py`: 39 passed (schema valid on the simulator).

**D-PUB** (final runs; B changes no event, rally or player: every table equals A's but the four new shot columns)
- K1 reads as in round 1 on all three clips (the same serves have a landing point).
- A moves round 1's KPIs only through the rallies' windows (`runs/m5r1/loco` → `runs/m5r2/loco`, `metrics.json`):
  - K18, in-rally frames with both partners, from Answer 44's earlier starts:
    - Orlando 18053 → 18235 (A) and 16362 → 16507 (B);
    - Daytona 19505 → 20068 and 19245 → 19792;
    - women 4002 → 4303 and 3092 → 3342.
    - Means move by .04 m at most, except women's B (3.392 → 3.482 m).
  - Orlando:
    - K3: A1 n 13 → 12, median 2.07 → 2.54 s; B2 n 24 → 25; B1 `n_never` 15 → 16;
    - K4: den 57 → 56;
    - K11: A1 net 2 → 3, A2 two-bounce 0 → 1;
    - K5: B unknown 15 → 16.
    - K5: B `other` win 0 → 1.
    - The merged point and the doubt's fault ends cause these.
  - Women: K4 den 30 → 31, K19 A 38 → 39, K20 A1 / A2 den +1, B1 K3 `n_never` 5 → 6.
  - K17 (mean speed in rallies) moves for all 12 players with the windows, by up to .022 m/s (Daytona ≤ .015).
  - Daytona: K18 and K17 only.
- Coverage is the limit on real footage, round 3's work (F-v2-58):
  - serve landings: 1 / 5 / 0 per clip;
  - typed shots after the return: 7–11 % (third shots: 13–23 %);
  - K12's incoming shot typed: 19–41 %.
- Pop-ups are told for every soft shot, since a fitted flight gives the speed and the height over the far side.
- `receivers_at_line` is known on 91 / 90 / 64 % of third shots.

#### pirates-orlando-men: 60 decoded rallies, 285 rally shots
- K1 serves with a landing point: 1/54 = 0.02
- K1 serves with a known outcome: 53/54 = 0.98
- K2 returns with a landing point: 1/48 = 0.02
- K3 rallies with a return / with a third shot: 48/60 = 0.80; 46/60 = 0.77
- K5 third shots with a known type: 6/46 = 0.13
- K5 third shots with receivers_at_line: 42/46 = 0.91
- K8 shots after the return with a known type: 17/183 = 0.09
- K10 shots with a fitted speed (soft or not): 84/285 = 0.29
- K10 soft shots with popup told: 45/45 = 1.00
- K11 rallies whose last shot has an outcome: 27/60 = 0.45
- K11 errors with a contact point: 15/23 = 0.65
- K12 shots after the serve whose incoming shot is typed: 95/231 = 0.41
- K4 rallies with both teams' pairs tracked: 56/60 = 0.93
- K18 in-rally frames with both partners: A 18235/20004 = 0.91; B 16507/19994 = 0.83
- K19 opponent contacts with both partners: A 120/134; B 127/151
- K6 / K20 opponent contacts with the player seen: A1 128/134; A2 125/134; B1 142/151; B2 136/151

| KPI | A1 | A2 | B1 | B2 |
|---|---|---|---|---|
| K1_serve_depth_m | n 0 | n 0 | n 0 | n 0 |
| K1_serve_in_rate | 18/18 = 1.00 | 7/8 = 0.88 | 11/11 = 1.00 | 15/17 = 0.88 |
| K1_server_back_at_return_rate | 14/17 = 0.82 | 7/7 = 1.00 | 1/7 = 0.14 | 6/12 = 0.50 |
| K2_return_depth_m | n 1, median 2.19, pct_within_1_5m 0.00 | n 0 | n 0 | n 0 |
| K3_kitchen_arrival_s | n 12, median 2.54, n_never 28.00 | n 4, median 1.93, n_never 28.00 | n 16, median 2.04, n_never 16.00 | n 25, median 1.92, n_never 10.00 |
| K6_transition_dwell_s | n 58, median 1.42, pct_at_opp_contact 0.40 | n 60, median 1.78, pct_at_opp_contact 0.55 | n 59, median 0.67, pct_at_opp_contact 0.33 | n 59, median 0.77, pct_at_opp_contact 0.22 |
| K8_speedup_count | 0 | 0 | 0 | 0 |
| K8_speedup_win_rate | 0/0 | 0/0 | 0/0 | 0/0 |
| K8_speedup_by_height | 0 | 0 | 0 | 0 |
| K10_popup_rate | 1/3 = 0.33 | 3/6 = 0.50 | 8/17 = 0.47 | 6/19 = 0.32 |
| K10_popup_converted_rate | 0/1 = 0.00 | 1/3 = 0.33 | 0/8 = 0.00 | 0/6 = 0.00 |
| K11_error_counts | net 3 two_bounce 1 nvz 1 | net 1 out 3 two_bounce 1 nvz 1 | net 4 out 1 nvz 1 | net 2 out 3 two_bounce 1 |
| K11_error_by_zone | 0 | line 1 transition 1 baseline 3 | line 3 transition 1 baseline 1 | line 3 transition 1 baseline 1 |
| K11_error_by_shot_type | return 1 unknown 4 | return 1 reset 1 unknown 4 | drop 1 unknown 5 | serve 2 return 2 unknown 2 |
| K12_unforced_error_rate | 2/65 = 0.03 | 3/60 = 0.05 | 1/53 = 0.02 | 1/53 = 0.02 |
| K20_set_at_contact_rate | 67/128 = 0.52 | 50/125 = 0.40 | 73/142 = 0.51 | 64/136 = 0.47 |
| K15_distance_m | 639.2 | 725.3 | 658.6 | 861.6 |

| team KPI | A | B |
|---|---|---|
| K4_line_first_rate | 9/56 = 0.16 | 12/56 = 0.21 |
| K5_third_shot_mix | drop 1 drive 1 unknown 24 | drop 2 drive 1 other 1 unknown 16 |
| K5 by receivers_at_line true | unknown 2 | 0 |
| K5 by receivers_at_line false | drop 1 drive 1 unknown 18 | drop 2 drive 1 other 1 unknown 16 |
| K18_partner_distance_m | n 18235, median 2.64, pct_time_2_4m 0.69 | n 16507, median 2.52, pct_time_2_4m 0.63 |
| K19_split_rate | 17/120 = 0.14 | 27/127 = 0.21 |

#### pirates-daytona: 51 decoded rallies, 310 rally shots
- K1 serves with a landing point: 5/32 = 0.16
- K1 serves with a known outcome: 32/32 = 1.00
- K2 returns with a landing point: 3/34 = 0.09
- K3 rallies with a return / with a third shot: 34/51 = 0.67; 40/51 = 0.78
- K5 third shots with a known type: 9/40 = 0.23
- K5 third shots with receivers_at_line: 36/40 = 0.90
- K8 shots after the return with a known type: 26/244 = 0.11
- K10 shots with a fitted speed (soft or not): 124/310 = 0.40
- K10 soft shots with popup told: 75/75 = 1.00
- K11 rallies whose last shot has an outcome: 31/51 = 0.61
- K11 errors with a contact point: 9/16 = 0.56
- K12 shots after the serve whose incoming shot is typed: 73/278 = 0.26
- K4 rallies with both teams' pairs tracked: 50/51 = 0.98
- K18 in-rally frames with both partners: A 20068/21665 = 0.93; B 19792/21569 = 0.92
- K19 opponent contacts with both partners: A 141/148; B 147/162
- K6 / K20 opponent contacts with the player seen: A1 144/148; A2 145/148; B1 155/162; B2 154/162

| KPI | A1 | A2 | B1 | B2 |
|---|---|---|---|---|
| K1_serve_depth_m | n 0 | n 0 | n 1, median 0.19, pct_within_1_5m 1.00 | n 4, median 1.43, pct_within_1_5m 0.75 |
| K1_serve_in_rate | 7/7 = 1.00 | 7/8 = 0.88 | 4/5 = 0.80 | 12/12 = 1.00 |
| K1_server_back_at_return_rate | 4/5 = 0.80 | 5/5 = 1.00 | 4/4 = 1.00 | 9/9 = 1.00 |
| K2_return_depth_m | n 1, median 1.87, pct_within_1_5m 0.00 | n 0 | n 0 | n 0 |
| K3_kitchen_arrival_s | n 14, median 1.90, n_never 13.00 | n 17, median 2.07, n_never 15.00 | n 14, median 2.19, n_never 11.00 | n 12, median 2.98, n_never 14.00 |
| K6_transition_dwell_s | n 51, median 1.60, pct_at_opp_contact 0.26 | n 51, median 1.22, pct_at_opp_contact 0.28 | n 50, median 0.75, pct_at_opp_contact 0.25 | n 50, median 0.91, pct_at_opp_contact 0.47 |
| K8_speedup_count | 0 | 0 | 0 | 0 |
| K8_speedup_win_rate | 0/0 | 0/0 | 0/0 | 0/0 |
| K8_speedup_by_height | 0 | 0 | 0 | 0 |
| K10_popup_rate | 14/20 = 0.70 | 6/17 = 0.35 | 8/19 = 0.42 | 11/19 = 0.58 |
| K10_popup_converted_rate | 0/14 = 0.00 | 0/6 = 0.00 | 0/8 = 0.00 | 0/11 = 0.00 |
| K11_error_counts | net 3 out 3 nvz 1 | net 3 out 2 | out 2 | net 1 out 1 |
| K11_error_by_zone | line 3 | line 3 baseline 1 | 0 | line 1 baseline 1 |
| K11_error_by_shot_type | unknown 7 | serve 1 return 1 unknown 3 | serve 1 unknown 1 | return 1 unknown 1 |
| K12_unforced_error_rate | 0/83 = 0.00 | 1/64 = 0.02 | 0/66 = 0.00 | 0/65 = 0.00 |
| K20_set_at_contact_rate | 71/144 = 0.49 | 73/145 = 0.50 | 73/155 = 0.47 | 87/154 = 0.56 |
| K15_distance_m | 654.2 | 677.5 | 774.6 | 662.8 |

| team KPI | A | B |
|---|---|---|
| K4_line_first_rate | 16/50 = 0.32 | 7/50 = 0.14 |
| K5_third_shot_mix | drop 1 drive 3 unknown 16 | drop 1 drive 3 other 1 unknown 14 |
| K5 by receivers_at_line true | unknown 1 | 0 |
| K5 by receivers_at_line false | drop 1 drive 2 unknown 13 | drop 1 drive 3 other 1 unknown 14 |
| K18_partner_distance_m | n 20068, median 2.68, pct_time_2_4m 0.71 | n 19792, median 2.49, pct_time_2_4m 0.69 |
| K19_split_rate | 17/141 = 0.12 | 16/147 = 0.11 |

#### pirates-women: 35 decoded rallies, 105 rally shots
- K1 serves with a landing point: 0/16 = 0.00
- K1 serves with a known outcome: 14/16 = 0.88
- K2 returns with a landing point: 0/19 = 0.00
- K3 rallies with a return / with a third shot: 19/35 = 0.54; 14/35 = 0.40
- K5 third shots with a known type: 2/14 = 0.14
- K5 third shots with receivers_at_line: 9/14 = 0.64
- K8 shots after the return with a known type: 5/70 = 0.07
- K10 shots with a fitted speed (soft or not): 23/105 = 0.22
- K10 soft shots with popup told: 13/13 = 1.00
- K11 rallies whose last shot has an outcome: 12/35 = 0.34
- K11 errors with a contact point: 4/7 = 0.57
- K12 shots after the serve whose incoming shot is typed: 17/89 = 0.19
- K4 rallies with both teams' pairs tracked: 31/35 = 0.89
- K18 in-rally frames with both partners: A 4303/4585 = 0.94; B 3342/4464 = 0.75
- K19 opponent contacts with both partners: A 39/40; B 46/65
- K6 / K20 opponent contacts with the player seen: A1 39/40; A2 40/40; B1 56/65; B2 54/65

| KPI | A1 | A2 | B1 | B2 |
|---|---|---|---|---|
| K1_serve_depth_m | n 0 | n 0 | n 0 | n 0 |
| K1_serve_in_rate | 3/3 = 1.00 | 3/8 = 0.38 | 2/3 = 0.67 | 2/2 = 1.00 |
| K1_server_back_at_return_rate | 2/2 = 1.00 | 2/2 = 1.00 | 0/1 = 0.00 | 1/1 = 1.00 |
| K2_return_depth_m | n 0 | n 0 | n 0 | n 0 |
| K3_kitchen_arrival_s | n 3, median 1.07, n_never 9.00 | n 2, median 6.41, n_never 14.00 | n 3, median 2.07, n_never 6.00 | n 3, median 1.33, n_never 6.00 |
| K6_transition_dwell_s | n 34, median 0.90, pct_at_opp_contact 0.46 | n 35, median 0.17, pct_at_opp_contact 0.45 | n 34, median 0.00, pct_at_opp_contact 0.07 | n 33, median 0.00, pct_at_opp_contact 0.19 |
| K8_speedup_count | 0 | 0 | 0 | 0 |
| K8_speedup_win_rate | 0/0 | 0/0 | 0/0 | 0/0 |
| K8_speedup_by_height | 0 | 0 | 0 | 0 |
| K10_popup_rate | 1/2 = 0.50 | 2/3 = 0.67 | 3/3 = 1.00 | 2/5 = 0.40 |
| K10_popup_converted_rate | 0/1 = 0.00 | 0/2 = 0.00 | 0/3 = 0.00 | 0/2 = 0.00 |
| K11_error_counts | out 1 | out 3 | out 1 | net 1 out 1 |
| K11_error_by_zone | 0 | baseline 2 | transition 1 | line 1 |
| K11_error_by_shot_type | unknown 1 | serve 3 | serve 1 | unknown 2 |
| K12_unforced_error_rate | 0/21 = 0.00 | 0/33 = 0.00 | 0/13 = 0.00 | 0/22 = 0.00 |
| K20_set_at_contact_rate | 13/39 = 0.33 | 21/40 = 0.53 | 36/56 = 0.64 | 25/54 = 0.46 |
| K15_distance_m | 559.9 | 659.2 | 617.6 | 580.3 |

| team KPI | A | B |
|---|---|---|
| K4_line_first_rate | 0/31 = 0.00 | 5/31 = 0.16 |
| K5_third_shot_mix | drive 1 unknown 10 | drop 1 unknown 2 |
| K5 by receivers_at_line true | unknown 3 | 0 |
| K5 by receivers_at_line false | drive 1 unknown 2 | drop 1 unknown 2 |
| K18_partner_distance_m | n 4303, median 2.48, pct_time_2_4m 0.79 | n 3342, median 2.62, pct_time_2_4m 0.61 |
| K19_split_rate | 2/39 = 0.05 | 12/46 = 0.26 |


## Final runs, guards, sample

**Final runs**
- Run: `pba reanalyze` at `ed63894` (`runs/m5r2/final_all.sh loco`), idle PC, one clip after another (40 min).
- Events, rallies, contacts, players and ball equal the trial runs of A (`fast_AG`). Shots equal them too, apart from
  B's four new columns.
- Against round 1's final runs:
  - roster-clip hits and bounces are identical (frame, type, hitter). A's decoder moves their posterior `conf` by more
    than 1e-6 on 22 / 27 / 11 of them (O / D / W; by up to .25). Orlando has one `rally_end` fewer, and women's 333.4
    `rally_end` moves to 335.74;
  - women +1 hit (335.74 s);
  - rallies 62 / 52 / 35 (Orlando's merged point, its inferred point at 160.48 gone, an inferred point at 344.83 added);
  - players are byte-identical (the same sha256 as round 1, on all three).
- Rally flags: `start_from_flight` 6 / 19 / 18, `identity_doubt` 20 / 20 / 6, `inferred` 2 / 1 / 0.

**Guards**

| Guard | Result |
|---|---|
| AC-4.1 | 100 % (`test_score.py` 82/82) |
| every test_m4 / AC-4.6 / AC-5 test that passes now | all still pass; the only failures are four AC-4.7 gates that failed before (kitchen without ankles now passes) |
| AC-4.5 / AC-4.6 never worse on D-PUB | Not worse on every reading of the fresh sample (below). Paired: every sampled false, dead or missed contact is round 1's build's too |
| no net dead-time event added on the roster clips | 0 (no event added) |
| `pub_score` Daytona gate; Answer 43's readings | .878 / .879 / .05 PASS; winner 21/41, server 15/22 (unchanged) |
| dev set | retention 173/216, hitter 163/170, dead 22/81, other false 13/52, true bounces 57/87 (unchanged) |
| players byte-identical | yes |
| budgets | `keys.py` OK |
| women stage ≤ 132 s idle | **81.8 s** (Orlando 138.5, Daytona 145.0; round 1 78.3 / 124.2 / 135.8) |

**Own sample** (`docs/M5_ROUND2_AUDIT.jsonl`; QC_PROTOCOL 3d)
- A moves events: one women hit, and the posterior `conf` of others. So a fresh full sample was drawn on the final LOCO
  runs (`ed63894`), with round 1's protocol:
  - fresh seeds 20261611 / 12 / 13 (precision) and 20261621 / 22 / 23 (windows);
  - only ±15 frames of QC audit events excluded;
  - precision: 60 hits + 20 bounces per roster clip, 30 + 10 for women;
  - windows: up to 30 inside and 10 outside per roster clip. Orlando has 25 inside and Daytona 15: no more spaced
    inside windows remain.
- Judging: eight blind, image-only judges with round 1's brief (`runs/m5r2/judge_brief.md`). 260 rows, sha256
  `4e336fe7…`.
- Two judges briefly saw, in the shared browser pane, a precision sheet of the other clip, never their own items.

| | Orlando | Daytona | women |
|---|---|---|---|
| hits true / false / dead / unclear | 56 / 2 / 2 / 0 | 54 / 3 / 2 / 1 | 15 / 9 / 5 / 1 |
| in-play hit precision | .966 [.883, .990] | .948 [.857, .982] | .625 [.427, .789] |
| hits, dead time false (AC-4.5) | .933 [.841, .974] | .916 [.817, .963] | .516 |
| bounces true / false / dead / unclear | 19 / 0 / 1 / 0 | 16 / 1 / 2 / 1 | 4 / 1 / 5 / 0 |
| in-play bounce precision | 1.000 [.831, 1.000] | .945 [.734, .991] | .838 |
| bounces, dead time false (AC-4.5) | .952 [.766, .992] | .852 [.634, .950] | .440 |
| hitter | 54 / 56 = .964 [.879, .990] | 47 / 53 = .888 [.775, .948] | 14 / 15 |
| recall, pooled windows | 46 / 61 = .754 [.633, .845] | 27 / 38 = .711 [.552, .830] | — |

**Never worse** (baselines are ACCEPTANCE's: AC-4.6 against M3 round 10, AC-4.5 against the M3 close; a reading is worse
only when its 95 % upper bound falls below the baseline):
- Orlando:
  - in-play hits .966 (upper .990 against .986), bounces 1.000;
  - dead time false: hits .933 (upper .974 against .965), bounces .952 (against .952; round 1 read .708, its one
    breach);
  - recall .754 (upper .845 against .766).
- Daytona:
  - in-play hits .948 (against .858), bounces .945 (upper .991 against .900);
  - dead time false: hits .916 (against .818), bounces .852 (against .849);
  - recall .711 (upper .830 against .778);
  - hitter .888 (against .887).
- Paired first (`runs/m5r2/paired_r1.log`, against round 1's final runs):
  - every sampled false or dead event is emitted by round 1's build too (Orlando 5, Daytona 8, women 20);
  - round 1 found none of the 26 missed contacts either;
  - the 9 hitter errors and OR52W07's false emission are round 1's at the same frame and player (the docs review's
    check).
- Orlando's outside window OR52W34 is live play at 10–10 (3 missed contacts), so the pooled recall counts it.
- **Women** (reported): 9 false hits, 5 dead.
  - Three false hits lock onto a neighbouring court's ball (WO52P011, P017, P027).
  - Five are rings on the ball in flight after a contact (three about a third of a second after it).
  - One sits on a player's face about 5 frames before her contact.
  - All are emitted by round 1's build.
- The added women hit (335.74 s) was also judged alone, blind (`runs/m5r2/diffaudit/pirates-women/add/verdicts.json`):
  true, in play; hitter unclear, as its id label is cut off at the tile's edge.

## Tests, budgets, reviews
- Unit: 552 passed (534 + 18; `runs/m5r2/unit.log`); `ruff check` and `ruff format --check` clean.
- Acceptance: 282 passed, 4 failed, 39 skipped (`-n 6 --dist loadfile`, 34 min). The failures are AC-4.7's rally winner, two-bounce faults, final scores and parity; round 1 was 273 / 5 / 39.
- Budgets (`keys.py`, OK):
  - ball + event 1,744 / 1,750;
  - decoder 555 / 560;
  - outcome 450 / 450;
  - rules keys 4 / 4.
- **Reviews** (diff-reviewer):
  - **A:**
    - HIGH (one index across a broken formation also blocks a second serve there): measured against the suggested
      mask; the mask lost two Daytona bounces, so the index stays (known limit above).
    - MEDIUM, fixed: the flight start's first link to its event, drills, and an empty detection set.
    - LOW, fixed: a no-op line; the trainer writes its new keys only when used.
    - LOW, Question 49: a held ball chains back.
  - **B:**
    - MEDIUM, fixed: `K8_speedup_by_height` rally ids; the schema requires the new keys.
    - Readings → Question 50: pop-ups on serve and return; the third meaning of "at the line"; the speed-up win rate
      per shot.
    - LOW, fixed: two dead K12 keys removed; a shot without a team gets nulls; tests for K5's split and the columns'
      edge cases.
  - **Docs:**
    - HIGH 1, fixed: the roster clips' hits and bounces are identical to round 1, but their events are not
      byte-identical (`conf`, `rally_end`).
    - HIGH 2, fixed: A moves events, so the fresh full sample was drawn (above).
    - MEDIUM, fixed:
      - the doubt counts are now the shipped build's;
      - the oracle's numbers;
      - R0's D-PUB result;
      - the women hit's round-1 source;
      - Orlando's score under doubt checked on the frames (319.82 right, 344.83 invented);
      - the round-1 KPIs' before / after;
      - the flight moves' sizes;
      - the corpus default.
    - LOW, fixed: wording and sources; `runs/m5r2/unit.log` and `parity_trace_AG.log` saved.
