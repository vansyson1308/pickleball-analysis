# M3 round 7 — evidence (builder, 2026-11-20)

Builder: Claude Code on the owner's PC (DECISIONS D19). Base: QC `1e21d61` (verdict round 6; F-v2-39, F-v2-41, F-v2-42;
QC_PROTOCOL 3b amended: a contact or a floor contact in dead time, emitted as an event, is false). Commits of this hand-back:
`bcc0589` (part A), `7624855` (part B), and the docs commit with this document and the Builder log. Parts C and D changed no
product code (C: gate not met; D: the scorer adds nothing held-out). Scripts and logs of every number: `runs/m3r7/`.

## Hypothesis of the round and what changed
SPEC §5.6 v2.11: the players segment the match — a rally starts with a serve the formation shows (server set behind his
baseline, receiver set deep on the diagonal), dead time between points emits nothing — and the decoder may read a paddle
candidate as the bounce it is. Measured per event on the dev set (QC audits rounds 3, 4, 4b, 5, 6 with the `dead_time`
flags; `runs/m3r7/dev_eval.py`), with `pub_rallies.py`, on the simulator, and by my own sample under the new rule.

| Part | Change (files) |
|---|---|
| A | `events/rally_decode.py`: serve-formation votes from players.parquet, serve rules, depth-free liveness (detection stream into `decoded()`: `pipeline.py`, `tools/replay_stage.py`), a clock on every state (resume after a misread end, lost-ball end), the pickup of a rally seen after its serve, second pass ≥ .5; `config/default.yaml` `rally.rest_speed_mps` → `live_hps`, `serve_line_m` 1.0 → 0.5 |
| B | `events/contacts.py`: the ground point of every candidate; `events/rally_decode.py`: a paddle candidate may be the bounce |
| C | experiment `runs/m3r7/c/anchor.py`: gate not met, the fitted depth stays evidence |
| D | experiment `runs/m3r7/d/scorer.py`: feasibility negative, not wired |

Keys and lines (`qc/probes/m3/keys.py`): `rally:` 6 ≤ 6, `pose:` 6 ≤ 6, ball/hits/bounces 27 ≤ 28; ball + event + contact
code 1,398 ≤ 1,500; decoder 446 ≤ 450. OK.


## Part A — the serve and the players segment the match (F-v2-41)
What the decoder now reads (SPEC §5.6 v2.11; `events/rally_decode.py`):
- **Serve formation** (`serve_votes`, players.parquet over the second half of the dead-ball period, 1.0 s, before a paddle
  contact): the hitter within `rally.serve_line_m` (0.5 m, the probe's rule) of his baseline or behind it (+1 / −1),
  standing (`technique.stationary_max_speed_mps`, +1 / −1), an opponent standing deep on the diagonal half (+1; −1 only
  when both opponents are tracked and neither is; 0 unseen). A rally start costs `start × (1 − votes / 3)`: free with the
  full formation, twice as much against it — as strong as the ball's evidence, never a gain over going on.
- **Serve rules:** a serve into the server's own side, out, or followed by nothing is a fault (a start); a serve landing
  in the non-volley zone breaks a rule; a shot after the return made inside the full formation is the pre-serve phase
  (one broken rule) — the taps and dribbles before a serve.
- **Depth-free liveness** (Question 11): median over ± `lost_ball_s` of the ball's image speed in heights per second of
  the nearest person box, against `rally.live_hps` [1.0, 2.0] (play above, handling below, no evidence between), one
  piece per `lost_ball_s` of time. The fitted-speed liveness is gone (not kept, so no ×0.7 / ×1.4 check is needed).
- **A clock on every state:** live, the time since the rally's last event (its last step = past `lost_ball_s`); dead,
  the time since the rally ended. Within `rally.min_dead_s` of a decoded end a contact may resume the rally for a rally
  start (a misread end); a lost ball ends its rally `lost_ball_s` after the last event. Two saturation bugs found by the
  diff review are fixed with regression tests (a long-dead clock read as recent: 4 / 2 / 6 resumes after > 2 s of dead
  time, gaps up to 26 s; a saturated live clock kept a rally live for free through dense non-events).
- **A rally first seen after its serve** (serve and return unseen) is picked up at the start plus its two missed contacts,
  with no server.
- The second pass adds an off-path candidate inside a rally only when an event there is more likely than not.

Players' motion as end evidence (`runs/m3r7/motion.py` → `motion.log`, the 2 s after each audited contact, rally phase from
the final run): speed of the four (true median .77 m/s, dead .63) and walking (3-s displacement ≥ 2 m: median 1 player
both) do **not** separate; **off the court** (≥ 2 players outside the lines: true contacts from a rally's 4th event on
.08 of 108, dead-time .57 of 14, .68 of all 50) and **partners apart** (≥ 4 m: .07 / .50) do. Tried as decoder evidence
on the decoder before the review fixes (z11 → z13): 7 dead-time / false events fewer, but 4 true hits + 1 bounce lost, 3
of them a rally's last or second-to-last event — the walk-off follows a winner as it follows a dead ball; read at the
contact itself (z14) it separates nothing. Not re-measured on the shipped decoder. **Not shipped: Question 15.**

Iterations (decoded from the round-6 contacts, `runs/m3r7/redecode.py`; dev logs `runs/m3r7/devlog_*.log` kept for round 6,
z6, v7-fitpos, z8, z11, z13, z15–z18; rows z10 and z12 and the serve-behind column of z6–z16 are from the session only,
their run folders removed for disk — unverified):

| run | change | true hits kept r3–r5 / r3–r6 | dead-time emitted /50 | other false /41 | hit proxy | serve behind O / D |
|---|---|---|---|---|---|---|
| round 6 final | — | 91/96 .948 · 124/129 .961 | 38 | 30 | 33/48 .688 | .822 / .936 |
| z6 | formation, range liveness, serve rules, resume, 2nd pass ≥ .5 | .906 · .922 | 22 | 28 | .865 | .982 / .976 |
| v7-fitpos | + fitted liveness, positive only | .927 · .946 | 27 | 33 | .786 | 1.000 / .976 |
| z8 | a lost ball not resumable (85-s merged rallies gone) | .875 · .891 | 21 | 28 | .886 | .967 / .961 |
| z10 | full-formation shot after the return | .875 · .891 | 20 | 27 | .886 | .967 / .959 |
| z11 | pickup of a rally seen after its serve | .885 · .899 | 20 | 27 | .886 | .952 / .959 |
| z12 ✗ | + bounce pickup | .885 · .899 | 20 | 26 | .886 | .921 / **.882** |
| z13 ✗ | + players apart (Question 15) | .854 · .868 | 17 | 23 | .938 | .938 / .943 |
| z16 ✗ | resume disabled | .865 · .876 (true bounces 44/63) | 19 | 26 | .909 | .938 / .926 |
| **z18 = A** | review fixes (dead clock, live clock) | **83/96 .865 · 114/129 .884** | **19** | **25** | **31/34 .912** | **.937 / .960** |

(hit proxy = hits of QC's round-6 sample still emitted that are true; bounce proxy .474 → .562.) True bounces kept:
58/63 → 48/63. `serve_line_m` 1.0 vs 0.5: identical dev numbers (1 / 0 / 1 events differ). Lost true hits (15, by key):
no paddle candidate upstream F152, E63 (none), E71 (foreign); typed floor G211; pose "held" E11, G505, H601 (the matched
paddle candidate is held for 20 of 37 dead-time contacts and 7 of 129 true ones, `held_stats.log` — calibrated, kept); decoded dead E16 (serve then a
second serve 1.65 s later), E18, H626, F176, F182, G249 (stretches whose serve is unseen and too short for a pickup);
E7, E19 (kept only through the long-dead resume the review fix removed).

Simulator (`runs/m3r6/sim_nums.py`; round 6 → A): `end_change_match` clean hits 281/22/12 P .927 R .959 → 281/21/12
P .930 R .959; bounce F1 197/5/42 .893 → 195/4/44 **.890** (gate .89; `sim-diagnose`: the two lost bounces are in a
5.8-s dead stretch round 6 decoded as play, merging true rallies 6 and 7 — a correct consequence; FP 8976 gone by the
≥ .5 second pass); rallies 41 → **43 vs 43**; `weak_detector` P .859 R .874 → .889 / .870, bounces .855 → .858.

## Part B — a paddle candidate may be the bounce (F-v2-42)
`contacts.assess` writes the ground point of every candidate; the decoder offers a paddle candidate with a tracked hitter
a bounce at that point (the 2-D type one vote for the hit and one against the bounce; the pose votes on the hit), placed
on the floor when chosen; the second pass decides on P(event). Measured (`runs/m3r7/b_stats.py`, before b0g → after):

| | true hit | true bounce | false hit | false bounce | dead hit | dead bounce |
|---|---|---|---|---|---|---|
| before (A on the replayed contacts) | hit 114, bounce 1, – 14 | bounce 47, hit 1, both 1, – 14 | hit 21, – 15 | bounce 4, hit 1 | hit 12, – 25 | bounce 7, – 6 |
| with the floor-height vote (b6) | hit 112, bounce 1, – 16 | bounce 46, – 17 | hit 17, – 19 | bounce 4, hit 1 | hit 12, – 25 | bounce 6, – 7 |
| **as shipped (b7)** | = before | = before | = before | = before | = before | = before |

Not shipped, with the reason: **floor → hit** (diff review: no fitted contact point — the hit got the ground projection
z = 0 — and no shots row, SPEC §5.6; it gained no audited true hit); the **floor-height vote** (ball ≤
`hits.contact_height_m[0]` above the hitter's feet, one vote against the hit: false hits 21 → 17, dead 19 → 18, but true
low digs E44, G554 and true bounces F190, G557 lost, and on `end_change_match` true rally 7 — its hit 2656 is 0.13 m above
the feet — is no longer started: bounce F1 .888 < .89; Question 18). The brief's pose rules do not show the named cases:
"beyond the wrist on a swing" holds for 1 dead-time and 1 true bounce among floor-typed candidates; H680 is 0.65 forearm
lengths from a slow wrist ("in the hand"), H636 a slow wrist at 2.85, G501 a 23 fl/s swing at the ball, G534 0.23 m up.
**As shipped B leaves the dev set and the simulator unchanged; on D-PUB it adds 7 events over part A on the same contacts
(hits / bounces Orlando 395 / 272 → 397 / 273, Daytona 398 / 242 → 398 / 243, women 310 / 134 → 313 / 134), one of them an
Orlando paddle candidate retyped a bounce, the others from the three-label paddle candidates in the second pass; none is
audited. H636, H680, G501, G534 stay wrong.**

## Part C — anchored depth (F-v2-36): gate not met, depth stays evidence
`runs/m3r7/c/anchor.py` (log `anchor.log`, per flight `anchor.csv`): weighted linear least squares per outgoing flight,
unknowns p0, v0, a_z, image rows weighted by f / depth / 1 px, two passes; anchors: the next candidate, when a floor
contact within 2.5 s, at z = 0 on its ground point (σ its ground σ; z σ 0.03 m); the contact within reach of the posed
hitter (1.0 m up, σ 0.7 m). 111 dev true hits (r3–r6, not dead time) with ≥ 8 rows, 46 with a bounce anchor; D05–D12 8.

| fit | within 10 % of the hitter depth (≥ .80) | contradicted (≤ .05) | D05–D12 (≥ 6/8) | a_z median (p10, p90) m/s² | λ median |
|---|---|---|---|---|---|
| spin prior N(0, 3) only | .00 (collapses to the camera) | .97 | 0/8 | 9.68 | .01 |
| **bounce on z = 0** | **.13** | **.33** | **0/8** | 0.42 (−2.60, 4.26) | .83 |
| reach prior (circular) | .31 | .43 | 3/8 | 2.27 | .79 |
| both | .15 | .33 | 0/8 | 0.42 | .84 |

The bounce anchor removes the λ / a_z degeneracy (no collapse; plausible spin). On Daytona's D keys (one camera) it
leaves one factor: D05 .78, D06 .79, D07 .86, D08 .80, D09 .79, D10 .79, D12 .76 (D11 1.36); on Orlando the anchored dev
flights scatter (n 19, p10 .40 to p90 1.01, `anchor.csv`). A per-camera factor would point at Daytona's calibration
(focal length / k1, round 6) — a lead, not shown. Depth may not veto or retype; Question 17.

## Part D — self-training (D21c): feasibility negative, not wired
`runs/m3r7/d/scorer.py` (`scorer.json`): numpy logistic (IRLS, L2 1) on 17 candidate features (pose distance, offset and
wrist speed, held, height, Δv, size ratio, liveness, formation votes, gaps, density, fit residual, on-ground, one-sided,
next bounce) with paddle interactions and missing flags, trained per held-out clip on the decoder's confident candidates
of the other two clips (P(event) ≥ .9 / ≤ .1: Orlando held out 348 / 117, Daytona 359 / 135, women 527 / 154). Held-out
AUC on the dev audits, true vs dead-time + false — scorer / decoder posterior / both:

| | Orlando | Daytona | women |
|---|---|---|---|
| hits | .801 / .793 / .803 (86) | .807 / .853 / .832 (84) | .404 / .640 / .500 (25) |
| bounces | .379 / .808 / .612 (36) | .593 / .463 / .565 (33) | .000 / .364 / .000 (12) |

Trained on the decoder's confident outputs, the scorer learns the decoder's view, its confident leaks included; it adds
nothing that holds on another clip.

## D-PUB — final numbers (`pba reanalyze` on copies, `runs/m3r7/final/`, one clip after another, idle machine)
Copies of the frozen runs (detections hard-linked; run.json, players, round 6's frozen pose.parquet copied);
`runs/m3r7/final_all.sh`, probe logs next to each run. Round 6 = `runs/m3r6/final/` (QC re-ran it identically).

| | Orlando r6 → r7 | Daytona r6 → r7 | women r6 → r7 |
|---|---|---|---|
| hits / bounces | 527 / 336 → 397 / 273 | 452 / 272 → 398 / 243 | 355 / 153 → 313 / 134 |
| rallies (decoded) | 52 → 69 | 50 → 53 | 46 → 44 |
| crossings explained (AC-3.5b ≥ .85 / .85 / .53) | .898 → **.910** (81/89; wrong side 1) | .882 → **.884** (76/86) | .727 → **.778** (14/18; wrong 1) |
| AC-3.5a possible contacts | PASS → PASS | PASS → PASS | PASS → PASS |
| AC-3.0b / 3.0c (`pub_ball --windows`) | PASS / PASS → PASS / PASS | PASS / PASS → PASS / PASS | — |
| `pub_rallies` serve from behind (≥ .90 O, D) | .822 → **.937** | .936 → **.960** | .622 → .721 (reported) |
| serve lands beyond the NVZ (reported) | .400 → .794 | .532 → .660 | .178 → .256 |
| events outside every rally (0) | 0 → **0** | 0 → **0** | 0 → **0** |
| rally duration p50 / p90 / max s | 8.9 / 24.1 / 25.9 → 5.6 / 10.9 / 24.1 | 8.3 / 17.1 / 34.2 → 7.2 / 17.8 / 35.1 | 7.7 / 15.8 / 37.9 → 6.1 / 16.1 / 23.6 |
| contacts by kind | unchanged (paddle 600, floor 386, none 39, foreign 6, hand 1) | unchanged (499 / 331 / 31 / 6 / 1) | unchanged (416 / 202 / 22 / foreign 283) |
| shots with a speed | 150 → 112 | 161 → 147 | 69 → 64 |
| `ball_events_seconds` (budget W ≤ 185 / 305 / 132) | 107.9 → **123.5** | 127.8 → **132.4** | 72.2 → **72.7** |
| players.parquet sha256 | `458ae1e7…314b` = | `f764a1ce…3c2a9b` = | `04a318c5…624c12a` = |

Dev set on these runs (`runs/m3r7/final/dev_eval.log`): identical to the A numbers above (114/129, dead 19/50, false 25/41).
Pose runtime: pose.parquet is round 6's, unchanged (1.66 / 1.50 / 0.81 × clip, QC PASS).

## Gates of round 7 (builder's numbers; QC's fresh sample decides)

| Gate | Orlando | Daytona | women (reported) | |
|---|---|---|---|---|
| Hit precision ≥ .85 (own sample, dead-time events false, tertile-weighted) | **.728** (41/56, Wilson .60–.83) | **.669** (37/54, .55–.79) | not judged | FAIL |
| Bounce precision ≥ .90 | **.618** (12/19, .41–.81) | **.659** (13/20, .43–.82) | not judged | FAIL |
| Hitter ≥ .90 | .925 (37/40) | **.889** (32/36) | — | Daytona FAIL by one |
| Recall, miss-check windows ≥ .85 | .890 (65/73, .80–.94) | .855 (65/76, .76–.92) | — | PASS |
| Crossings ≥ .85 / .85 / .53 | .910 | .884 | .778 | PASS |
| `pub_rallies` serve from behind ≥ .90; 0 events outside rallies | .937; 0 | .960; 0 | .721; 0 | PASS |
| Retention pooled ≥ .95 (in-play verified true hits, all audits) | 114/129 = **.884** (r3–r5 83/96 .865) | | | FAIL |
| AC-3.0b / c, AC-3.5a | PASS / PASS, PASS | PASS / PASS, PASS | AC-3.5a PASS | PASS |
| AC-3.1 bounce F1 `end_change_match` ≥ .89 | .890 (195/4/44) | | | PASS |
| AC-3.1b clean ≥ .92 / .92; weak (.85) | P .930 R .959; weak P .889 R .870 | | | PASS |
| players.parquet byte-identical | yes | yes | yes | PASS |
| Stage runtime (W budget 185 / 305 / 132 s) | 123.5 | 132.4 | 72.7 | PASS |
| Pose ≤ 2 × clip | round 6's pose.parquet, unchanged (1.66 / 1.50 / 0.81) | | | PASS |
| Budgets (`keys.py`) | OK: 27 keys, 1,398 lines, decoder 446 / 450, `rally:` 6, `pose:` 6 | | | PASS |

Tests (final code `7624855`): acceptance `pytest -n 6 --dist loadfile tests/acceptance` **163 passed, 151 skipped, 0
failed** (52 min 04 s, the sample tiles rendering alongside); unit 464 passed (16 min 20 s, `-n 4 --dist loadfile`, `unit_final.log`); ruff check and format clean (`ruff.log`).

## My own sample under the new rule (QC_PROTOCOL 3d; dead-time contacts false)
`runs/m3r7/own_sample.py` (seed **20261123**; per roster clip 60 hits + 20 bounces stratified by the event conf tertiles,
outside the timeline's non-play spans and ≥ 60 frames from every QC audit event incl. round 6), tiles `runs/m3r7/own/*.jpg`,
verdicts `runs/m3r7/own/verdicts.json`, score `runs/m3r7/own_score.py` → `own_score.log`. Miss-check windows
`runs/m3r7/own_windows.py` (seed **20261124**; 30 random 2-s windows inside the build's rallies + 10 outside per roster
clip; strobe of the whole window, every event ringed), verdicts `runs/m3r7/windows/windows_verdicts.json`.
- False events: Orlando 22 (15 hits, 7 bounces), 18 of them dead time (taps, dribbles, pickups, catches, drops, rolling
  balls); Daytona 24 (17 + 7), 15 dead time, plus balls on the floor typed hit, another court's ball, rings with no contact.
- Windows: the 20 outside-rally windows are all dead time with nothing emitted (no rally missed). Inside rallies the misses
  are mostly the hit right after a bounce and returns at the frame edge; 16 rings on no visible contact (feeds and dead
  stretches inside decoded rallies: ORW08/09/20, DAW03/07/21/22/28 show dead time inside a rally's span).
- The women's clip (30 + 10 drawn, tiles rendered) was not judged: it is reported, not gated.

## What is not verified / known gaps
- Dead time still emitted (19/50 audited; ~⅔ of my false events): feeds over the net and handling right after a point sit
  inside decoded rallies; the rule-level fixes that removed more also removed true play (Questions 14, 15).
- Bounce precision is far from .90; the bounce of a dead ball and a dribble look like play to every evidence in the
  decoder. In-play true bounces kept 58 → 48 of 63.
- The depth stays unverified (Part C); shot speeds and landing points on D-PUB remain unverified (M4/M5 risk).
- Two overlays the timelines may not list (Orlando ≈ 195.6 s, a paddle promo card with a discount code, window ORW31;
  Daytona ≈ 195.3 s, the caption "Check the description for players information…", window DAW08) — for QC to check against
  the fixtures (F-v2-38 style). The "GIFT CARD WITH CODE" sign at Daytona is a banner on the building, not an overlay.

Processes: every Python process I started has exited (`Get-CimInstance Win32_Process` filtered on the repo shows none);
trial folders under `runs/m3r7/` removed except `final/`, `own/`, `windows/`, `c/`, `d/`, `simdiag/` (scripts) and the
scripts and logs cited here. Erratum: commit `bcc0589` lists the `pub_rallies` numbers on its dev-set line; they are D-PUB
numbers (`final/<clip>/pub_rallies.log`).
