# M4 round 2 — evidence (builder, 2026-11-23)

Round 2 of M4 (DECISIONS D24; ACCEPTANCE M4 › "Round 2", Answers 33–36). Two parts, two commits, each measured on its own:

- **A** (`4c0101e`): simulator truth is a second domain of the contact scorer and of the transition fit.
  - Hypothesis: the scorer's domain gap (F-v2-52) is what binds AC-4.6 and the D-SYN gates. Training on simulator truth
    as its own domain, with a per-domain base only in training, closes AC-4.6 without costing D-PUB.
- **B** (`cc9ec2f`): the score follows the serve sequence, and kitchen faults come from pose ankles.
  - Hypothesis: the next serve settles each point. One missed point may be inferred only where both observed serves
    require it. A kitchen fault needs the hitter's ankles, seen inside the NVZ.

Every D-PUB number is leave-one-clip-out (LOCO): Orlando with the Daytona-trained model, Daytona with Orlando's, women
with the product's O+D model (never trained on). Women runs rally scoring to 21 (F-v2-53). Final numbers come from
`pba reanalyze` on fresh copies of the frozen runs, on an idle PC (`runs/m4r2/final_all.sh loco`). Every D-PUB
measurement uses `qc/probes/m3/pub_score.py` for the winner and the server.

## Summary of the gates

| Gate | Gate value | Round 1 (`f7d2a2e`) | After A (`4c0101e`) | After A + B | Status |
|---|---|---|---|---|---|
| AC-4.6 retention (dev, LOCO) | ≥ .95, never < 172/216 | 172/216 = .796 | 173/216 = .801 | 173/216 (B moves no event) | short, not worse |
| AC-4.5 dead-time contacts (dev) | ≤ 5, never > 22/81 | 22/81 | 22/81 | 22/81 | short, not worse |
| other false (dev) | — | 13/52 | 13/52 | 13/52 | — |
| hitter (dev) | — | 160/168 | 163/170 | 163/170 | — |
| `pub_score` Daytona end / one per point / dead after | ≥ .85 / .80 / ≤ .10 | .902 / .818 / .02 | .878 / .848 / .05 | .878 / .879 / .05 | PASS |
| AC-4.6 sim hit recall clean / weak | ≥ .92 / .80, never < .894 / .761 | .894 / .761 | **.952 / .826** | same (B moves no event) | **PASS** |
| AC-4.2 rally count (`end_change_match`) | exact 43 | 42 | 42 | 43 = 42 + 1 inferred (d) | passes by coincidence |
| AC-4.2 rally winner | ≥ .95 | 33/43 | 34/43 | **37/43** = .860 | FAIL, better |
| AC-4.2 shot idx | ≥ .95 on ≥ 90 % paired | .885 (262 paired) | **.993 (279 / 293 paired)** | .993 | **PASS** |
| AC-4.2 shot type (macro) | ≥ .85 (may stay short) | .222 | .222 | .222 | short (round 3) |
| AC-4.2 two-bounce faults | ≥ .90 | 7/18 | 13/18 | 14/18 | FAIL, better |
| AC-4.3 final score, 3 full games | ≥ 90 % exact | 10–8, 8–1, 9–8 | 1–0 (a), 9–1, 10–8 | 1–0 (a), 9–1, 10–8 | FAIL |
| AC-4.3 parity: injected flagged / false alarms | all / ≤ .10 | 4/4, 2/12 | 4/4, 2/12 | 4/4, 2/12 | FAIL (false alarms) |
| Kitchen faults reported (`nvz_faults`) | ≥ .90 | 7/9 | 8/9 | 7/9 (b) | FAIL |
| AC-4.1 `test_score.py` | 100 % | 82/82 | 82/82 | 82/82 | PASS |
| Daytona winner / server per point (`pub_score`) | .85 at M4 close | 24/41 / 20/26 | 25/41 / 20/27 | **21/41** / 15/22 (c) | short, **worse** |
| Kitchen faults per clip O / D / W | — | 5 / 12 / 2 | 5 / 10 / 3 | **3 / 1 / 0** | F-v2-50 |
| Stage runtime (final, idle) O / D / W | women ≤ 132 s | 119.2 / 129.3 / 73.5 s | | 127.1 / 140.4 / 79.4 s | PASS |
| Players byte-identical | — | | | yes (all three) | PASS |
| AC-4.6 sample: in-play hit precision O / D | ≥ .85, never < .986 / .858 | .917 / .933 | | .949 / .897 | PASS; Orlando worse by the rule, not on the pair (e) |
| AC-4.6 sample: in-play bounce precision O / D | ≥ .90, never < 1.000 / .900 | 1.000 / .850 | | 1.000 / 1.000 | PASS |
| AC-4.6 sample: hitter O / D | ≥ .90, Daytona never < .887 | .964 / .928 | | .964 / .923 | PASS |
| AC-4.6 sample: recall pooled O / D | ≥ .85, never < .766 / .778 | .831 / .812 | | .797 / .714 | short, not worse (e) |
| AC-4.5 sample: hits, dead time false O / D | ≥ .85, never < .965 / .818 | .917 / .933 | | .933 / .867 | PASS |
| AC-4.5 sample: bounces, dead time false O / D | ≥ .90, never < .952 / .849 | .950 / .802 | | .810 / .802 | **Orlando: breach by the letter of 3d** (e); Question 40 |

(a) In seed 201 the decoded winners drift until one team reaches 11 two points early. The metric reads the last
game's score, so it shows the second game's 1–0. Round 1's scorer decoded 3 fewer of that game's rallies, and its
game did not end early.
(b) QC's harness passes no pose, so on the simulator every kitchen volley is `unknown`, as the brief asks. Of the 9
faults, 6 are `unknown`. One is `error_net`: the fault shot is also the rally's last, and its ball went into the net.
One is decoded as the return (shot 2), so it reads as a two-bounce fault.
(c) See "Part B on D-PUB". Mostly, B no longer names a server from court positions (Answer 34). After an unseen serve
at server 1, the next serve's team cannot tell who won, so a rally without a ball-based end gets no winner. A also had
foot-point kitchen faults that named the right team by chance.
(d) The inferred row (426.1 s) is not at a missed rally (the decoder misses 159.0 and 250.5 s): the engine's state had
drifted at 406.6 s, and both serves around 426 s were seen.
(e) See "Own sample". Paired with round 10's build, which emits the same sampled events as round 1's: the Orlando
false hits all repeat, but one Orlando dead-time bounce (OR42P071) is new, so the AC-4.5 bounce reading is a breach by
the rule's letter. It is A's (B moves no event).

## Part A — simulator truth as a second domain (Answer 33)

**What changed**
- `tools/sim_corpus.py` (new) runs eight scenarios of seven QC generators at seeds 1001–1008, through the product
  (`analyze_detections`). It keeps what the scorer reads: contacts, players, ball, detections, and `truth.json` (the
  true hits and bounces, each rally's serve and last event).
  - The scenarios: `end_change_match` 1001, `full_game` 1002, `two_bounce_faults` 1003, `nvz_faults` 1004,
    `parity_errors` 1005, `crossings` 1006, `end_change_match` 1007 with a weaker detector, `technique_cases` 1008.
  - Every seed the acceptance tests use is < 1000 (the highest is 203).
  - Each model lists the scenarios in `sim_domain`, with its generator, seed, detector changes, counts and input hashes.
- `tools/train_contact_scorer.py` labels each simulator candidate from truth (`sim_labels`):
  - the nearest candidate within ±3 frames of a true hit is paddle; of a true bounce, floor (hits win); the rest none;
  - in play over [serve − 3 frames, last event + 3 frames];
  - for the fit, "dead" before a rally's first candidate, "live" before the later ones.
- Corpus weights:
  - simulator rows weigh as much in total as the D-PUB rows (`domain_weights`; 2,480 simulator against 549 D-PUB
    labelled candidates in Orlando's model);
  - imputation and scaling come from D-PUB rows only.
- The D-PUB corpus is QC's audits rounds 3–10 plus the builder's verified ledgers (rounds 7–8, 9, 10 and M4 round 1).
  QC's round-10 audit and the round-10 and M4 round-1 ledgers are new to the corpus this round.
- Boosted heads: each domain starts from its own base log-odds in training only.
  - The head keeps D-PUB's `base`; the simulator's is recorded as `domain_base` and is never read at inference.
  - So the product has one model, with no domain input, and uses the D-PUB term everywhere, the simulator included.
  - A first variant without the offset (S1) raised dead-time contacts 22 → 24/81, a breach. With the offset (S2):
    22/81.
- `tools/fit_transitions.py`: the transition fit takes each clip's domain.
  - The simulator has its own prior and label noise (in the fit only) and its "before" constraints.
  - The fit scores simulator clips with the product's heads (D-PUB base), as the decoder sees them; the simulator
    prior absorbs the play head's base gap.
- `scorer.py` (Answer 36): `MODES = ("rally.points",)`.
  - The model names its drill-exempt fields (`config_exempt`), and `load()` refuses any other list.
  - `exemptions(cfg)` gives `{name: {run, model}}`; `run.json` records it as `scorer_config_exempt` (empty for match
    runs).
- F-v2-54: `test_the_receiver_of_one_rally_is_not_the_next_rallys` uses `pd.isna`.

**The transition constants stay round 10's** (the guards). The fit with the simulator domain, LOCO trial S3F:

| Model | Fitted miss / start / end / prior | Simulator prior / label noise |
|---|---|---|
| Orlando-trained (runs Daytona) | 1.41 / 1.72 / 0.00 / +.62 | 2.40 / .053 |
| Daytona-trained (runs Orlando) | 1.19 / 2.41 / .60 / −.10 | 2.62 / .054 |
| O+D (runs women) | 1.11 / 1.90 / 0.00 / +.30 | 3.05 / .052 |

| Guard | Needed | S3F (fitted) | S2 / S3 (round 10's) |
|---|---|---|---|
| retention (LOCO) | ≥ 172/216 | 179/216 | 173/216 |
| dead-time contacts | ≤ 22/81 | 22/81 | 22/81 |
| `pub_score` Daytona gate (one per point ≥ .80) | PASS | **FAIL**: .878 / .879 / dead after .15 > .10 | PASS: .878 / .848 / .05 |

The D-SYN guards were not run for S3F once a D-PUB guard failed. The committed models are S3: S2's heads with the fit
recorded (`transitions_fit.used = "round10"`), byte-identical to `runs/m4r2/models/S3/`.

**Simulator (A alone, worktree at `4c0101e`)**
- AC-4.6 clean: hit recall .894 → .952, precision .996; bounce recall .874, precision .991.
- AC-4.6 weak: hit recall .761 → .826, precision .976; bounce recall .770, precision .974.
- The seven gated scenarios' true rallies found (a decoded rally starting within 1 s): 182 → 192 of 207.
- Rallies that end at the serve: 2 → 2 of 11. F-v2-52 stays: the product reads the simulator's serves with D-PUB's
  base, as the brief requires.

**D-PUB (A alone, LOCO, `analyze_detections` on the frozen runs)**
- Dev set: Daytona 93 → 92/105, Orlando 69 → 71/92, women 10/19 (unchanged).
- Dead-time contacts 22 → 22/81; other false 13 → 13/52; true bounces 54 → 57/87; hitter 160/168 → 163/170.
- `pub_score` Daytona .902 / .818 / .02 → .878 / .848 / .05; women .297 / .543 / .03 → .351 / .543 / .08.

## Part B — the score follows the serve sequence; kitchen faults from ankles (Answers 34, 35)

**What changed (`events/outcome.py` 402 / 450 lines; `pipeline.py`, `cli.py`, `calib/camera.py`, `config/default.yaml`)**
- **Points from the serve sequence.**
  - The next serve shows who won: same server = point; partner = second server; the other team = side out; rally
    scoring, the winner serves.
  - `_path` / `_fits` compare the next serve's team and, where both serves name their server, its identity: the same
    player, his partner, or unknown once the serve left the team.
  - The first end the next serve does not contradict is taken (a fault it contradicts was none). When it contradicts
    them all, the winner it shows decides.
  - When it contradicts both winners, it shows none. The first end the ball shows then stands, flagged. One bounce in
    with no return (reason `unknown`, as in round 1) is such an end; a kitchen shot's `unknown` never makes one
    (Question 39).
- **Inferred points.**
  - When the next serve contradicts both winners and both serves were seen with their server named, one missed point
    is inferred if exactly one fits the next serve's team and server. No point is inferred after a serve out of step,
    whose server number the engine assumes.
  - It becomes a rally row flagged `inferred` (and `score_mismatch`), end reason `unknown`, winner from the serve after
    it. It is placed at the gap's first paddle candidate (outside both decoded rallies), else the gap's middle.
  - Decoded rallies keep their ids, since corrections and shots refer to them; inferred points take the next ids, and
    the table is sorted by time. An inferred point gets no `rally_end` event and no identity check: it has no
    contacts or players.
  - Otherwise the sequence cannot settle it: `score_mismatch`, no guess.
- **Servers and positions.** The server's identity comes only from seen serves; after an unseen serve he is unknown.
  Court positions set `parity_ok` only.
- **Kitchen faults** (SPEC 5.7):
  - a volley with one of the hitter's pose ankles more than `rules.nvz_clear_margin_m` inside the NVZ within
    `rules.nvz_momentum_s` of contact;
  - without both ankles in that window, `unknown`, and `unknown` decides nothing.
  - Ankles go to the court through the camera ray at the ankle's height, not at the floor.
    - `pose.ankle_height_m: 0.09` is a new key (pose keys 6 / 6). It is anthropometric: the ankle sits at 0.039 ×
      stature (Winter's segment proportions), about 0.07 m at 1.75 m, plus a court shoe's heel.
    - On Daytona, 1 cm of it moves a near ankle about 4 cm on the floor and a far one 6–7 cm.
    - The projection goes through `Camera.image_to_plane`. Under a fallback homography an ankle cannot be placed, so
      it counts as unseen.
- **Faults and play.** A fault after which the hitter's team hits again in the same decoded rally was none: play went on.
- **Match format.** `pba analyze` and `pba reanalyze` take it from the config (`score.scoring`, `score.game_to`;
  `with_config_format`), so women runs rally scoring to 21.

**Why the ankle height and the play-on rule (per event, Daytona)**
- Daytona's camera stands 1.97 m high, 2.9 m behind the near baseline. An ankle 8–9 cm above the floor, projected to
  the floor, lands about 0.3 m further from the camera: into the kitchen for every near-side player.
- On the frames (`runs/m4r2/nvz_view*/`), the near players' shoes stood behind the line at 39991 (B2) and 42750 (B2).
  At the floor their ankles read 0.2–0.3 m inside.
- With the floor projection, the outcome stage found 24 / 28 / 3 kitchen-fault candidates (O / D / W); at 8 cm,
  8 / 9 / 2.
- The rest are of three kinds:
  - a foot in the air or on its toes (Daytona 56.24, 46.86): its ankle stands higher than the key;
  - an ankle keypoint on a hidden leg's calf or a partner's leg, with confidence .85–.95 (32417, 35785);
  - feet really inside the kitchen while the ball had bounced (747.36: B2 two steps in, a dink after a bounce the
    detector missed, so the shot reads as a volley).
- Three of Daytona's floor-projected faults (412.88, 713.05, 747.36) lie 5–16 s before their rally's end, with both
  teams hitting after them. A fault ends the rally, so those were none.
- I found no defensible threshold to tell a raised foot from a planted one: image stillness overlaps (planted 0.5–2 px
  per frame, raised 2–6 px). So none was added.

**Simulator (A + B; the D-SYN gates in the summary).**
- `end_change_match`: rallies 42 → 43, one of them inferred, but not at a missed rally (note d).
- Winners 34 → 37/43, two-bounce 13 → 14/18; parity (4/4, 2/12) and finals as A; kitchen 8 → 7/9 (note b).
- The B variants on the way (same scenario, in the order of the iteration table): rallies 46, 43, 44, 44, 43, 43.
  Parity false alarms were 2/12 in every variant measured to the end, and 4/12 with the reviewer's `unknown`-end rule
  (Question 39).

**Iterations (D-PUB Daytona with A's S2 models; winner per point from `pub_score`)**

| B variant | inferred O / D | kitchen O / D / W | no winner D | one per point D | winner D |
|---|---|---|---|---|---|
| serve sequence, floor ankles | 6 / 4 | 7 / 10 / 1 | 4 | .848 | 26/41 |
| + ankle height, server identity | 2 / 5 | 3 / 7 / 2 | 6 | .848 | 23/41 |
| + play-on rule | 2 / 8 | 2 / 1 / 0 | 9 | **.758 (gate breach)** | 23/41 |
| + inference only between two seen serves | 1 / 1 | 2 / 1 / 0 | 16 | .879 | 18/41 |
| + decoded end stands when the serve contradicts both | 2 / 1 | 3 / 1 / 0 | 13 | .879 | 21/41 |
| + review fixes: `unknown` ends never stand, no inference after a resync, ankle 0.09 | 1 / 1 | 3 / 1 / 0 | 14 | .879 | 20/41 |
| the same, with the ball's `unknown` end standing again (shipped) | 2 / 1 | 3 / 1 / 0 | 13 | .879 | 21/41 |

- In the third variant, none of Daytona's 8 inferred points was at its one truly missed point (626–643 s, the only
  point with no decoded rally). One sat in a 1.5-s gap, and four sat inside points that already had a rally. The
  inferences came from wrong serve reads and an engine state built on unseen serves, not from missed points. So B
  infers only between two seen serves.

**D-PUB (A + B, LOCO)**

| Clip | Rallies (inferred) | Kitchen faults | `score_mismatch` | parity ok / false / none | Score |
|---|---|---|---|---|---|
| Orlando | 63 (2) | 3 | 52 | 34 / 25 / 4 | 11–8 (complete), 3–3 |
| Daytona | 52 (1) | 1 | 46 | 21 / 29 / 2 | 6–8 |
| women (rally to 21) | 35 (0) | 0 | 30 | 16 / 19 / 0 | 19–11 |

- Daytona winner per point 25 → 21/41; given the point's rally has a winner, 21/30 = .700. Server 20/27 → 15/22.
  `pub_score` .878 / .879 / .05 (PASS). The dev set equals A's: B moves no contact event.
- The server count falls because B never names a server after an unseen serve.
- The winner, point by point, A → B: 6 gained (123.6, 279.4, 306.6, 374.1, 858.1, 890.1), 10 lost.
  - 11 of the 41 points have no winner in B. 8 of them A had right (137.0, 171.7, 395.4, 462.0, 580.7, 728.3, 776.0,
    804.8).
    - Their rally has no ball-based end, and the next serve's server is unknown.
    - At server 1 the serving team serves next whoever wins, so only the server's identity tells. A named him from
      court positions, which Answer 34 rules out.
    - In A, two of these were foot-point kitchen faults (395.4, 580.7) and one a two-bounce fault (804.8).
  - 2 flip: 319.1, and 350.0, an ankle kitchen fault (A1 at 348.97: both ankles 0.1–0.3 m inside at the ankle's
    height, still for 12 frames).
- Women: winner 16/36 = .444 (rally scoring); round 1 9/36 was a side-out run.

## Own sample (`docs/M4_ROUND2_AUDIT.jsonl`; QC_PROTOCOL 3d, fresh seeds 20261242 / 20261252)
**How it was drawn and judged**
- Drawn on the final LOCO runs (`runs/m4r2/loco`, `cc9ec2f`): 60 hits and 20 bounces per roster clip, 30 + 10 for
  women; up to 30 windows inside rallies and 10 outside per roster clip. Only ±15 frames of QC audit events are
  excluded.
- Seeds: precision 20261242 / 43 / 44, windows 20261252 / 53 / 54 (Orlando / Daytona / women).
- Daytona has 8 inside windows short (22 drawn): that is all its rallies allow with the spacing.
- Seven judges (subagents, images only, no tables), round 1's brief. Every precision item and window is decided; no
  precision item is `unclear` (the windows' unclear details are listed below).
- The ledger has 272 rows, sha256 `b16d472b…`; the export checks the draw from the seeds and the table hashes.

| | Orlando | Daytona | women |
|---|---|---|---|
| hits true / false / dead / unclear | 56 / 3 / 1 / 0 | 52 / 6 / 2 / 0 | 20 / 10 / 0 / 0 |
| in-play hit precision | .949 [.861, .983] | .897 [.793, .952] | .667 [.487, .807] |
| hits, dead time false (AC-4.5) | .933 [.841, .974] | .867 [.758, .931] | .667 |
| bounces true / false / dead / unclear | 16 / 0 / 4 / 0 | 16 / 0 / 4 / 0 | 9 / 0 / 1 / 0 |
| in-play bounce precision | 1.000 [.805, 1.000] | 1.000 [.805, 1.000] | 1.000 [.698, 1.000] |
| bounces, dead time false (AC-4.5) | .810 [.594, .925] | .802 [.585, .921] | .915 |
| hitter | 54 / 56 = .964 | 48 / 52 = .923 | 17 / 20 |
| recall inside | 63 / 75 = .840 [.741, .906] | 50 / 66 = .758 [.642, .845] | — |
| recall pooled (outside) | 63 / 79 = .797 [.696, .871] (0 / 4) | 50 / 70 = .714 [.599, .807] (0 / 4) | — |

**Never worse (3d, paired first)**
- The baselines are ACCEPTANCE's: AC-4.6 never worse than M3 round 10, and AC-4.5's from the M3 closing.
- `runs/m4r2/paired_check.py runs/m3r10/loco` pairs each sampled error with round 10's final LOCO build. Round 1's
  build emits the same events on this sample.

| Measure | Baseline | Round 2 | By the sample rule | Paired with the baseline build |
|---|---|---|---|---|
| AC-4.6 in-play hit precision O / D | .986 / .858 | .949 [.861, .983] / .897 | Orlando worse (upper .983) | all 3 false hits and the dead one emitted by round 10 too: **not a breach** |
| AC-4.6 in-play bounce precision O / D | 1.000 / .900 | 1.000 / 1.000 | not worse | — |
| AC-4.6 hitter Daytona | .887 | .923 | not worse | — |
| AC-4.6 recall pooled O / D | .766 / .778 | .797 / .714 [.599, .807] | not worse | 4 contacts round 10 found are missed now: OR42W34 ×2 (a serve or a ball between points), OR42W38, DA42W11 (the half-volley sharing an event with a bounce) |
| AC-4.6 retention (dev, paired) | 172/216 | 173/216 | not worse | — |
| AC-4.5 hits, dead time false O / D | .965 / .818 | .933 [.841, .974] / .867 | not worse | Daytona's 8 false or dead hits all emitted by round 10 too |
| AC-4.5 bounces, dead time false O / D | .952 / .849 | **.810 [.594, .925]** / .802 [.585, .921] | **Orlando worse** (upper .925); Daytona not worse | Orlando: 3 of its 4 dead bounces repeat round 10, **OR42P071 is new: a breach by the letter**. Daytona: 2 of its 4 are new (DA42P009, P078) |
| AC-4.5 dead-time contacts (dev, paired) | 22/81 | 22/81 | not worse | — |

- **OR42P071.** A's scorer opens a 2.5-s rally (774.4–776.8 s) on a ball dribbling at red's feet just after a point;
  round 10 had no rally there.
  - It is the dead time at a rally's edge (F-v2-41). The paired dev set's dead-time contacts stay 22/81, so only this
    sample shows it.
  - By 3d's letter, an AC-4.5 guard of Part A is breached. Whether that returns A is QC's call (Question 40). I did
    not change the scorer after the sample.
- Against M4 round 1, the same pairing holds: Daytona's recall .714 is below round 1's .812 at its upper bound .807.
  On the pair, one contact round 1 found is missed now (DA42W11).
- Women: 2 of its 10 false hits are new (WO42P012, P040); 8 were emitted by round 10 too.
- Unclear details in the windows, which recall does not count: Orlando 12, Daytona 28 (25 of them in its 22 inside
  windows: a ball hidden at the net or by a player, contacts at the window's edges).
- The judges' hardest calls:
  - Orlando: P002 (a hidden volley ±5 frames away), P020, W34 (a serve or a ball between points);
  - Daytona: P006 / P016 (balls passing behind heads), P011 / P018 (serves, not feeds), W11 (one event on a bounce
    and a half-volley 2 frames apart: found as the bounce, the half-volley missed);
  - women: P028 (a block 3.5–4.5 frames before the event).

## Tests, budgets, runtime
- Unit: 513 passed (A + B). A alone: 507 passes and no failure, error or skip mark (`-qq` printed no summary line).
  `test_outcome.py`: 15 passed after the last change.
- AC-4.1 `test_score.py`: 82 / 82.
- Acceptance (`-n 6 --dist loadfile`, 45 min, at `cc9ec2f`; `runs/m4r2/acceptance.log`): 249 passed, **6 failed**, 61
  skipped (round 1: 11 failed).
  - Now passing: AC-4.2 rally count and shot idx, both AC-4.6 simulator recalls, and AC-3.1b clean.
  - Failing, `test_m4.py`: rally winner (the test first requires all 43 true rallies paired: 40), shot type
    (.222), two-bounce (14/18), final scores (0/3), parity (false alarms 2/12 = .167 > .10), kitchen (7/9).
- Budgets (`keys.py`): ball + event + contact 1,500 (cap 1,500); decoder + point 518 (cap 520); scorer 160 (cap 250);
  outcome 402 (cap 450); `rally:` 7 / 8, `pose:` 6 / 6, `rules:` 3 / 4, `scorer:` 1 / 4 keys.
- Stage runtime, final run on an idle PC (`run.json › ball_events_seconds`): Orlando 127.1, Daytona 140.4, women
  **79.4 s** (guard ≤ 132 s; round 1 119.2 / 129.3 / 73.5).
- Players: byte-identical before and after every final run (sha256 458ae1e7…, f764a1ce…, 04a318c5…; `runs/m4r2/final_loco.log`).
- Final LOCO runs (`pba reanalyze` at `cc9ec2f`, `runs/m4r2/loco`, `runs/m4r2/final_all.sh loco`):
  - events, rallies and shots are identical to the trial runs above;
  - dev set 173/216, 22/81, 13/52; `pub_score` Daytona .878 / .879 / .05 PASS, winner 21/41, server 15/22;
    women .351 / .543, winner 16/36 (rally scoring to 21);
  - crossings explained .946 / .881 / .750 → .933 / .869 / .727, AC-3.5b PASS (Orlando 70 of 74 → 70 of 75; Daytona
    74 → 73 of 84; women 9 of 12 → 8 of 11);
  - `pub_rallies` serve from behind: Orlando .862 → .891, Daytona .660 → .674 (the round-7 gate .90 stays
    short); the inferred rows do not change it (with them and without them, the same).

## Reviews
- A (diff-reviewer, staged diff): nothing blocking.
  - Fixed: three wording errors (the corpus comment, `sim_corpus`'s scenario comment, the README's generator count).
  - Kept, with reasons:
    - The fit scores the simulator with the product's heads (D-PUB base). That is how the decoder sees simulator
      streams, and the brief keeps the D-PUB term everywhere.
    - The "dead before" label marks a rally's first candidate, not its serve. A stray candidate up to 3 frames before
      a serve gets a label no path satisfies (10 of 205 simulator rallies), and the fit charges it to label noise.
      The fitted constants are not in use.
  - Not added: unit tests for `sim_corpus.truth()` and for `run.json`'s `scorer_config_exempt`.
- B (diff-reviewer, working tree; a second pass checked the fixes): 3 HIGH, 4 MEDIUM, 2 LOW.
  - Fixed:
    - `pba reanalyze` took the format from `run.json`, so women's final run would have been side-out to 11. It now
      takes the config's (`with_config_format`), with a CLI test.
    - A fallback homography has no ray, and the ankle projection crashed on it. Ankles now go only through a full
      camera, and are unseen otherwise.
    - A point was inferred after a serve out of step, from the server number the engine assumed. No longer; with a
      test.
    - The ankle height came from the simulator's constant. Now it is anthropometric (0.09 m).
    - Renumbering by time shifted the ids that corrections refer to. Decoded ids are now kept, and inferred rows get
      no `rally_end` event and no identity check.
    - Dead code and a docstring.
  - Tried and reverted: "an `unknown` end never stands against the serve". It discarded the ball's own end (one bounce
    in, no return): D-SYN parity false alarms 2 → 4/12, Daytona winner 21 → 20/41. Question 39 asks QC. Note that
    `test_the_balls_end_stands_against_a_serve…` pins the shipped reading until QC answers.
  - Checked: the reviewer expected `pub_rallies.py` to count inferred rows as rallies failing "serve from behind".
    With them and without them it gives the same numbers ("Tests").
  - Open: the momentum window is mostly unseen by pose (Question 38).

## What is not verified
- Kitchen faults on D-PUB have no truth beyond the overlay's winners. Raised feet and keypoints on hidden legs still
  make false ones, and so do feet in the kitchen after an undetected bounce (the volley flag).
- On the simulator, B's kitchen rule is untested: the harness passes no pose.
- The inferred-point rule is tested on units and the simulator. On D-PUB it fires 3 times, without truth. On the
  simulator its one inference is not at a missed rally (note d).
- Seed 201's early game end is explained only as accumulated wrong winners; I did not trace which A change moves it.
- The window judges estimate missed contacts' frames from 10-frame sequence spacing (±3–5 frames).
