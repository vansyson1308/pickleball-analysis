# M3 round 10 builder evidence

**A learned contact scorer replaces the decoder's hand-tuned emission costs. Measured leave one clip out, it cuts dead
time by a third and false events by half, but keeps fewer true contacts. Recall, retention, the Daytona hitter, AC-3.1b and
the women's stage runtime of the final run stay short of their gates; under D23 they move to M4 AC-4.6.**

| Measure | Round 10 | Round 9 | Gate |
|---|---|---|---|
| Audited dead-time contacts emitted | 22/81 | 33/81 | M4 ≤ 5 |
| Other false events still emitted | 13/52 | 26/52 | — |
| Retention, pooled | .797 | .866 | .95 |
| Recall, Orlando / Daytona | .766 / .778 | .803 / .687 | .85 |
| In-play hit precision, Orlando / Daytona | .986 / .858 | .853 / .804 | .85 |
| In-play bounce precision, Orlando / Daytona | 1.000 / .900 | .938 / 1.000 | .90 |
| Hitter, Orlando / Daytona | .985 / .887 | .978 / .911 | .90 |

Recall and precision come from my own sample. Round 9's sample was a different draw, so those columns are not a paired
change.

The other gates hold: `pub_score` Daytona, crossings, no events outside rallies, AC-3.0b/c, AC-3.1, AC-3.5a, identical
players, budgets. Per event, the scorer is a better judge of "is this play" than of "which candidate". Commits: `ceef487`
(scorer and decoder) and `9a07a5f` (corpus-label fix, the v10 models).

## Hypothesis

Round 9 lost 29 of the 217 audited true hits. A candidate sat within three frames of 25 of them: 17 paddle candidates outside a
decoded rally, eight inside one. The decoder drops candidates it was offered. **Hypothesis:** a scorer learned from the
verified corpus chooses better than the hand-tuned emission costs. One change, measured leave one clip out (LOCO).

## What was built (commit `ceef487`)

**Scorer** (`pickleball_analysis/events/scorer.py`, 169 lines). Every contact candidate gets two probabilities:
P(type ∈ paddle / floor / none) and P(in play). The scorer reads 34 features the pipeline already computes:

- 2-D kind and confidence
- `contacts.parquet` evidence: turn, smoothness, ground point and sigma, paddle distance, depth checks, next bounce
- pose: wrist distance and speed, beyond the paddle
- ball image speed around the contact
- serve-setup membership

Image rates are in nearest-person heights per second, so they do not depend on resolution or depth. Missing evidence is set
to the training median and flagged. Each head is boosted depth-2 trees: one vs rest for the type, then normalised. The model
is plain JSON read with numpy (`scorer_model.json`, 42.7 kB, shipped as package data). The feature caps in metres, seconds and m/s are recorded in the
model, and a model with other features or caps is refused.

**Decoder** (`rally_decode.py`, 377 lines). Emission cost = −log of the probabilities:

- P(play) is evidence on the decoder state: live vs dead.
- P(type) is evidence on the label: hit, bounce or none.
- hit = −log(P(play)·P(paddle)) + log(1−P(play)). Bounce is the same with P(floor), and live-none the same with P(none).
- Dead-none costs 0.

The rules stay: alternation, crossings, bounces per side, serve setups and start codes, lost ball, one rally per point.

The scorer replaces these hand-tuned emissions, which are removed:

- `hit_votes` (pose votes)
- `TIE`
- `liveness` (ball speed as a live / dead weight)
- the floor-for-free term
- the config keys `rally.live_hps` and `pose.in_hand`

Config: `scorer.model` (1 key). One decoder fix rides along: every point boundary now opens its rally, even when the block
before it ended live. It changes nothing on D-PUB (v8 with and without it are identical). It fixes a scripted unit case.

**Training** (`tools/train_contact_scorer.py`). Seed 20261121. Hyperparameters are chosen by grouped 5-fold cross-validation
inside the training clips only: ensemble size 50 / 100 / 200, with 120-s time blocks as groups. Every row also enters with its
pose masked, at weight 0.5, because the simulator has no pose. Tree thresholds sit midway between the data values they
separate. Floats are rounded to 9 significant digits. The model records:

- hashes of the input columns the scorer reads, the ball table and the detections
- the corpus hash

Retraining the shipped model reproduces it byte for byte on this Windows machine (checked for v8, v9 and v10). It has not
been checked on Linux. The LOCO models, the three training logs
and the reproduction commands are in `tools/scorer_loco/`.

## Corpus

Corpus sources:

- QC's audits of rounds 3–9 (`events`)
- QC's blind re-judgements of builder items. QC's verdict wins, unless QC's note lets the builder's verdict stand. An item QC
  found unclear leaves.
- the builder's round-9 ledger
- the builder's round 7–8 samples and windows, exported to `docs/M3_BUILDER_SAMPLES_R7_R8.jsonl` (478 rows) so they can be
  rebuilt

The labels come from these rules:

- A verdict gives the item's true type and play status.
- A miss-check window gives its typed found and missed contacts.
- Every candidate inside an outside-rally window is dead.
- A note that names dead time or a ball in the hand gives dead or none.
- A non-contact is labelled in play only on positive evidence: between the first and last contacts of play of a judged
  window, or by a note that names a real contact or a ball in flight.
- Each item is matched to the nearest round-9 candidate (`runs/m3r9/final`) within ±3 frames. Each label of a candidate
  (type, play) comes from the first item that gives it; QC audits come first. A later item only fills an open label; its
  disagreements are counted. Items without a label claim nothing: 5 on Orlando, 8 on
  Daytona and 13 on women.

**Known label errors (not retrained for).**

- Daytona f10241 is labelled in play, but the builder's round-8 sample judged it dead.
  - `rejudged()` keys QC's re-judgements by clip and frame. QC's round-7 re-judgement of another sample at the same frame
    replaces the round-8 verdict.
  - That re-judgement had only Y / N / U, so no dead option, and its note names a bounce.
- Four QC false events of rounds 3–5 have no dead-time field: Orlando 23156 and 4953, Daytona 47889 and 36897. They are
  labelled in play only because their notes name no dead time.

| Clip | Candidates | Items | Matched labels | Unmatched | 2nd item on a candidate (disagreeing) | Type rows paddle / floor / none | Play rows in / dead |
|---|---:|---:|---:|---:|---:|---|---|
| Orlando | 1,065 | 684 | 469 | 8 | 172 (14) | 224 / 126 / 48 | 349 / 108 |
| Daytona | 902 | 632 | 430 | 15 | 158 (17) | 223 / 96 / 42 | 348 / 66 |
| Women (never trained) | 928 | 78 | 65 | 0 | 0 | 31 / 20 / 10 | 50 / 7 |

## Leave one clip out

Orlando runs with the model trained on Daytona's corpus, and Daytona with Orlando's. Women runs with the Orlando + Daytona
model, which is also the shipped one. Held-out log-loss and accuracy are on the evaluation clip's corpus rows, from the
rounded model as written:

| Model | Trained on | CV choice type / play | Held out on | Type accuracy (log-loss) | Play log-loss |
|---|---|---|---|---|---|
| `scorer_daytona.json` | Daytona | 50 / 50 trees | Orlando | .849 (.494), 398 rows | .434, 457 rows |
| `scorer_orlando.json` | Orlando | 100 / 50 | Daytona | .881 (.404), 361 rows | .332, 414 rows |
| `scorer_model.json` | Orlando + Daytona | 100 / 100 | women | .885 (.505), 61 rows | .448, 57 rows |

The type head beats the 2-D kind read directly (paddle, floor, anything else none) by 3.7–6.5 points on held-out rows
(`runs/m3r10/kind_only.log`):

| Held-out clip | Type head | Kind only |
|---|---|---|
| Orlando | .849 | .812 |
| Daytona | .881 | .842 |
| Women | .885 | .820 |

The play head adds information the decoder did not have.

## Iterations and what was seen

Every variant was decoded LOCO on the frozen round-9 candidates (`runs/m3r10/redecode.py`), then scored on the dev set and
`pub_score`.

**Disclosure.** I saw these held-out numbers after every variant, and they informed which changes I kept. Each feature
removal was decided on grouped CV inside each training clip (`trees_cv.py`, `ablate_cv.py`, run on both clips) and on Q15 or
robustness. The table below is still not blind model selection, and QC should read the LOCO numbers with that in mind. No
threshold was tuned to a gate.

The table columns are:

- Retention: audited true hits emitted.
- Dead: audited dead-time contacts with any event.
- Other false: audited false contacts emitted.
- Bounces: audited true bounces emitted.
- `pub_score`: end matched / one rally per point / dead events per point.

| Variant | Change (why) | Retention | Dead | Other false | Bounces | Hitter | `pub_score` Daytona | `pub_score` women |
|---|---|---|---|---|---|---|---|---|
| round 9 | hand-tuned emissions | 188/217 .866 | 33/81 | 26/52 | 64/87 | 176/184 | .927 / .818 / .07 | .405 / .400 / .14 |
| v1 | LR, 40 features incl. players' relaxing after the contact, players' motion, candidate timing | .793 | 21 | 18 | 54 | 163/169 | .878 / .848 / .10 | .378 / .600 / .19 |
| v2 | `relaxed` removed (Q15: players after a contact never decide it) | .779 | 22 | 17 | 54 | 160/166 | .854 / .818 / .10 | .351 / .571 / .00 |
| v3 | emission factorised as above (P(play) on the state, not on every label) | .816 | 26 | 18 | 57 | 167/174 | .829 / .788 / .05 | .486 / .686 / .03 |
| v4 | boosted depth-2 trees instead of LR (CV log-loss lower in both clips) | .825 | 21 | 15 | 52 | 167/175 | .878 / .818 / .07 | .297 / .486 / .08 |
| v5 | players' motion removed (no CV gain; still players on the simulator) | .816 | 21 | 15 | 54 | 166/173 | .878 / .848 / .07 | .270 / .514 / .08 |
| v6 | candidate timing (gaps, density) removed (sparse on the simulator) | .811 | 21 | 14 | 55 | 165/172 | .902 / .818 / .05 | .351 / .657 / .03 |
| v7 | review 1: corpus note rules, QC re-judgements, turn in person heights, caps | .751 | 20 | 13 | 48 | 153/160 | .878 / .818 / .02 | .270 / .571 / .03 |
| v8 | fix: tree thresholds at midpoints (rounding bug, below) | .816 | 22 | 14 | 54 | 166/173 | .902 / .848 / .02 | .351 / .629 / .08 |
| v9 | review 2: "verdict stands" honoured, input hashes | .816 | 22 | 14 | 54 | 166/173 | .902 / .818 / .02 | .324 / .629 / .08 |
| **v10 (shipped)** | review 3, two corpus-label bugs (below) | 173/217 .797 | 22/81 | 13/52 | 53/87 | 162/169 | .902 / .818 / .02 | .297 / .600 / .03 |

**Review 3 and v10.** The diff review of `ceef487` found two labelling bugs in the trainer:

1. A non-contact inside a rally was never labelled in play. The play head could learn "looks like no contact means dead time".
2. The first item matched to a candidate kept it even when it carried no label.

The v10 fix labels a non-contact in play only on positive evidence:

- it lies between the first and last contacts of play in a judged window, or
- a false, not-dead verdict's note names a real contact or a ball in flight.

The fix also:

- adds three dead-time phrases the notes use ("dead ball", "dead-time", "before the serve")
- stops label-less items from claiming a candidate
- lets a later item fill a label the first left open

I wrote down that v10 would ship whatever its numbers before seeing them (`runs/m3r10/plan.md`), because it is a correctness fix. It adds about 16 in-play rows per clip. Its LOCO numbers are slightly lower than v9's, so the label bug was not what cost the hits.

Two runs are not in the table:

- **v7a** was a diagnosis: v7 with turn in pixels/s. It scored .774, which showed that turn was not v7's problem.
- **v8 without the boundary fix** gives the same numbers on every column.

**The rounding bug (v7).** The JSON keeps 9 significant digits. A tree threshold that sits exactly on a data value flips the
split for every row at that value, once the value is rounded. In-sample type accuracy of the shipped model fell from .92 to
.53. The fix puts each threshold midway between the two data values it separates. `test_scorer.py` has a case on tied
long-decimal data that fails under the old rule.

## The hypothesis checked per event

This compares round 9 with v10 on the frozen candidates, key by key (`tools/dev_eval.py --csv`, `runs/m3r10/lost.py`,
`runs/m3r10/span.py`):

- **Hits gained: 5** of the 29 round 9 lost (F138, J7O08, J7O14, J7D01, K8O40), all inside a rally.
- **Hits lost: 20** that round 9 kept.
  - **13 are outside the decoded rallies**, most of them with a confident candidate. P(paddle) / P(play) are .97 / .89 (E3),
    .95 / .87 (J7O26), .97 / .71 (E20) and .77 / .76 (K8D23). Three mechanisms:
    - **A rally opens at a later candidate.** E3: B2 has two paddle candidates 12 frames apart at the serve; the scorer
      prefers the later one (P(play) .95 vs .89), and the true contact is outside ±3 frames.
    - **A short rally is not opened.** J7O26: a serve and its bounce, 0.75 s. The bounce has P(play) .43, and the serve's
      −1.86 does not pay for opening a rally.
    - **A rally closes before its last hit.** E20: a final hit at −0.86 is dropped.
  - **The other 7 are inside a rally:**
    - four have a low P(paddle): G508 .25, H655 .33, J7D48 .31, F184 .56
    - one is retyped a bounce (J7D33)
    - two lose to the alternation rules: J7D50 at .92 / .87, K8O41 at P(play) .21
- **Bounces:** 12 lost, 1 gained.
- **Dead-time contacts:** 12 dropped, 1 added. **Other false contacts:** 13 dropped, none added.

The scorer is a better judge of "is this play": dead and false emissions fall by a third to a half. It is not a better judge of
which candidate to emit. Its evidence at rally edges is weaker than the hand-tuned costs were:

- Calibrated log-odds are a few nats. The decoder's transition costs (missed contact, rally start and end) were sized
  together with the old emissions.
- Retuning those globally would be the threshold tuning AGENTS.md forbids (Question 28).
- A scorer timing feature for twin candidates (gaps) was removed in v6 for simulator robustness.

The hypothesis is **not supported** for retention. It is supported for dead time.

## Final LOCO runs (`pba reanalyze`, commit `9a07a5f`)

`runs/m3r10/final_all.sh loco` makes fresh copies of the frozen D-PUB runs: the saved detections hard-linked, and the frozen
round-6 pose. It then runs `pba reanalyze` one clip after another, each with a one-key config naming its LOCO model:

| Clip | Model |
|---|---|
| Orlando | `scorer_daytona.json` |
| Daytona | `scorer_orlando.json` |
| Women | `scorer_model.json` |

Every QC probe follows. On the frozen candidates the dev numbers are identical to the v10 decode.

| Gate / measure | Orlando | Daytona | Women (reported) | Target | Round 9 |
|---|---|---|---|---|---|
| Crossings explained | .946 (70/74) | .881 (74/84) | .727 (8/11) | .85 / .85 / .53 | .932 / .889 / .733 |
| Hit / bounce events outside every rally | 0 | 0 | 0 | 0 | 0 / 0 / 0 |
| `pub_score` end matched / one rally per point / dead events per point | — | **.902 / .818 / .02 PASS** | .297 / .600 / .03 | ≥ .85 / ≥ .80 / ≤ .10 | .927 / .818 / .07; women .405 / .400 / .14 |
| AC-3.5a possible contacts | PASS | PASS | PASS | PASS | PASS |
| AC-3.0b / AC-3.0c (ball) | PASS / PASS | PASS / PASS | — | PASS | PASS |
| `players.parquet` | byte-identical | byte-identical | byte-identical | identical | — |
| Rallies decoded | 63 | 52 | 36 | — | 65 / 56 / 53 |
| Hits / bounces emitted | 286 / 194 | 315 / 219 | 110 / 67 | — | — |
| `pub_rallies` serve from behind / serve lands (reported) | .877 / .754 | .660 / .617 | .457 / .200 | — | .881 / .729, .706 / .569, .558 / .154 |

**Dev set, LOCO, QC audits rounds 3–9** (round 9's audit holds only re-judgements, so the events are those of
rounds 3–8) (`tools/dev_eval.py runs/m3r10/loco`):

| Measure | Round 10 | Target | Round 9 |
|---|---|---|---|
| Retention pooled | **173/217 = .797** | .95 | 188/217 .866 |
| Retention by clip, Orlando / Daytona / women | 71/93 / 92/105 / 10/19 | — | 78/93 / 97/105 / 13/19 |
| Retention by audit round, 3 / 4 / 4b / 5 / 6 / 7 / 8 | .643 / .833 / .538 / .722 / .848 / .810 / .915 | — | — |
| Audited dead-time contacts emitted as any event (M4 AC-4.5) | **22/81** | ≤ 5 | 33/81 |
| QC-flagged dead-time contacts among those | 14/38 | — | 22/38 |
| Other false events still emitted as their type | 13/52 | — | 26/52 |
| True bounces retained | 53/87 | — | 64/87 |
| Retained hits with the right hitter | 162/169 | — | 176/184 |

**Budgets** (`qc/probes/m3/keys.py`: OK):

| Budget | Now | Cap |
|---|---|---|
| Ball + event code | 1,500 lines | 1,500 |
| Point segmentation + decoder | 500 lines | 520 |
| Contact scorer | 137 counted lines | 250 |
| `scorer:` keys | 1 | 4 |
| `rally:` / `pose:` keys | 7 / 5 | 8 / 6 |
| Ball and contact keys | 27 | 28 |

**Runtime of the ball + event stage** (`run.json › ball_events_seconds`, W budget 185 / 305 / 132 s):

| Run | Orlando | Daytona | Women |
|---|---|---|---|
| Final LOCO runs, back to back (10:09–10:58) | 173.3 | 214.6 | **146.4, over** |
| Women again: a rerun with small scripts alongside, a profiled run with two renders, two runs while eight judges worked | — | — | 203.4, 285.3, 304.5, 203.3 |
| Women, idle machine, five runs | — | — | **74.4, 72.1, 72.0, 69.9, 71.2** |
| Round 9 final (its hand-back) | 145.0 | 154.2 | 93.3 |
| Round 9 code (`0271515` worktree) now, women, idle, paired | — | — | 88.6 (numba compiling into a fresh cache), 72.3; round 10 right after: 70.3 |

**The gate's measurement is the final run, and on it women is over budget: FAIL** (146.4 s, budget 132 s). The code is not
slower than round 9's:

- On an idle machine, the round-9 and round-10 code take the same time (72.3 and 70.3 s, run back to back).
- Every women run checked gave byte-identical events. Under load (renders, the profiler, eight judges opening images) the
  same run took up to 4× as long.
- The 203.4 s rerun had only small scripts alongside, and I cannot explain it.
- Profiled, the decoder is about 20 % of the stage. The scorer's features take 0.4 s.
- The round-9 decoder is slower than round 10's on the same inputs: 40–45 s against 17–19 s, both measured under the
  same load.

I do not know what loaded the machine during the final run. QC re-measures on L.

Several figures here and below come from outputs that the cleanup deleted or a later run overwrote. They are copied, with
times, into `runs/m3r10/evidence_notes.md` on the builder's PC:

- the 285.3 / 304.5 / 203.3 s runs
- the profile
- the decoder timings
- the five `cmp` checks
- the shipped model's crossings
- the simulator P(play) quantiles

## Simulator

AC-3.1 (bounce F1 ≥ 0.89) passes. **AC-3.1b fails** on hit recall over the `end_change_match` script (293 hits, ±3 frames).

| Stream | Precision, round 9 → 10 | Recall, round 9 → 10 | Gate (recall / precision) | Round 10 tp / fp / fn |
|---|---|---|---|---|
| `clean` | .946 → .989 | .956 → .901 | .92 / .92 | 264 / 3 / 29 |
| `weak_detector` | .910 → .966 | .863 → .765 | .80 / .85 | 224 / 8 / 69 |

These are the v10 models (`runs/m3r10/ac31_v10.log`). At v9 the same counts were 263 / 3 / 30 and 221 / 9 / 72.

The `sim-diagnose` agent took apart the 25 `clean` false negatives of an earlier trees variant. That variant still had the
players' motion and timing features:

| Cause | Count |
|---|---:|
| no candidate | 7 |
| outside a rally | 4 |
| low P(paddle) | 3 |
| low P(play) | 3 |
| no hit option on a floor candidate | 3 |
| rule conflict | 2 |
| other | 3 |

The simulator's candidate stream is sparse and its players are still. A scorer trained on D-PUB is conservative there:
simulator true hits get a median P(play) of .85, against .95 on Daytona (`runs/m3r10/evidence_notes.md`). Removing the players' motion (v5) and the timing
features (v6) did not close the gap: clean recall was .898 at v9 (263 / 3 / 30). This is a domain gap between the simulator and the corpus. I report it
and did not tune to it (Question 26).

## Builder verification sample (on the LOCO runs)

[237 sampled items](M3_ROUND10_AUDIT.jsonl): 160 precision items and 77 windows. The ledger has round 9's fields, plus `stratum` and
`weight`. Two optional round-9 window fields are not recorded this round: `contacts` and `miss_clock_proximity`. It is UTF-8 with LF line ends, SHA256
`591f43d7e479337f4bf63712cb5e0d03c6ddc2bc5d59ae8104a76a0462fb6881`. `runs/m3r10/export_audit.py` checks the ledger against
the final tables: it redraws the sample from the seeds and checks the four table hashes.

**Draw.**

- **Seeds:** precision 20261210 (Orlando) and 20261211 (Daytona); windows 20261220 and 20261221.
- **Eligible events:** outside the first 20 s, the overlays, inserts, outros and end changes, and at least 15 frames from
  every earlier audited frame.
- **The fresh pool ran out** (Question 31). At 15 frames from every earlier QC and builder item, 45 (Orlando) and 42
  (Daytona) hits are left.
  - **Fresh stratum:** I judged it whole (a census).
  - **Reused stratum:** the other 15 / 18 hits, drawn by confidence tertile from hits that are clear of QC's audits but lie
    near my earlier samples. Each item carries the weight of its cell (eligible ÷ sampled).
- **Bounces:** 20 per clip from the fresh pool (81 / 67 eligible), by tertile, as in round 9.
- **Windows:** 30 inside and 10 outside on Orlando. Daytona has only 27 disjoint 2-s windows wholly inside its shorter
  rallies, so it has 27 inside and 10 outside.

**Judges.** Eight fresh agents judged the images blind: no tables, manifest, earlier verdicts or audits. One per clip took
the 80 precision items, three per clip the windows, all with the rules of QC_PROTOCOL 3b / 3d
(`runs/m3r10/judge_brief.md`).

- Every precision item's context strip was opened. On Orlando, 29 needed the larger strip.
- Every window's strobe and its 13 source frames were opened.

QC's blind re-judge of ≥ 24 items is the check on these judges.

Each cell gives raw, weighted [95% Wilson interval on the effective sample size]. "Dead false" counts dead-time events as
false (M4 AC-4.5).

| Clip / contact | True / false / dead / unclear | In-play precision | Precision, dead false | Hitter |
|---|---|---|---|---|
| Orlando hit | 54 / 2 / 3 / 1 | 54/56 .964, **.986** [.852, .999] | 54/59 .915, .965 [.824, .994] | 52/54 .963, **.985** [.848, .999] |
| Orlando bounce | 19 / 0 / 1 / 0 | 19/19 **1.000** [.831, 1.000] | 19/20 .950, .952 [.766, .992] | — |
| Daytona hit | 53 / 5 / 2 / 0 | 53/58 .914, **.858** [.697, .941] | 53/60 .883, .818 [.654, .914] | 49/53 .925, **.887** [.720, .960] |
| Daytona bounce | 17 / 2 / 1 / 0 | 17/19 .895, **.900** [.692, .973] | 17/20 .850, .849 [.637, .947] | — |

| Clip | Inside windows | Outside windows | All windows (the gate) |
|---|---|---|---|
| Orlando | 59 found, 13 missed: .819 [.715, .891] | 0 found, 5 missed | 59 / 77 **.766** [.660, .847] |
| Daytona | 56 found, 16 missed: .778 [.669, .858] | no contact of play | 56 / 72 **.778** [.669, .858] |

The weighted Daytona hitter estimate falls below .90. Two of its four wrong hitters are in the reused stratum, at a weight of
about 6 each.

Round 9's builder sample was a different draw, so these are not paired changes. Round 9 measured:

| Clip | In-play hit | In-play bounce | Hitter | Recall |
|---|---|---|---|---|
| Orlando | .853 | .938 | .978 | .803 |
| Daytona | .804 | 1.000 | .911 | .687 |

What the judges saw:

- **Orlando's misses outside rallies are whole exchanges never decoded:** an overhead (W32), and a four-at-the-net dink
  exchange of three hits and a bounce (W33).
- **Inside rallies, the misses are mostly:**
  - a soft hit or bounce next to an emitted event (Daytona W13, W15, W19, W21)
  - returns of serve (Orlando W02, Daytona W12)
  - a window with nothing emitted at all (Orlando W08, Daytona W22)
- **False emissions in the windows:** 4 on Orlando and 5 on Daytona.
  - a net-cord ball typed hit (Orlando W30)
  - a pre-serve dribble at a rally's start (Orlando W26)
  - a hit six frames late (Orlando W06)
  - a dead-time exchange inside a decoded rally (Daytona W23: a rolling ball scooped up and tapped back, three events)
- **Precision items:**
  - Dead-time events: 4 on Orlando (pickups, a dribble after a point) and 3 on Daytona (paddle bounces by the bench, a ball
    tapped back between points).
  - False events on Daytona, 7 in all:
    - a ball in straight flight past the ring: hits P029 and P066, bounce P030
    - a ring in the air: P025, P067
    - a floor bounce typed hit: P034
    - a hit 5 frames before the ring: P060

    Three of the five false hits are in the reused stratum, at a weight of about 6.

## The shipped model on the roster clips (reported, not gates)

This is `scorer_model.json`, trained on both roster clips, decoded on the frozen round-9 candidates (`runs/m3r10/shipped_dec`):

| Measure | Shipped model | Round 9 |
|---|---|---|
| Retention | 178/217 = .820 | .866 |
| By clip, Daytona / Orlando / women | 96/105 / 72/93 / 10/19 | 97/105 / 78/93 / 13/19 |
| Audited dead-time contacts emitted | 20/81 | 33/81 |
| QC-flagged dead-time contacts among those | 13/38 | 22/38 |
| Other false events still emitted | 11/52 | 26/52 |
| True bounces | 57/87 | 64/87 |
| Hitter | 165/174 | 176/184 |
| `pub_score` Daytona | .902 / .848 / .02 | .927 / .818 / .07 |
| Crossings, Orlando / Daytona | .932 / .881 | .932 / .889 |

Even on the clips it was trained on, the scorer keeps fewer audited hits than round 9's hand-tuned costs did. The retention
shortfall is in how the decoder uses the probabilities (Question 28), not only in generalising to an unseen clip.

## Gates (D22 / D23), leave one clip out

| Gate | Measured | Target | Verdict |
|---|---|---|---|
| Recall (miss-check windows), Orlando / Daytona | .766 / .778 | ≥ .85 | **FAIL** |
| In-play hit precision | .986 / .858 (raw .964 / .914) | ≥ .85 | PASS |
| In-play bounce precision | 1.000 / .900 (raw 1.000 / .895) | ≥ .90 | PASS (Daytona exactly at the gate) |
| Hitter | .985 / .887 (raw .963 / .925) | ≥ .90 | Orlando PASS, **Daytona FAIL** |
| Retention pooled, rounds 3–9 | .797 | ≥ .95 | **FAIL** |
| `pub_score` Daytona | .902 / .818 / .02 | ≥ .85 / ≥ .80 / ≤ .10 | PASS |
| Crossings | .946 / .881 / .727 | ≥ .85 / .85 / .53 | PASS |
| No event outside a rally | 0 / 0 / 0 | 0 | PASS |
| AC-3.0b / c, AC-3.5a | PASS | PASS | PASS |
| AC-3.1 (simulator bounce F1 ≥ .89) | PASS | PASS | PASS |
| AC-3.1b (simulator hit recall / precision) | clean .901 / .989, weak .765 / .966 | .92 / .92, .80 / .85 | **FAIL** |
| Players byte-identical | yes, all three clips | yes | PASS |
| Runtime, ball + event stage | idle 70–74 s on women (round 9 code 72 s); final run 173 / 215 / 146 under load | ≤ 185 / 305 / 132 | **FAIL** on the final run (women 146.4 > 132); idle reruns 70–74 s |
| Budgets | 1,500 / 1,500; 500 / 520; scorer 137 / 250, 1 / 4 keys | caps | PASS |
| M4 AC-4.5, reported: precision with dead time false | hits .965 / .818, bounces .952 / .849; dead-time contacts emitted 22/81 | .85 / .90; ≤ 5 | Orlando meets both precisions, Daytona neither. Daytona bounces .849 are below round 9's .901 (a different draw), against AC-4.5's "never worse than round 9". Dead-time count **FAIL** |

Under D23 the gates still short become M4 exit gate AC-4.6, unchanged in value and never worse than round 10:

- recall
- the Daytona hitter
- retention
- AC-3.1b
- the stage runtime on women (final run)
- AC-4.5's Daytona bounce precision (dead time false), below round 9's point estimate

## Reviews

`diff-reviewer` ran three times.

**1. Before commit A.** Findings, all fixed before the commit:

- The corpus mislabelled "no paddle contact" and "net tape" notes. Negations are now read first.
- QC's re-judgements were ignored.
- The turn was in pixels per second; it is now in person heights.
- The caps were not recorded in the model, and there was no non-finite or empty-clip guard.

The rounding bug was found in the same period.

**2. Before commit A.** Findings, all fixed:

- QC's "verdict stands" was not honoured.
- Input hashes covered the parquet bytes. They now cover the columns used, plus the ball table and the detections.
- The held-out log scored the unrounded model.
- `_height` had no NaN-position guard.

**3. On `ceef487`.**

- Two HIGH corpus-label bugs, fixed in `9a07a5f` (v10).
- The model file was not packaged. Fixed.
- Raw posteriors, the config values not recorded in the model, and the LOCO iteration are disclosed (Questions 29, 32).

The review of the fix found no HIGH. Its MEDIUM findings: the simulator table still showed v9 numbers (fixed), and the
f10241 label (disclosed above).

## Simulator, round 9 → round 10 (every M3 case)

Captured with round 9's read-only plugins (`runs/m3r9/sim/pba_sim_numbers.py`, `pba_extra_numbers.py`). The before values are
round 9's final capture; the after values are in `runs/m3r10/sim/after`.

| Stream and identity mode | Hit precision / recall / F1 | Hitter correct / matched | Bounce F1 | Median landing error (m) | Rallies |
|---|---|---:|---|---|---|
| end_change_match-auto | 0.946/0.956/0.951 → 0.989/0.901/0.943 | 278/280 → 263/264 | 0.912 → 0.900 | 0.034 → 0.033 | 43 → 41 |
| end_change_match-roster | 0.946/0.956/0.951 → 0.989/0.901/0.943 | 278/280 → 263/264 | 0.912 → 0.900 | 0.034 → 0.033 | 43 → 41 |
| high_fps-auto | 0.933/0.955/0.944 → 1.000/0.977/0.989 | 42/42 → 43/43 | 0.946 → 0.973 | 0.034 → 0.032 | 8 |
| high_fps-roster | 0.933/0.955/0.944 → 1.000/0.977/0.989 | 42/42 → 43/43 | 0.946 → 0.973 | 0.034 → 0.032 | 8 |
| weak_detector | 0.910/0.863/0.886 → 0.966/0.765/0.853 | 250/253 → 223/224 | 0.870 → 0.840 | 0.040 → 0.041 | 43 → 40 |

The ball cases are unchanged. Recall / wrong place / stray:

| Case | Values |
|---|---|
| graphic | .956 / .002 / .003 |
| second ball | .956 / .002 / .003 |
| static | .954 / .002 / .003 |
| end change | .978 / .003 / .000 |
| high fps | .956 / .002 / .003 |
| nine games | .962–.987 / .001–.003 / .000 |
| faint candidates | .936 / .020 / .004 |

The flight cases change only through which flights are decoded. On `end_change_match`:

| Measure | Round 9 | Round 10 |
|---|---|---|
| Median apex error (m) | .019 | .018 |
| Max fitted speed (m/s) | 23.89 | 23.37 |
| Speed relative / net clearance / airborne Z / airborne XY | .011 / .018 / .018 / .060 | unchanged |

`high_fps` apex error went .012 → .013.

## Tests, reproducibility, what is not verified

- `ruff check .` and `ruff format --check .`: pass (198 files).
- Unit: **490 passed** in 11 min 33 s (`-n 4`).
- Acceptance (`-n 6 --dist loadfile`): **161 passed, 151 skipped, 2 failed** in 30 min 24 s. The two failures are AC-3.1b
  `clean` and `weak_detector`, reported above (Question 26). Round 9 had 163 passed.
- **Reproducibility.** Each model records its seed (20261121), the hashes of the input columns, ball table and detections,
  and the corpus hash. Retraining reproduces all three files byte for byte on Windows. Five reruns of women's LOCO run gave events
  byte-identical to the final run.
- **Not verified:**
  - byte-for-byte retraining on Linux (QC's L)
  - the stage runtime on L
  - QC's blind re-judge of the own sample (the protocol's check on my judges)
  - two known label errors in the corpus (Daytona f10241, and the four round 3–5 false events labelled in play by their
    notes)
  - the reused stratum of the hit sample lies near my earlier samples (its judges were blind to those verdicts)

## Cleanup and processes

- One process was stopped by its ID: the obsolete v9 LOCO run, bash 8684 / 31504 and `pba` 36064. They are logged in
  `runs/m3r10/pids.log`.
- No other process of mine is left running. The background runs ended by themselves.
- These trial folders under `runs/m3r10` were deleted before the docs commit:
  - the v1–v10, `v7a` and `v8_noboundary` decodes
  - `shipped_dec`
  - the paired, timing and profiling copies
  - the pytest base temps
  - `simdiag`
  - the trial models (`models/`; its training logs and corpus tables kept)
  - the round-9 worktree and its numba cache
  - the rendered sample images
- Kept: `runs/m3r10/loco` (the final runs), the logs, the scripts, `sim/after`, and the sample's manifests, decisions and
  verdicts.
