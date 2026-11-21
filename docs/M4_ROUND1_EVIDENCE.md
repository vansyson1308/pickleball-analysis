# M4 round 1 — evidence (builder, 2026-11-21)

**Two parts, both with short gates.**
- **Part A** (`2287211`): the decoder's transition constants and an in-play prior correction can be fitted by maximum
  likelihood on the verified corpus, stored in the scorer's model file with the configuration they were fitted under.
  No fitted variant meets every never-worse guard, so the committed models keep round 10's constants in use. The
  choice is QC's (Question 33).
- **Part B** (`09a68dc`): a new outcome stage gives every decoded rally its end reason and winner, reconciled with the
  next serve, and the match its score with parity flags. It is right where the rallies are (unit tests). The D-SYN
  gates stay short because the decoder misses or late-starts rallies on the simulator, and every later score and parity
  follows a missed rally.
- `16f636a`: drills (`--no-score`) get no score, a regression the second review found.
- **On D-PUB the gates barely move.** Part A's refit heads shift a few paired numbers by one item:
  - dev retention per clip: Orlando 70 → 69/92, Daytona 92 → 93/105;
  - true bounces 53 → 54/87, hitter 161 → 160/168;
  - women's referee: one per point .600 → .543, crossings .727 → .750.

## Summary of the gates

| Gate | Gate value | Before (`03681c1`) | After A (`2287211`) | After A + B | Status |
|---|---|---|---|---|---|
| AC-4.6 retention (dev, LOCO) | ≥ .95, never < .797 | 172/216 = .796 (a) | .796 | .796 | short (as round 10) |
| AC-4.5 dead-time contacts (dev) | ≤ 5, never > 22/81 | 22/81 | 22/81 | 22/81 | short (as round 10) |
| other false (dev) | — | 13/52 | 13/52 | 13/52 | — |
| `pub_score` Daytona end / one per point / dead after | ≥ .85 / .80 / ≤ .10 | .902 / .818 / .02 | same | .902 / .818 / .02 | PASS |
| crossings O / D / W | — | .946 / .881 / .727 | .946 / .881 / .750 | .946 / .881 / .750 | — |
| AC-4.6 sim hit recall clean / weak | ≥ .92 / .80, never < .901 / .765 | .901 / .765 | .887 / .761 | .894 / .761 | **short and worse on both** (b) |
| AC-4.2 rally count (end_change_match) | exact | 41 / 43 | — | 42 / 43 | FAIL |
| AC-4.2 rally winner | ≥ .95 | 24 / 43 (c) | — | 33 / 43 = .767 | FAIL |
| AC-4.2 shot idx | ≥ .95 (on ≥ 90 % of shots paired) | .807 (264 paired) | — | .885 (262 paired) | FAIL: now at its pairing check (263.7 needed) |
| AC-4.2 shot type (macro) | ≥ .85 (may stay short) | 0.0 | — | .222 (serve, return 1.0) | short, allowed |
| AC-4.2 two-bounce faults | ≥ .90 | 0 / 18 | — | 7 / 18 (10 fault shots decoded) | FAIL |
| AC-4.3 final score, 3 full games | ≥ 90 % exact | none | — | 10–8, 8–1, 9–8 vs 11–9, 11–1, 11–9 | FAIL |
| AC-4.3 parity: injected flagged / false alarms | all / ≤ .10 | 0 / 4, 0 / 12 | — | 4 / 4, 2 / 12 = .17 | FAIL (false alarms) |
| NVZ faults reported | ≥ .90 | 8 / 9 (all shots `unknown`) | — | 7 / 9 | FAIL (d) |
| AC-4.1 `test_score.py` | 100 % | 82 / 82 | | 82 / 82 | PASS |
| Stage runtime (final run, idle PC) O / D / W | women ≤ 132 s | (round 10 idle women 70–74 s) | | 119.2 / 129.3 / 73.5 s | PASS |
| Own sample: in-play hit precision O / D | ≥ .85, never < .986 / .858 | .986 / .858 (r10 sample) | | .917 / .933 | PASS; Orlando "worse" by the rule (e) |
| Own sample: in-play bounce precision O / D | ≥ .90, never < 1.000 / .900 | 1.000 / .900 | | 1.000 / .850 | Daytona short, not worse (e) |
| Own sample: hitter O / D | ≥ .90 | .985 / .887 | | .964 / .928 | PASS (Daytona was short) |
| Own sample: recall windows O / D | ≥ .85 | .766 / .778 | | .831 / .812 | short, better |
| AC-4.5 sample: hits / bounces dead time false O / D | ≥ .85 / .90, never worse | .965 / .818, .952 / .849 | | .917 / .933, .950 / .802 | **Orlando hits worse by the 3d rule**; Daytona bounces short (e) |

(a) Round 10's own decode, re-scored with QC's corrected audits (Question 30): 172/216, not 173/217.
(b) **The simulator recall drop is the refit heads, not the code.** Part A's code run with round 10's own heads
(`runs/m4r1/ac46_A_r10heads.log`) gives .901 / .765 exactly. With the heads refit on the id-keyed corpus (Question 30 b:
3 items relabelled, 2 back) it gives .887 / .761 (`ac46_A.log`), and Part B's serve rule brings it to .894 / .761.
- Against ACCEPTANCE's .901 / .765 both are worse on this fixed, paired set: weak 224 → 223 of 293.
- Clean is also below `test_m3.py`'s floor .90, so that test fails.
- The breach comes from the corpus fix QC required, on data outside the scorer's domain (Question 34).
(c) My script, `runs/m4r1/sim_m4.py`, counts correct winners over the 38 paired rallies. QC's preview said 38 / 43,
the number of pairs.
(e) "Never worse" (QC_PROTOCOL 3d): a sample estimate is worse only when its 95 % Wilson upper bound falls below the
earlier point estimate.
- Orlando's in-play hit precision .917 has upper bound .964 < .986, and its hits with dead time false .917
  [.819, .964] < .965. Both read worse by the rule.
- Daytona's bounces .850 [.632, .949] and .802 [.585, .921] are not worse than .900 / .849.
- The two samples are different draws judged by different judges. Orlando's events moved little (paired dev retention
  70 → 69/92, crossings identical), so the reading is not only judging.
- Three of Orlando's five false hits share one pattern: a near-team ball into the net tape credited to the far player
  behind it (OR41P052, P064, P079). The other two are balls in free flight past a paddle (P050, P037).
(d) 8 of the 9 NVZ faults have decoded shots. 7 are `fault_nvz`. The eighth is `fault_two_bounce`: its index was
miscounted (contacts missed in a pair), so it looked like shot 2–3. Before, every shot was `unknown`, which the test
also accepts.

## Part A — the decoder learns its transitions (Questions 28, 29, 30, 32; F-v2-49)

**Hypothesis.** F-v2-49: the decoder's transition costs were sized for the hand-tuned emissions; fitted by maximum
likelihood on the verified corpus, leave one clip out, they keep the lost true contacts without dead time.

**What changed (`pickleball_analysis/events/rally_decode.py`, `scorer.py`; `tools/train_contact_scorer.py`,
`tools/fit_transitions.py`).**
- A transition's cost is now a vector of three learned constants: a contact missed in between (`miss`), a rally start
  (`start`), an unexplained rally end (`end`). `transitions()` lists every (prev, label, next) way with its clock share
  and cost coefficients, and `weights()` evaluates them at the constants and the candidate's emission costs. The
  likeliest way fills each cell, the first among equals.
- Round 10's structure is kept: the relaxed-players cue still costs one missed-contact unit to go on, and a setup
  costs one start. Only the unexplained end is a constant of its own.
- **Refactor check.** At round 10's constants (start = log-odds of `hits.min_contact_conf` = 2.944, miss = end = 1.472)
  and with round 10's models, the three frozen D-PUB candidate sets decode bit-identically to round 10's LOCO runs:
  events, confidences and rallies. On the simulator, the same code with round 10's heads reproduces AC-4.6 exactly.
- The model file holds `transitions` (miss, start, end, prior), `config` and `transitions_fit`. `config` is the 8
  configuration values the features and the decoder read (`scorer.CONFIG`); a unit test runs the features and the
  decoder through a recording config and checks the set. `scorer.load` refuses a model fitted under another
  configuration or without the constants.
- `costs_from` adds the prior correction to the in-play log-odds.
- QC's re-judgements key builder items by id, never by clip and frame (Question 30 b). Rounds 7–8 name an item by
  round plus key, later rounds by its id; all 64 map exactly. In the corpus 3 items change label and 2 come back:
  before, an `unclear` re-judgement of another round's item at the same frame dropped them.

**The fit.**
- The likelihood is the corpus's under the decoder: log Z(labels) − log Z, both forward-backward over the expanded
  states of the whole clip.
- A labelled candidate's type and in-play label admit some (label, next state) cells. A type the candidate cannot take
  keeps only its in-play label.
- A label may be wrong with probability eps, fitted with the rest and not used by the product.
- Emissions come from heads of the chosen sizes that did not see the candidate's 120-s block: five folds over all
  candidates' blocks, seed + 1.
- The gradient is analytic, E[φ | labels] − E[φ]. It matches finite differences to 3–4 significant digits on Daytona
  (`runs/m4r1/gradcheck.log`) and in a unit test on a synthetic clip.
- L-BFGS-B starts from round 10's constants, bounds 0–12 for the costs and ±10 for the prior.

**Variants, LOCO, dev set with QC's corrected audits.** The numbers were seen before the next variant was chosen.

| Variant | Fitted (D model / O model) | Retention | Dead-time contacts | Other false | Daytona pub_score end / one per point / dead after |
|---|---|---|---|---|---|
| Round 10 (constants as round 10) | — | 172/216 = .796 | 22/81 | 13/52 | .902 / .818 / .02 |
| A1: 3 + prior, relaxed cue on `end` | e .33/.30, prior +.39/+.58 | 179 = .829 | 27 | 17 | .878 / .848 / .20 |
| A3: 3 + prior (round 10's structure) | m 1.28/1.08, s 1.57/2.86, e 0/0, prior +.48/+.68 | 177 = .819 | 26 | 14 | .854 / .788 / .24 |
| A4: 3, prior 0 | m .90/.52, s 1.49/1.09, e 0/0 | 174 = .806 | 22 | 13 | .854 / .727 / .10 |
| A5: one scale u (s = u, m = e = u/2), prior 0 | u 1.66/1.06 | 174 = .806 | 23 | 13 | .854 / .788 / .10 |
| A6: one scale + prior | u 2.20/1.99, prior +.39/+.52 | 178 = .824 | 28 | 15 | .854 / .818 / .22 |

- A1 tied the relaxed-players cue to `end`, a change I made without measuring. A3 restores round 10's structure, and
  its likelihood is higher on both clips (−162.8 vs −164.5 on Daytona, −228.6 vs −230.3 on Orlando).
- **Per event (A3 against round 10):**
  - 12 true events are newly emitted and 2 lost.
  - 4 dead-time items are newly emitted, at rally ends.
  - On Daytona the referee lists the cause: points merged across the gap between them. 127.6–144.5 s is two points,
    and tails gain low-confidence events, e.g. 50.1 s hit 0.45 and 52.2 s bounce 0.58.
  - With the prior at +0.68, every unlabelled candidate in a dead gap leans in play. Over a dozen candidates that
    outweighs the lost-ball cost.
  - Without the prior (A4), rallies split inside points: the fitted start costs about 1.1–1.5, against 2.94.
- **Why the likelihood allows this.** The corpus labels candidates, not where a rally begins and ends. Splitting a point
  in two live rallies, or merging two across an unlabelled gap, costs the labels almost nothing.
  - In the free fits (A3, A4) `end` goes to its bound 0. A1 fits .33 / .30, and the scale variants tie it to u/2. The
    fitted prior is positive, not the negative selection correction Question 32 expected.
  - A4 (prior at 0) meets both dev guards (174/216, 22/81, 13/52). It fails only the Daytona referee's one rally per
    point (.727 < .80).
  - The corpus's selection is on the observed evidence (earlier decoders' outputs, windows placed by decoded rallies),
    so it is ignorable for P(label | evidence). It still leaves the gaps between points almost unlabelled.

**Decision (Question 33).** No variant meets every guard: retention never below .797, dead-time contacts never above
22/81, and the Daytona referee holding. Which guard to give up is QC's decision.
- The shipped models record the fit (`transitions_fit`: fitted values, log-likelihood, label noise). They keep round 10's
  constants in use (`--transitions round10`).
- With the refit heads (id keying) the pooled dev set stays at 172/216, 22/81, 13/52 and the Daytona referee at
  .902 / .818 / .02.
- Paired numbers moved by one item: Orlando 70 → 69/92, Daytona 92 → 93/105, true bounces 53 → 54, hitter 161 → 160.
  Women's one per point went .600 → .543.
- The simulator hit recall moved .901 / .765 → .887 / .761 (footnote b).

## Part B — the point's outcome and the score (AC-4.1–4.3, SPEC 5.7)

**Hypothesis.** The decoder's events and the court geometry give each rally's end, its winner, the serve rotation and
the score with parity flags. Reconciling each winner with the next serve keeps the score in step where an end is not
seen.

**What changed.**
- `pickleball_analysis/events/outcome.py`, new, runs after the decoder (`pipeline.py`):
  - **Shot index:** hits in order, plus one where the same half hits twice (an opponent's contact missed in between).
    The first hit keeps the decoder's shot number.
  - **Volley:** the ball came in one fitted flight (`speed_in_mps`), with no bounce in the court on the hitter's half
    and no floor candidate there. Without the fitted flight, or with a candidate the decoder did not keep, it is doubt:
    `unknown`, never a fault (RULES_DIGEST §5).
  - **Faults, in order:**
    - a service fault: the serve's first bounce clearly outside the diagonal service court beyond the NVZ line; the half
      is not judged for a server within `rally.serve_line_m` of the centre;
    - two-bounce: the return or third shot volleyed;
    - kitchen volley: the feet more than `rules.nvz_clear_margin_m` inside the NVZ within the new `rules.nvz_momentum_s`
      (0.7 s, SPEC 5.7); within the margin, `unknown`.
  - **End of play:** the first bounce after the last hit out (an uncertain call scores in and is flagged
    `uncertain_line_call`) or on the hitter's own half (net) loses the point; a second bounce wins it; one bounce in
    with nothing after wins it with reason unknown.
  - **Score:** `ScoreEngine` per game.
    - The next serve reconciles each winner: the first end the next serve does not contradict is taken; otherwise the
      winner it shows.
    - Every inference is flagged `score_mismatch`, with its reason in `metrics.score.progression[].notes`.
    - First server: the given one with a roster, else the first serve; a later game's first server is per 21.F.
  - **Parity:** each team's court is read from its player in the rally. The server's own court; the receiver is the
    player who returns, in the server's court name. The starting server is the majority over the game.
  - `metrics["score"]` = final, games, progression, parity violations.
- **`rally_decode.point_anchors`, 2 lines:** the decoder's own serve opens the point when its ball crossed and landed
  deep. The rule acts only where the old confirmation would have moved the start.
  - Before, on the simulator, a later deep third shot of the serving team in the still-held formation replaced the serve
    whenever a ball-in-hand candidate came just before the serve and the return was weak. Example: `end_change_match(31)`
    18.40 s to 21.93 s.
  - D-PUB is unchanged: the three clips decode identically with and without it.
- `tools/replay_stage.py` chains the outcome stage too.

**Tests:** `tests/unit/test_outcome.py`, 10 cases:
- a clean rally;
- a two-bounce fault, and doubt from a floor candidate;
- a missing incoming flight gives `unknown`;
- a kitchen volley and the at-line `unknown`;
- service faults: the diagonal, and the centre-line tolerance with a flagged line call;
- missed-contact indexing;
- next-serve reconciliation;
- a parity error;
- a game won and the next one started.

`test_rally_decode.py` gains the serve-keep rule's test, which fails without the rule.

## Part B on the simulator, per cause (dev seeds, never the gated ones)
I developed Part B on dev seeds only: `end_change_match(31)`, `two_bounce_faults(61)`, `full_game(301)`,
`parity_errors(51)`, `nvz_faults(71)` (`runs/m4r1/score_dev.py`). The gated seeds were measured, not iterated on.
- **Rallies the decoder does not open at their serve.**
  - The serving team stays back until the third shot, so its setup zone still holds. `point_anchors` then replaced
    the decoder's own serve with that third shot whenever a ball-in-hand candidate came 0.2 s before the serve, which
    happens at every simulated serve.
  - Fixed by the 2-line rule. `end_change_match(31)` rallies starting within 1 s: 38 → 40 of 46
    (`runs/m4r1/score_dev_ecm31.log`).
- **One-shot serve faults, missed whole.** A serve into the net: the scorer gives the serve P(play) .30–.35 in the
  simulator's formation, against a median .84 (p10 .63) for candidates inside rallies (`runs/m4r1/sim_missed_ecm31.log`).
  That is the scorer's simulator domain gap, the same as AC-4.6's.
- **Score and parity drift.** One missed rally moves a team's score by a point. Every later call of that team and its
  parity is off, and all dev-seed parity false alarms are such drift. Where every rally is decoded, parity flags the
  injected errors and nothing else (unit tests; `parity_errors` 4 / 4).
- **Two-bounce faults.** Detected on every decoded fault shot whose incoming flight was fitted (7 of 10 in the gate
  scenario). The other 3: 2 `unknown` (no fitted incoming flight: doubt, never a fault) and 1 with a decoded bounce on
  the hitter's half.

## Part B on D-PUB (not gated this round; QC referees the winner per point from the overlay states, Question 35)
The outcome stage on the final LOCO runs (`runs/m4r1/pub_outcome.py`):

| Clip | Rallies | End reasons | Score (games) | parity ok / false / none | `score_mismatch` | `uncertain_line_call` |
|---|---|---|---|---|---|---|
| Orlando | 64 | unknown 30, net 11, out 7, fault_nvz 5, fault_two_bounce 5, service_fault 5, double_bounce 1 | 10–12 (complete), 1–1 | 37 / 25 / 2 | 47 | 4 |
| Daytona | 52 | unknown 29, fault_nvz 12, double_bounce 5, net 3, out 2, fault_two_bounce 1 | 9–10 (incomplete) | 24 / 27 / 1 | 34 | 1 |
| women | 38 | unknown 30, fault_nvz 2, double_bounce 2, out 1, net 1, fault_two_bounce 1, service_fault 1 | 11–1 (complete), 0–1 | 26 / 12 / 0 | 35 | 0 |

**Not plausible as it stands.**
- **Kitchen faults:** Orlando 5, Daytona 12 and women 2, far more than this level of play makes. The rule reads the
  tracker's foot point. Near the kitchen line that point is noisier than the 0.15 m margin, and SPEC 5.7 asks for pose
  ankles where pose exists; it does on D-PUB.
- **Parity:** false on 40–52 % of the roster clips' rallies. It follows the score, which follows the decoded rallies;
  missed and split rallies are frequent on D-PUB (Daytona one rally per point .818, women .543).
- Both are follow-ups for M4 round 2. The values are reported, not tuned.

## Own sample (`docs/M4_ROUND1_AUDIT.jsonl`; QC_PROTOCOL 3d, from M4: exclude ±15 frames of QC audit events only)
Drawn on the final LOCO runs (`runs/m4r1/loco`) with fresh seeds: precision 20261241–3, windows 20261251–3.
- **Exclusion:** ±15 frames of QC audit events only (Question 31): 300 / 312 / 74 frames. Earlier builder items could
  be drawn again.
- **Draw:**
  - 60 hits and 20 bounces per roster clip, 30 + 10 on women, stratified by confidence tertile (weights recorded).
  - 30 inside + 10 outside windows on Orlando. On Daytona, 24 inside (6 short: a clip with fewer reports its n) + 10
    outside.
- **Judging:** seven subagent judges from images only (tiles, context strips, strobes, unmarked sequences), never the
  tables. Two precision judges per roster clip, one per clip's windows, one for women. Brief: `runs/m4r1/judge_brief.md`.

| | Orlando | Daytona | women |
|---|---|---|---|
| hits true / false / dead / unclear | 55 / 5 / 0 / 0 | 56 / 4 / 0 / 0 | 16 / 9 / 3 / 2 |
| in-play hit precision | .917 [.819, .964] | .933 [.841, .974] | .640 [.445, .797] |
| hits, dead time false (AC-4.5) | .917 [.819, .964] | .933 [.841, .974] | .572 |
| bounces true / false / dead / unclear | 18 / 0 / 1 / 1 | 16 / 3 / 1 / 0 | 7 / 1 / 2 / 0 |
| in-play bounce precision | 1.000 [.823, 1.000] | .850 [.632, .949] | .902 |
| bounces, dead time false (AC-4.5) | .950 [.756, .991] | .802 [.585, .921] | .755 |
| hitter | 53 / 55 = .964 | 51 / 55 = .928 | 15 / 16 |
| recall pooled (inside / outside) | 64 / 77 = .831 [.732, .899] (64 / 76; 0 / 1) | 52 / 64 = .812 [.700, .889] (outside 0 / 0) | — |

**What the judges saw.**
- **False hits:**
  - Orlando: three near-team balls into the net tape credited to the far player behind it (OR41P052, P064, P079), and a
    ball in free flight past a paddle (P050, P037).
  - Daytona: floor bounces typed hit (DA41P010, P027), a ball dropping at the net (P013), and a contact 4–5 frames late
    (P079).
- **Daytona's false bounces:** paddle dinks typed bounce (P015, P024, P066).
- **Window misses:** most are in fast net exchanges (Daytona W07, W16, W17, W19, W20; Orlando 9 hits, 4 bounces).
- **The outside windows:** every one is dead time with nothing emitted, except Orlando W36, a far serve at a window
  labelled outside.

## Tests, budgets, runtime
- Unit: 506 passed on the final code (`runs/m4r1/unit_final.log`); ruff clean (`ruff_final.log`).
- Acceptance (`-n 6 --dist loadfile`, 30 min): 244 passed, 11 failed, 61 skipped. The failures:
  - the eight M4 gate tests of `test_m4.py` (rally count, winner, shot idx, shot type, two-bounce, final score, parity,
    NVZ);
  - `test_ac_4_6_sim_hit_recall` clean and weak;
  - `test_m3.py::test_ac_3_1b_hit_recall_and_precision[clean]`, the floor .90 against .894 (b).
- `test_score.py` passes 82 / 82 (`test_score.log`).
- The acceptance run predates `16f636a` (drills), which changes nothing when `rally.points` is true.
- Budgets (`keys.py`): ball + event + contact 1,500 (cap 1,500); decoder + point 518 (cap 520); scorer 154 (cap 250);
  `rally:` 7 keys, `scorer:` 1 key. The new `rules.nvz_momentum_s` is SPEC 5.7's.
- Stage runtime, final run on an idle PC (`run.json › ball_events_seconds`): Orlando 119.2, Daytona 129.3, women 73.5 s.
  The dry run of the same code (events byte-identical) took 173.0 / 168.0 / 80.5 s with unit tests alongside.

**The final runs' outcome columns.** The final D-PUB runs were made before the last outcome change: a shot of unknown
bounce with the feet in the NVZ is `unknown`, not `in_play`. That change runs after the decoder and touches only the
outcome columns, so their events, players and ball are those the committed code gives. I did not re-run them. The D-PUB outcome table above is the
committed code's (`pub_outcome.py`).

## Reviews
- A diff review (diff-reviewer, before the commits) found:
  - **HIGH:** drills (`--no-score`) refused by the config check.
    - Fixed: `rally.points` is recorded but not refused (Question 36).
  - **HIGH:** the evidence and Questions it cites did not exist yet. They are this document and Questions 33–36.
  - **MEDIUM, fixed:**
    - a missed bounce became a two-bounce fault; now a fault needs a fitted incoming flight, else `unknown`;
    - service faults judged for a server near the centre line;
    - stacking broke parity; parity now reads the server's and receiver's own courts;
    - a given first server with a roster was ignored;
    - SPEC's flag names: `score_mismatch`, `uncertain_line_call`.
  - **LOW, fixed:** the next game's default first server (21.F), resync of the server role, docstrings, the replay
    tool's missing outcome stage, and tests for the fit gradient and the serve rule.
  - **Kept as known gaps** (with the second review's):
    - the kitchen rule reads the tracker's foot point, not pose ankles as SPEC 5.7 asks where pose exists. On D-PUB its
      faults decide winners (Question 35);
    - `uncertain_line_call` covers the outer lines only, not the serve's centre and NVZ lines; no in/out call adds the
      ball radius;
    - the centre-line tolerance reuses `rally.serve_line_m`, a key in `scorer.CONFIG`, so tuning it would also refuse
      the models;
    - the decoder's own `winner_team` is now always overwritten, but its code and tests remain;
    - `tools/replay_stage.py` passes a default `MatchMeta`;
    - the 2-line serve rule could keep a between-points feed decoded as a serve (not seen on D-PUB);
    - the CLI builds `MatchMeta` with defaults, so `score.scoring` / `score.game_to` never apply;
    - manual rally corrections are applied after the outcome stage and do not re-run the score;
    - `rules.inout_uncertainty_m` is still read nowhere;
    - an off-path first hit keeps a stale shot number;
    - the fit does not model `point_anchors`' block re-decodes.
- I measured AC-4.6 on the Part A commit alone from a worktree (`runs/m4r1/ac46.py`), and with round 10's heads to
  isolate the code.
- A second review of the commits and these docs found:
  - **HIGH:** drills got a made-up score. Fixed in `16f636a`.
  - **MEDIUM:** overstatements, corrected here: `end` → 0 in every fit, "no number moves", Orlando "identical", the
    simulator rule, the AC-4.5 status, the unit run before the last change. Also Question 34 needed options.
  - **LOW:** claims without saved output; they are logged now under `runs/m4r1/`.

## What is not verified
- The D-PUB winner per point (needs QC's overlay states).
- Kitchen and two-bounce faults on D-PUB.
- Training reproduction on Linux. The heads and transitions fit are deterministic here; `transitions_fit` floats may
  differ in the last digit under another L-BFGS-B build.
- Shot types beyond serve and return.
- The own sample is judged by subagents from images only. QC's blind re-judge is the check on them.

## Cleanup
- Kept: `runs/m4r1/loco/`, the final runs.
- Deleted before the docs commit: the trial folders (A1, A3–A6, B0–B2, equiv, simdev_*, simrun_base, models/,
  oof caches, numba caches, wt_base and wt_a worktrees, loco_dry, the audit images) and the pytest temp folders.
- Kept: the manifests, verdicts and judges' files under `runs/m4r1/audit/`, the scripts and the logs.
- PIDs of everything I started: `runs/m4r1/pids.log`. None are left running.
