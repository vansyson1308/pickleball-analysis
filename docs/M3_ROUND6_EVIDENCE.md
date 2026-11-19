# M3 round 6 — evidence (builder, 2026-11-19)

Builder: Claude Code on the owner's PC (DECISIONS D19). Base: QC `1e574e5` (D20 verify-don't-annotate, D21 pose + rally
decoder). Commits of this hand-back: `9113f2e` (part D), `dfbbd57` (part A), `4effb84` (part A: frame set, reader stop), `452c1b6`
(part B), and the docs commit with this document and the Builder log. Part C changed no product code (gate not met, see below).

## Hypothesis of the round and what changed
SPEC §5.6 v2.10: two evidence sources the 2-D layer lacks — **pose** (is the ball at a wrist, in the hand, or beyond it on a
paddle?) and the **rules of the rally** (dead time is dead; a rally starts with a serve and alternates across the net) —
type the round-5 candidates instead of labels. Measured per event on the dev set (QC audits rounds 3, 4, 4b, 5), then by my
own verification sample drawn as QC_PROTOCOL §3d prescribes.

| Part | Change (files) |
|---|---|
| A | `pba pose RUN --video VIDEO [--hw-decode]` → `pose.parquet` (`detect/pose.py`, `cli.py`); pose evidence per candidate (`events/contacts.py::pose_evidence`, `physics/flights.py` passes it); `reanalyze` reads it (`pipeline.py`); `tools/replay_stage.py --pose-dir` |
| B | `events/rally_decode.py` (new), wired in `pipeline.analyze_detections` and the replay tool; `rally_end_events(method="decoder")`; floor ground point + its uncertainty in `contacts.evidence` |
| C | experiments only (`runs/m3r6/r6c/`): the gate is not met, the fitted depth stays evidence |
| D | `pba label SAMPLE.json --mode verify` (`label/verify.py`, `label/tool.py`, `docs/LABELS.md`) |

Keys: `pose:` weights, sha256, imgsz, window_s, kp_conf, in_hand (6 ≤ 6); `rally:` + rest_speed_mps, serve_line_m (6 ≤ 6).
Lines (`qc/probes/m3/keys.py`): ball + event + contact 1,399 (≤ 1,500), decoder 368 (≤ 450), 27 keys (≤ 28; `ball:` 14); OK.

## Part A — pose as a frozen input
- **Frame set:** every frame where the run's ball path (ball rows) is inside a player's box grown by his reach
  (`hits.max_player_dist_m / players.cut_height_m`), ± max(8 frames, `pose.window_s`); not keyed to the candidates. Adding
  every raw ball detection was tried: Orlando 114,330 targets instead of 77,306 (+48 %) for 0.5 % of the candidates, dropped.
- **Who is posed:** the detection box that carries the player's tracked foot point (≤ 1.96 × `players.meas_sigma_px`; 95.5 %
  of Orlando's player rows carry their box's foot exactly, 97.4 % within 7.8 px); a box two players claim is nobody's
  (round-A review: 1,069 Orlando frames had given one skeleton to two players). The posed person is the pose model's detection
  with IoU ≥ 0.5 with that box (SPEC §5.8), not the one nearest the crop centre.
- **Model:** yolo26s-pose (COCO-17), sha256 pinned, through `ensure_pretrained` (honours `persons.allow_download`); crops 1.25 ×
  the box, 320 px, batches of 32; the predictor's steps done for the batch on the GPU (same keypoints to 1e-4 px).
- **Failures are loud:** a video that does not open or whose frame size is not the run's, a decode that ends before the last
  wanted frame, an exception in the reader thread.
- **Determinism:** two runs of a 3,000-frame window are identical (FFmpeg; and Media Foundation hardware decode). The two
  back-ends give the same frame k (checked at frames 300, 2,400, 6,000, 30,000, 58,300: mean grey difference to frame k 2.0,
  to k ± 1 2.4–3.3) but other pixels (colour conversion): rows differ by a median 0.5 px. FFmpeg is the default; `--hw-decode`
  is recorded in run.json (`pose_video_backend`). The frozen D-PUB pose was made with `--hw-decode` on this PC.
- **Runtime (gate ≤ 20 min per clip): NOT MET.**

| clip (frames, fps) | targets | posed | `pose_seconds` | machine |
|---|---|---|---|---|
| pirates-orlando-men (58,390, 59.94) | 77,306 | 76,996 (99.6 %) | **1,615 s** (26.9 min) | idle, `--hw-decode` |
| pirates-daytona (55,869, 59.94) | 64,025 | 63,860 (99.7 %) | 1,399 s (23.3 min) | under load (simulator tests) |
| pirates-women (27,211, 29.97) | 29,203 | 29,066 (99.5 %) | 738 s (12.3 min) | under load |

  Earlier full runs on orlando: FFmpeg + Ultralytics predictor 2,062 s; Media Foundation + predictor 2,140 s; with every raw
  ball detection added to the frame set (114,330 targets) > 27 min, stopped. Where the time goes (a 2,000-frame window of
  orlando, idle): decode + crop 39 s with FFmpeg (AV1 at ~60 fps), GPU 38 s (8.1 ms per crop; FP16 is 4× slower on the
  GTX 1650; batch 64 no faster); in one process on 6 cores the two overlap badly (a 4,000-frame window takes 150 s FFmpeg,
  91 s hardware decode). Question 8.
- **Pose evidence on the dev set** (final pose; orlando + daytona; QC audits rounds 3–5; `runs/m3r6/dev_pose.py`):

| dev category (audited hits) | n near / far | nearest wrist (forearm lengths) median near / far | offset beyond it | wrist speed (fl/s) | in-hand test fires |
|---|---|---|---|---|---|
| true hit (paddle contact) | 50 / 31 | 1.29 / 1.34 | 1.03 / 1.25 | 13.0 / 8.4 | 3 / 1 |
| ball in the hand or at rest | 24 / 3 | 0.82 / 1.62 | 0.65 / 1.56 | 4.5 / 6.3 | **16** / 0 |
| ring without contact | 3 / 1 | 1.95 / 4.68 | 1.51 / −0.11 | 3.6 / 5.8 | 0 / 0 |
| floor bounce typed hit | 6 / 0 | 2.20 | 1.84 | 4.9 | 1 |

  The pose player is the audited hitter on 76/81 true hits (the candidate's player 80/81). One number does not separate a
  paddle from a hand (distance: true hits keep 44/50 near at ≤ 2 forearm lengths while that removes 10/37 false); the in-hand
  test (ball within 0.9 forearm lengths of a wrist slower than 10 fl/s, i.e. no swing) fires on 16 of 24 near hand/rest hits
  and on 4 of 81 true hits, so it is used only as one piece of evidence in the decoder, never as a type.
- **Coverage (final pose):** paddle candidates with pose evidence orlando 592/600 (.987), daytona 490/499 (.982); the
  candidate's own player posed at its frame 582/600 (.970), 483/499 (.968) — the rest are interpolated player rows (no box
  carries the foot) or no person found in the crop. The pose player is the candidate's player on 536/600 and 422/499.

## Part B — the rally decoder
**Model** (`events/rally_decode.py`; decoder lines with the M0 `rally.py` 368 ≤ 450; SPEC §5.6 v2.10). States DEAD, FLY(side, shot
1/2/3+), BNC(side, shot); live states also carry the time since the rally's last event (8 steps of `lost_ball_s` / 8). Labels
per candidate: `none`, a hit by its player (paddle), a floor contact on a side or clearly out (floor); hand / none / foreign
only `none`. Rules as transitions: a rally starts with a serve from DEAD (a hitter not behind his baseline, `serve_line_m`,
costs one broken rule more); serve and return must bounce; shots alternate; a second bounce, a ball out (beyond a line by
more than 1.96 × the ground point's σ: uncertain is in, USAP 8.D), a serve that bounces on the server's side, or no event
for `lost_ball_s` ends the rally (going on unseen costs ½ per `lost_ball_s`, so a long gap is never bridged); dead time
is free and emits nothing. One cost unit `gain` = log(min_contact_conf / (1 − min_contact_conf)) = log 19: a rally start
costs 1, a broken rule (an unseen contact) ½, each piece of evidence ½.
Evidence: the 2-D type (+½); the pose puts the ball in a hand (`pose.in_hand`: within 0.9 forearm lengths of a wrist that
moves slower than 10 forearm lengths/s, no swing: −1); the fitted ball's median 3-D speed within ± `lost_ball_s`
(`rally.rest_speed_mps` = 4 m/s: being DEAD while it is faster costs ½; positive only — a slow ball vetoes no rally,
since the fitted speed scale is uncertain, part C and F-v2-36; Question 11). Output: the rallies of
the Viterbi path (start = serve contact, end = the rally's last event, end reason, server, receiver, shots, winner team);
**inside a rally every candidate typed paddle or floor is an event**, with its forward–backward posterior as `conf`; outside
nothing. Shots get their rally id and index. No new contact is ever created; no candidate is retyped hit ↔ floor.

**What I tried, per event on the dev set (orlando-men, FFmpeg pose, one change at a time; true hits / ball-in-hand false hits
emitted; QC audits rounds 3–5):**

| variant | true hits | in-hand false | rallies | why it was changed |
|---|---|---|---|---|
| round-5 typed kinds (no decoder) | 42/43 | 14/14 | M0 41 | — |
| votes worth a full unit, pose "paddle range" +1, image speed ±1 | 38/43 | 11/14 at p≈0.997 | 109 | a ball in the hand sits 0.6–0.8 forearm lengths beyond the wrist: inside the "paddle" range; votes outweighed every rule |
| votes ½, rules 1, contrary evidence only | 29/43 | 5/14 | 47 | near shots run along the camera axis (image speed 0.7 m/s on a true hit G505); "far from every wrist" fires on mis-posed players (G508 7.5 forearm lengths) |
| rules ½, in-hand test (distance and wrist speed) | 36/43 | 2/14 | 33 | rallies merged through dead time (88 s, 30 shots): a live state with candidates was free |
| + exponential waiting cost on all live time | 18–29/43 | 2–5/14 | 26–50 | cut real rallies: the time that matters is since the last *event* |
| + event clock in the live states | 34/43 | 3/14 | 43 | lost hits all in stretches decoded dead |
| + inside a rally every typed candidate is an event | 34/43 | 4/14 | 44 | same 34: the losses are in the segmentation, not the typing |
| + far floor points out by more than the motion noise only | 35/43 | 6/14 | 39 | 63 of 210 far-half floor points lie 0.3–1 m beyond the far baseline; reverted (more in-hand, longer rallies) |
| + liveness from the fitted 3-D ball speed, 3 / **4** / 5 m/s | 41 / **40** / 38 | 8 / **3** / 3 | 39 / **47** / 47 | per-contact speeds overlap; ±2 s medians overlap less (handling 1.4–5.6 m/s; play at its 10th percentile 5.8 m/s) |

**4 m/s was chosen by these dev-set totals** (tuning a threshold on the dev set; stated, not hidden). The quoted ranges
overlap at their tails (handling up to 5.6 m/s, play down to 4.1), so the split is not clean; QC's fresh sample decides.
After the review of B the liveness became positive-only and the unseen-ball cost grows with the gap (the flat cost had
let a rally bridge a 30–60 s pause); the final decoder on the replayed contacts with the final pose:

| dev set (QC audits rounds 3–5) | orlando | daytona | both |
|---|---|---|---|
| verified true hits emitted (any player) | 40/43 | 39/40 | 79/83 |
| retention per audit r3 / r4 / r4b / r5 (both clips) | | | 27/27 · 25/26 · 11/12 · 16/18 |
| hitter right (emitted true hits) | | | 78/79 |
| ball in the hand / at rest still a hit | 4/14 | 10/13 | 14/27 (round 5: 26/27) |
| verified true bounces emitted | 21/25 | 19/20 | 40/45 |
| false events still emitted (all kinds) | | | 30/47 (round 5: 53/58 incl. women) |
| decoded rallies (M0 segments) | 52 (41) | 50 (52) | |
| rally duration p50 / max | 9.5 / 26.9 s | 8.4 / 34.2 s | |

The retention gate (≥ 95 % in every audit) is **not met** on r4b (G211: typed floor by the candidate layer, lost in round 5
too) and r5 (G505, G512 on orlando: stretches decoded dead); r4 loses F152 (daytona). Events inside a rally that the
decoder's MAP path did not choose carry their posterior, down to 0.0 (orlando 148 of 861 events below 0.5, daytona 108 of
722): QC stratifies by it.

## Simulator (W, `.venv` numpy 2.2 / pandas 2.3; `runs/m3r6/sim_nums.py`)
| Gate | round 5 (`d760dea`) | round 6 (`452c1b6`) |
|---|---|---|
| AC-3.1b `clean` hits (≥ .92 / .92) | 281 / 22 / 12: P .927 R .959 | **281 / 22 / 12: P .927 R .959 PASS** |
| AC-3.1b `weak_detector` (≥ .85 / .80 until C) | 256 / 44 / 37: P .853 R .874 | **256 / 42 / 37: P .859 R .874 PASS** |
| AC-3.1 bounce F1 `end_change_match` (≥ .89 until C) | 199 / 5 / 40: .898 | **197 / 5 / 42: .893 PASS** |
| weak bounces (reported) | 189 / 10 / 50: .863 | 186 / 10 / 53: .855 |
| decoded rallies vs GT (`test_ac_4_2_rally_count_exact`, reported; M4 gates it) | M0 segmentation | **41 vs 43** (38 starts ≤ 1 s); weak 40 (37) — would FAIL the exact count |
| `tests/acceptance/test_m3.py` (an earlier decoder state, under load) | — | 18 passed, 3 skipped (42 min 46 s) |
| acceptance suite (`pytest -n 6 --dist loadfile tests/acceptance`, final code) | 161 passed, 2 failed (AC-3.1 bounce F1 .898 at gate .90) | **163 passed, 151 skipped, 0 failed** (36 min 37 s) |

`sim-diagnose` (runs/m3r6/simdiag/): the 3 clean (4 weak) bounces the decoder loses are floor candidates outside the
decoded rally — 1 a tie after the rally's last event while the path is still live (fixed: a floor candidate there is an
event), 1–2 after a > 2 s gap behind a GT hit the candidate layer missed (the rally ends lost), 1 before a serve that is no
candidate. The 2 merged and 3 late rallies: serves with no candidate (3), a serve typed `foreign` by the contact stage, a
rally-ending bounce labelled none. No GT rally is undecoded; no rally is split.

## Part C — the fitted depth on D-PUB (F-v2-36): gate not met, depth stays evidence
Tried (scripts and logs `runs/m3r6/r6c/`): the outgoing flight of every verified true hit (dev audits rounds 3–5, 81) and
of Daytona D05–D12 refit with gravity 9.81 + a free vertical acceleration a_z (spin; grid −3…+8 m/s², with and without a
prior N(0, 1) / N(0, 3)); depth ratio = fitted contact depth / the hitter's depth.

| | gate | gravity only | a_z free, prior 3 | a_z free, prior 1 |
|---|---|---|---|---|
| dev true hits with the depth within 10 % of the hitter's | ≥ 0.80 | 0.42 | 0.41 | 0.41 |
| D05–D12 within 10 % | ≥ 6/8 | 1/8 | 1/8 | 1/8 |

Why it cannot pass: from one camera, depth and vertical acceleration are exactly degenerate. A flight scaled about the
camera by λ with its acceleration scaled by λ projects to the same pixels: on D05 the reprojection rms is 0.75 px for every
a_z from −3 to +8 m/s² while the depth ratio runs 0.50 → 1.31 (D06 0.52 → 1.35, D08 0.56 → 1.45, D10 0.45 → 1.18; all 7
keys flat in rms). Topspin adds a few m/s² downward, so gravity alone underestimates the depth (ratios 0.65–0.81 on D05–D10),
and the data cannot say by how much. k1 (lens distortion) is not constrained by the 8 near-coplanar court points; the contact
clock and the in/out flight agreement move nothing measurable. **Consequence:** depth never vetoes or retypes (as round 5); the
two simulator gates stay at 0.89 / 0.85. Shot speeds scale with the same λ: ±3 m/s² of spin is about ±30 % on `speed_out`
(the distributions are in the D-PUB table). Speeds and landing points on D-PUB stay unverified (M4/M5 risk).

## Part D — `pba label --mode verify`
`pba label SAMPLE.json --mode verify`: QC's sample (video, run, items: an event `frame` (+ `u`, `v` for the ring) or a window
`frame0`–`frame1`, each with an `id` and a `question`) one item at a time on the strobe of contact mode (± 8 frames; a window
whole, every 10th crop numbered); keys Y / N / U, T + one word + Enter for a note, `,` `.` items, `[` `]` frames (clamped to
the item and the video), Q / Esc saves and quits. `verify.json` beside the sample after every verdict, with the sample's
fingerprint (another sample's verdicts are never inherited); a session resumes at the first unjudged item. Refuses a sample
without its run, a malformed item, a window longer than `label.verify_max_s`. `docs/LABELS.md` (Vietnamese) has the owner's
10-minute protocol. Tests: `tests/unit/test_label_verify.py` (5).

## D-PUB final (`pba reanalyze` on copies of the frozen runs + `pose.parquet`, idle machine, clips one after another)
| | orlando round 5 → round 6 | daytona round 5 → round 6 | women round 5 → round 6 |
|---|---|---|---|
| AC-3.5b crossings explained (probe of 2026-11-19 b; gate .85 / .85 / .53) | .894 → **.898 (97/108) PASS** | .845 → **.882 (82/93) PASS** | .679 → **.727 (16/22) PASS** |
| wrong side / unexplained | 0 / 11 | 2 / 9 | 1 / 5 |
| hits / bounces | 600 / 386 → **527 / 336** | 499 / 331 → **452 / 272** | 416 / 202 → **355 / 153** |
| rallies (round 5: M0 activity segments) | 41 → **52** (lost 25, double bounce 11, out 10, net 6) | 52 → **50** (25 / 12 / 5 / 8) | 53 → **46** (34 / 4 / 4 / 4) |
| contacts paddle / floor / none / foreign / hand | 600 / 386 / 39 / 6 / 1 | 499 / 331 / 31 / 6 / 1 | 416 / 202 / 22 / 283 / 0 |
| AC-3.5a far / no row / behind | .008 / 0 / .006 PASS | .004 / 0 / .002 PASS | .011 / 0 / .017 PASS |
| AC-3.0c flight correct / wrong | .993 / .000 PASS | .974 / .013 PASS | — |
| AC-3.0b flight+second | .993 / .000 PASS | .960 / .012 PASS | — |
| shots with a speed | 163 → 150 | 170 → 161 | 75 → 69 |
| `ball_events_seconds` (budget) | 116.5 → **107.9 s** (≤ 185) | 136.2 → **127.8 s** (≤ 305) | 67.1 → **72.2 s** (≤ 132) |
| players.parquet sha256 | `458ae1e7…314b` unchanged | `f764a1ce…a9b` unchanged | `04a318c5…c12a` unchanged |

The decoder costs ~12 s per clip inside `ball_events_seconds` (orlando 1,032 candidates, 97 expanded states). Shot speeds
(`speed_out`, p10 / p50 / p90): orlando 3.7 / 8.3 / 14.0 → 3.6 / 8.7 / 14.0 m/s, daytona 4.1 / 7.9 / 13.1 → 4.1 / 8.3 / 13.1,
women 3.6 / 7.9 / 14.5 → 3.6 / 7.9 / 14.4 (same fit; only the shots the decoder keeps): part C's ±30 % scale uncertainty applies.

## Own verification sample (QC_PROTOCOL §3d, judged by me)
Drawn by `runs/m3r6/own_sample.py` (numpy seed **20261121**) from the final events: per roster clip 60 hits + 20 bounces
(women 30 + 10), outside the timeline's intro / inserts / outros / overlays / end changes (± 1 s around jump cuts), ≥ 60
frames from every QC audit event, stratified by the event confidence (tertiles, weighted back); judged on strobe tiles
(`runs/m3r6/own/*.jpg`, verdicts `runs/m3r6/own/verdicts.json`, score `runs/m3r6/own_score.py`) by the 3b rules (a paddle
contact in dead time is right).

| clip | hit precision (decided) | weighted | Wilson 95 % | hitter (decidable) | bounce precision | unsure hits / bounces |
|---|---|---|---|---|---|---|
| pirates-orlando-men | 37/53 = .698 | **.689** | [.56, .80] | 34/36 = **.944** | 17/19 = **.889** | 7 / 1 |
| pirates-daytona | 43/52 = .827 | **.798** | [.70, .91] | 40/42 = **.952** | 16/19 = **.842** | 8 / 1 |
| pirates-women (reported) | 10/25 = .400 | .409 | [.23, .59] | 9/10 | 9/9 | 5 / 1 |

Against the gates: **hit precision ≥ .85 not met** (orlando .69, daytona .80), **hitter ≥ .90 met**, **bounce precision ≥ .90
not met** (.89 / .84). False hits by kind — orlando 16: ball in the hand 5, ring with no contact / straight path 6, floor
bounce typed hit 3, at rest or rolling 2; daytona 9: floor bounce typed hit 5, hand 2, mid-flight ring 1, ball into the net 1;
women 15: another court's ball 8, floor typed hit 2, and singles. False bounces: the ball at the net post (2), rolling (1), a
paddle contact typed bounce (1), the ball at a hand (1). **Not sampled (time):** the 30 miss-check windows, the 20 rallies and
the 10 dead stretches per clip; recall is only the crossings probe above. My judgement is not QC's: QC's fresh sample decides.

## Not verified / known gaps
- Gates missed (by my measurement): pose runtime (Question 8), hit precision (.69 / .80), bounce precision (.89 / .84),
  retention ≥ 95 % on audits r4b and r5. Rally start / end and dead stretches not sampled; the simulator decodes 41 of 43
  rallies (`test_ac_4_2_rally_count_exact` would fail; M4 gates it).
- The remaining false hits are the round-5 kinds the decoder does not see: rings with no contact during play, floor bounces
  typed hit (the candidate layer's type; the decoder never retypes), balls of other courts (women), the ball in the hand
  just before a serve when the pose misses it.
- The fitted-speed liveness rests on the fitted depth scale that part C shows is not pinned (Question 11).
- Clock steps of `lost_ball_s` / 8: candidates closer than 0.125 s apart do not advance the decoder's clock.
- Dead-time paddle contacts and dribbles are dropped where the decoder decodes the stretch dead (SPEC v2.10), which
  QC_PROTOCOL §3b counts as right (Question 10). Not always: in my sample paddle dribbles before a serve sit inside a
  decoded rally and are emitted (OR022, OR023, OR028, OR039, OR078; WO032–WO035), so some rallies start before the serve.
- Pose made with `--hw-decode` on this PC; with FFmpeg (QC's Linux) the keypoints differ by colour conversion (median 0.5 px).
- Processes: my pose runs (PIDs 4388 / 6652 / 17252 / 20080 / 21832; 12808 / 13968 / 15612 / 20204; 20936 / 22148 / 23776 /
  6544 / 13716 / 17800 / 18168 / 24136; 3048 / 22680 / 23252 / 4592 / 14860 / 21816 / 20328 / 23704) ended or were stopped by
  me; no process of mine is left.
