# M6 round 1: technique on D-SYN with K22 / K23 (A), out ends from the ray bound (B)

This is the builder's evidence, 2026-11-27. The brief is ACCEPTANCE M6 round 1 (DECISIONS D28).

- Commits: A `1f87426`, B `a167536`, docs (this file).
- Scratch: `runs/m6r1/` (not committed). It holds the scripts named below, the logs, the final runs `finalA/` (A) and
  `finalB/` (A + B), and the technique pose `tp/`.

## A: technique on D-SYN, K22 / K23

**Hypothesis.** One camera behind the baseline can read SPEC 5.8's eight checks if every reading goes through the
camera's geometry instead of the image:

- a knee's angle from the heights its keypoints show at the player's depth;
- a foot's speed from its measured ground points;
- a wrist's ground point at the ball's height;
- the serve's heights at the server's depth.

Measured on QC's technique scene (`test_m6.py`, AC-6.2); reported on D-PUB.

### What was built

**`technique/body.py`: geometry from one camera.**
- `plane_heights`: a keypoint's height on the vertical plane through the player's foot point that faces the camera.
- `knee_frame`: the knee angle from those heights.
  - It uses the legs' midpoints on the plane through the ankles. The ankles' ray is met at `pose.ankle_height_m`.
    Each hip sits inside its ankle; seen obliquely that inset turns into depth. Between two legs it cancels. On
    noise-free simulator keypoints of a 178° knee, single legs read 175.9° and 179.9°, the midpoints 178.0°
    (`runs/m6r1/kneedbg2.py`, `kneedbg3.py`).
  - Model: equal bones, the hip over the ankle, the knee flexing towards the net. Then
    ρ = (z_knee − z_ankle) / (z_hip − z_ankle) = ½ + ½ · tan β · tan θ · away, and knee = 180 − 2β.
    θ is the depression of the knee's ray; `away` is +1 when the camera is behind the player and −1 in front.
  - `away` is scaled by `facing_ratio`, the shoulders' image spread against a torso facing the net (≈ cos yaw).
  - The 2-D image angle cannot do this. On QC's scene the ready cases' 2-D knee reads 161–175° for a true 155° and
    158–175° for a true 178° (`runs/m6r1/look.py` → `explore/look.csv`).
  - A trunk's lean towards the net is not observable from behind. Its image length goes as cos(λ − θ): at a 35°
    depression, .940 for a 15° lean against .966 for 50°. So knee_vs_waist_bend reads the knee on a low ball (SPEC:
    "knee flexion vs trunk flexion").
- `facing_sign`: the shoulders' image order. `wrist_ground`: a wrist's ray at a given height.

**`technique/checks.py`: the table.**
- Hitter checks at his contact:
  - `serve_legality`, on the serve only;
  - `stationary_at_contact`;
  - `backpedal`: the back speed above `backpedal_min_speed_mps`, and the torso facing the net;
  - `contact_in_front`: the paddle wrist at the ball's fitted height, measured from the foot point along the shot. The
    shot's direction is its landing, else its next bounce, else the next contact. Not on an overhead;
  - `knee_vs_waist_bend`: a ball fitted below `low_ball_max_m`;
  - `early_prep`, on a groundstroke: a bounce on the hitter's half since the last shot, within 1.5 s. prep_lead_ms is
    t_bounce minus the moment the paddle wrist (relative to the hips) arrives at the hold it keeps until the forward
    swing.
- Readiness at the opponent's contact, for each player of the other team (none when the hitter's team is unknown):
  - `ready_position`: the knee within 140–170° and the higher wrist at or above the hips; not within 0.8 s of the
    player's own contact;
  - `set_at_opponent_contact`: foot speed below `metrics.set_max_speed_mps` (K20's), and that wrist up. This is SPEC
    5.8's "speed + paddle up".
- Camera-honest limits:
  - The far side gets ready_position, set_at_opponent_contact and backpedal. Its other checks are `uncertain` with no
    value; they are not computed.
  - stroke_side is not built (not one of the eight; it has no verdict).
  - A check that cannot be read is `uncertain`; a check that does not apply has no row.
- Foot speed: the least-squares slope over ±0.14 s of the measured foot point (the box foot through the camera),
  averaged with the ankles' midpoint's.
  - The tracker's smoothed track lags a quick step: on QC's scene a 2.4 m/s backpedal reads 1.6 m/s on it
    (`runs/m6r1/speeds.py`).
  - Scored on QC's ground-truth cases: backpedal .941 on the track, 1.00 on the box foot; set .95 with the box foot
    alone, 1.00 with the ankles averaged in (`speeds3.py`, `setopt.py`).
- Knees: the median over ±0.25 s, with a band of 1° plus about 1.6 standard errors. Within the band of a threshold
  the check is uncertain. A knee is unseen when the torso is turned more than about 40° from the net, or when the median
  reads past 190° (the model does not fit).

**`technique/__init__.py` `serve_legality` (FAULT / UNCERTAIN / OK).**
- FAULT when the contact is clearly above the hips' line (7.C.3), or the paddle's top is clearly above the wrist
  (7.C.2), even with the other criterion unseen.
- UNCERTAIN when the torso is below `pose.kp_conf`, or when no fault is seen and a criterion cannot be.
- The pipeline passes:
  - "clearly" as `technique.serve_clear_m` (0.25 m) at the server's depth. The fixture path uses 0.25 trunk lengths;
  - the contact as the lower of the fit's height above the foot and the ball's own image. The fit's depth on real
    footage is unverified (F-v2-36);
  - the paddle box reaching within 0.3 trunk lengths of the wrist.
- A floor candidate within the server's reach in the 0.8 s before the serve makes it a drop serve (7.D): OK.

**Pose (D21).**
- `pba pose --technique` poses only the technique's targets not yet in `pose.parquet`. Rows are tagged
  `<weights>+technique`, decoded with FFmpeg.
- The event code reads every pose row but those (`event_rows`, also in `tools/replay_stage.py`).
- Targets are every 2nd frame at 59.94 fps (a 30 Hz grid).
- On the simulator, the stream's keypoints of the same targets are used.

**`pba keyframes DIR --video V`.**
- Each near-side shot whose hitter has pose at contact gets `keyframes/<shot_id>.jpg`: the skeleton with the knees
  marked, and a Vietnamese caption of the shot's checks.
- `keyframe_path` is set only for files written. Run it after `pba reanalyze`, which links none.

**K22 / K23 (`metrics/technique_kpis.py`).** Per player and check: counts and shares, uncertain included. early_prep's
values, whatever the verdict; the far side gives none.

**Config `technique:` (8 / 8 keys).**
- Removed: `head_still_window_ms` (nothing read it).
- Added: `contact_front_min_m` 0.1, `low_ball_max_m` 0.7, `low_ball_knee_max_deg` 150, `serve_clear_m` 0.25.
- `low_ball_max_m` is 0.7, not the 0.6 of QC's scene:
  - the fit's contact height errs by p10 / p90 −0.06 / +0.11 m on the scene (`zerr.py`);
  - 11 of 57 true low balls fit above 0.6 m, and 2 fit above 0.7 m;
  - the cost: 17 of 63 balls truly at or above 0.6 m fit below 0.7 m, so the check also applies to some balls a little
    higher than QC's definition;
  - the knee decides the verdict; the line only decides whether the check applies;
  - this rests on the simulator alone. On D-PUB the fitted height is unverified (F-v2-36), and AGENTS.md wants real
    footage too.
- Windows and geometric margins stay module constants under the 8-key cap (Question 57).

### AC-6.2 on QC's technique scene (`test_m6.py`, scored as the test does; `runs/m6r1/tech_eval.py`)

| Check | GT ok / flag | Right | Rate | Gate | Misses |
|---|---|---|---|---|---|
| ready_position | 63 / 54 | 113 | .966 | .90 | 4: two opponent shots the candidate layer did not find (6261, 7752; both near players each) |
| set_at_opponent_contact | 111 / 10 | 115 | .950 | .90 | the same 4; 1667 A1 and A2 read 0.98 / 0.92 m/s: still at the contact, sprinting a frame later |
| early_prep | 10 / 11 | 20 | .952 | .90 | 7915: the incoming bounce was not decoded |
| contact_in_front | 15 / 21 | 35 | .972 | .90 | 705: no fitted contact height (uncertain) |
| knee_vs_waist_bend | 13 / 15 | 27 | .964 | .90 | 2865: the fit puts the contact at 0.81 m (truth 0.45), so no row |
| stationary_at_contact | 23 / 27 | 48 | .960 | .90 | 2 shots not found (3310, 8467) |
| backpedal | 41 / 10 | 49 | .961 | .90 | the same 2 shots |
| serve_legality | OK 2 / FAULT 4 / UNCERTAIN 4 | 9 | .900 | .90 | 2143 (legal in the truth): a one-shot serve the candidate layer does not find (F-v2-60) |

- `test_m6.py`: 31 passed, 1 skipped (AC-6.3 [OWN]). QC's baseline was 17 passed, 15 skipped. AC-6.1 passes as before.
- 13 of the 18 misses are shots or opponent contacts the product never found, so no row can match. The other five:
  no fitted contact height (705), an undecoded bounce (7915), a mis-fitted height (2865), and the two stop-and-go
  speeds (1667).
- The serve check sits exactly on its gate: 9 of 10, with the tenth serve missing upstream.
- `test_metrics.py`: 34/34, including QC's K22 / K23 fixtures (AC-6.5).
- The simulator's events are untouched:
  - QC's technique scene gives the same shots as before A;
  - the eight gated scenes' `test_m4.py` numbers equal round 3's (`runs/m6r1/sim_A.json` = `runs/m5r3/sim_BF.json`).

### D-PUB (reported, not gated; final runs `runs/m6r1/finalA`, LOCO)

**Technique pose.** `pba pose --technique` with FFmpeg decoding, trimmed to the final code's targets (`tprune.py` →
`tprune.log`). That is what a re-run at the final code should make; I did not re-run it to check.

| Clip | Event pose rows | Technique rows | Targets with no person found | Pose time |
|---|---|---|---|---|
| Orlando | 76,996 | 6,029 | 41 | 1,242 s |
| Daytona | 63,860 | 7,143 | 12 | 821 s |
| women | 29,066 | 2,036 | 4 | 496 s |

The pose times were measured on the first targets: Orlando 6,505, Daytona 7,274 and women 2,251 crops (`tpose.log`).
Decoding the whole video dominates them.

**Verdict counts per check and clip** (`runs/m6r1/finalA/tech_report.md`):

| Check | Orlando ok / flag / unc (share unc) | Daytona | women |
|---|---|---|---|
| ready_position | 23 / 128 / 324 (.68) | 16 / 174 / 341 (.64) | 1 / 18 / 150 (.89) |
| set_at_opponent_contact | 212 / 306 / 13 (.02) | 251 / 334 / 13 (.02) | 76 / 108 / 5 (.03) |
| early_prep | 29 / 22 / 75 (.60) | 46 / 23 / 78 (.53) | 8 / 8 / 13 (.45) |
| contact_in_front | 42 / 19 / 165 (.73) | 58 / 22 / 193 (.71) | 15 / 6 / 68 (.76) |
| knee_vs_waist_bend | 11 / 1 / 54 (.82) | 22 / 1 / 65 (.74) | 0 / 1 / 18 (.95) |
| stationary_at_contact | 78 / 46 / 107 (.46) | 85 / 55 / 138 (.50) | 39 / 15 / 35 (.39) |
| backpedal | 211 / 14 / 6 (.03) | 252 / 17 / 9 (.03) | 81 / 5 / 3 (.03) |
| serve_legality | 0 / 0 / 54 (1.00) | 1 / 0 / 31 (.97) | 0 / 1 / 15 (.94) |

Technique rows: 1,940 / 2,225 / 689. Every player has K22. K23 has 6–27 values per near-side player and none on the far
side.

**What these readings are worth on real footage.**
- **Knees on the roster clips are not trustworthy yet.**
  - The near-side ready_position flags are almost all deep readings: 73 of 84 on Orlando and 126 of 145 on Daytona are
    below 140°, with medians of 117° and 102°. That is implausible for a ready stance. Keyframe Daytona #82 captions a
    low ball's knee at 35°.
  - The D-PUB cameras are low (about 1.7–2.0 m) and 2.4–2.9 m behind the baseline, beside a sideline. At the near
    players' depression (tan θ ≈ 0.25–0.45, against 0.5–0.7 on QC's scene), a reading is about 1.5–2.5 times as
    sensitive to where the pose model puts the hip and knee.
  - The model's keypoints are not anatomical joints, and the shoulder width in `facing_ratio` (0.2 m each side) is the
    simulator's body. On the women's clip most legs read hyperextended and are now unseen: ready_position .89
    uncertain, 55 of 66 on the near side. 7 of its 10 near-side flags read straight (above 170°).
  - Round 2 (technique on real footage) needs a per-player calibration of the leg ratio and the shoulder width, at
    moments the legs are straight and the torso faces the net. QC's keyframe review will show where the readings stand.
- **Serves are uncertain: most near serves have neither a fitted contact height nor a paddle box at the wrist.**
  - No fitted height: 24 of 26 near serves (Orlando), 12 of 16 (Daytona), 7 of 11 (women).
  - No paddle box reaching the wrist: 23, 15 and 10 (`runs/m6r1/serves.log`).
  - Likely, though not checked on the frames: the server's paddle is in front of his body, out of sight of a camera
    behind him.
  - The only calls are for QC to check on the frames:
    - Daytona serve 68 (165.15 s), OK as a drop serve: a floor candidate 0.18 s before, at (1.71, −0.27), 0.34 m from
      the server;
    - women's serve 103 (869.37 s), FAULT: fitted contact 1.20 m, also above the hips in the image.
- **Set vs K20.** set_at_opponent_contact is foot speed (the box foot and the ankles) plus the paddle up. K20 counts the
  tracker's speed below the same 0.5 m/s. On the women's trial (round 1 code), K20 against the check's ok:
  - A1 13 / 39 against 9 / 39; A2 21 / 40 against 20 / 40; B1 36 / 56 against 32 / 56;
  - B2 25 / 54 against 15 / 54, which does not agree (Question 58).

**Keyframes** (AC-6.3's shape on public footage, not its gate): Orlando 150 of 151 near-side shots, Daytona 156 of 158.
QC's 10 per roster clip, a seeded draw (`tech_report.py`), by shot id:
- **Orlando (seed 20261201):** 2 (A1, 3.85 s, return); 14 (A2, 42.01 s, drop); 15 (A1, 44.48 s, reset); 44 (A2,
  136.90 s, return); 72 (A2, 245.23 s, drive); 80 (A2, 284.15 s, drive); 95 (A1, 325.98 s, drop); 116 (A2, 372.46 s,
  unknown); 159 (A2, 492.66 s, unknown); 209 (A1, 669.75 s, drop).
- **Daytona (seed 20261202):** 4 (A2, 5.42 s, drop); 46 (A1, 102.82 s, unknown); 82 (A1, 213.21 s, dink); 117 (A2,
  346.86 s, unknown); 119 (A1, 348.97 s, overhead); 136 (B1, 412.88 s, unknown); 176 (B1, 514.81 s, unknown); 211 (B1,
  596.91 s, unknown); 250 (B1, 723.84 s, drop); 276 (B1, 800.60 s, unknown).
- Regenerate them with:
  - `pba pose RUN --video V --technique` (FFmpeg);
  - `pba reanalyze RUN ...`;
  - `pba keyframes RUN --video V`.
- I looked at two: Orlando #14 and Daytona #82. In both the skeleton is on the hitter and the Vietnamese caption
  renders. Daytona #82's knee reading is the one above.
- QC should review B's final runs' keyframes (`runs/m6r1/finalB/<clip>/keyframes`). They are the committed caption
  format (degrees and milliseconds without decimals); A's final runs were cut before that change. The technique tables
  of the two runs are identical.

**AC-6.4 (W); stage times from B's final runs, made on an idle machine.** A's roster-clip reanalyses overlapped my
simulator runs (ball + events 403.8 / 317.7 s), so their times are not comparable.

| Clip | Ball + events (round 3) | Technique | Reanalyze | Event pose (round 6) | Technique pose | Processing total | Pose share |
|---|---|---|---|---|---|---|---|
| women | 79.7 s (81.1) | 1.0 s | 104.6 s | 738 s | 496 s | 5,178 s | 24 % |
| Orlando | 130.8 s (140.1) | 3.7 s | 182.1 s | 1,615 s | 1,242 s | 7,711 s | 37 % |
| Daytona | 140.4 s (145.7) | 4.1 s | 184.1 s | 1,399 s | 821 s | 10,013 s | 22 % |

- Without technique, a stage is its time less the technique column.
- The processing total is `run.json › seconds.total`: detection plus its own analysis. On women, detection alone
  (`read_and_detect`) is 3,052 s.
- The AC-6.4 gate (W) is pose ≤ 50 % of the total: 24 %. The technique's pose is mostly the time to decode the whole
  video with FFmpeg.

### Guards for A
- **D-PUB: unchanged.**
  - Events, contacts and players are byte-identical to round 3's final runs on all three clips; shots and rallies are
    identical (`final_diff.py`).
  - Players' sha256: 458ae1e7…, f764a1ce…, 04a318c5….
  - Daytona `pub_score`: end matched .878, one per point .879, winner 21/41 (PASS).
  - Dev set: 173/216, 22/81, 13/52.
- **AC-4.7 on the simulator: unchanged.** Winner 39 of 42 paired, two-bounce 16/18, finals 1/3, parity 4/4 · 2/12,
  rally count 42/43, kitchen without ankles 9/9; shot types .94 / .975 / .97.
- **Budgets:** technique 604 / 700 lines, 8 / 8 keys; pose keys 6 / 6. Women's stage 79.7 s ≤ 132 s (B's final; A's
  final 84.1 s).
- **Reviews.** Independent review three times:
  - **First review.** It found:
    - a crash on homography-only frames;
    - `ball_events_seconds` absorbing the technique time;
    - an unbounded look-back for the incoming bounce: K23 read −6,458 ms on a women trial;
    - side-on knees;
    - drop serves not exempt;
    - a visible paddle fault lost without a contact height;
    - an unknown hitter's team;
    - keyframe links to unwritten files;
    - far-side values in K23;
    - low-confidence wrist samples;
    - the replay tool's pose;
    - stale text.

    All are fixed, except the paddle rule and the constants (Questions 56, 57).
  - **Second review.** It found:
    - turned torsos read too straight (fixed with `facing_ratio`);
    - a ritual bounce exempting a volley serve (the drop window is now 0.8 s);
    - plus small items, all fixed.
  - **Third review.** The final delta is clean.
  - QC's scene was re-scored after every change: the same eight numbers each time.

## B: out ends from the ray bound (Answer 52, SPEC v2.15)

**Hypothesis.** The wrong simulator winners of F-v2-63 are balls the picture does not show landing. Measured: 3 of the 9
(below).

- The ball is above the floor and in front of the camera. So its ground position lies between the camera's foot and its
  ray's floor point.
- A far player's ball seen last on the near half, bounded wholly outside the lines, crossed the net and cannot land in.

### What was built (`events/outcome.py` `ray_out`; the pipeline passes the ball table and a full-camera accessor)
- It runs after a rally's last hit, only when neither a decoded bounce nor a floor point (`next_floor`) follows it.
- **The flight.** The ball's detections (`source == det`) after the hit:
  - linked: gaps of at most `hits.link_gap_s`, the first one included;
  - before the next rally, within `rally.lost_ball_s`;
  - cut at the first contact candidate of any kind after the hit (a missed volley keeps the ball in play).
- **The call.** Only a far-half hitter's ball, and only the flight's last detection, decides:
  - its floor point must lie on the near half (the ball crossed the net);
  - the segment from the camera's foot to that floor point must miss the court grown by the floor point's margin;
  - the margin is `critical_value` × the floor point's sigma, from `ground_covariances` as for a bounce's ground point
    (Liang-Barsky clipping);
  - if so, the end is `out` for the hitter.
- **Why only far hitters.** From a camera behind the near baseline, a bound is wholly outside only behind the near
  baseline or wide. A near player's ball there may be a lob from behind his own baseline that lands in, so it is never
  called.
- It gives no landing, depth, speed or type. Frames with only a ground homography give no bound.
- Outcome budget: 559 / 560 lines.
- **Review.**
  - The first form tested any detection of any hitter, and broke the budget (566). A near hitter's lob from behind the
    baseline read out, and so did Orlando 73.41 (a single detection 1.78 s later).
  - The second form (far hitters, last detection) still called a far player's wide crosscourt ball lost early beyond
    the far sideline: 14 / 21 / 25 of 72 such flights on the D-PUB cameras, in the reviewer's sweep. The near-half
    requirement closes it.
  - Unit tests:
    - a far flight across the court, last seen behind the near baseline: out;
    - the same flight lost over the court: not out;
    - a paddle candidate before the baseline: not out;
    - no camera: not out;
    - `ray_out` itself: the same low flight behind the near baseline is out for a far hitter and not for a near one;
    - a wide far flight lost beyond the far sideline: not out;
    - a decoded bounce decides: exactly ("unknown", B).

### On the simulator (every `test_m4.py` gate; `runs/m6r1/sim_B3.json` against `sim_A.json`)

| Gate | A | B | Needed |
|---|---|---|---|
| rally winner, all 43 paired | 39 of 42 | **40 of 42** | 43 paired, ≥ .95 |
| two-bounce faults | 16/18 | 16/18 | ≥ .90 |
| final scores exact | 1/3 | 1/3 (202: 9–0 → 10–0, truth 11–1) | ≥ 90 % |
| parity: injected · false | 4/4 · 2/12 | 4/4 · 2/12 | all · ≤ .10 |
| rally count | 42/43 | 42/43 | exact |
| kitchen without / with ankles | 9/9 · 13/15 | 9/9 · 13/15 | ≥ .90 |
| shot idx · types | 1.000 · .94 / .975 / .97 | same | |
| AC-4.6 simulator hit recall | as round 3 | same: B moves no hit or bounce (only a rally_end event's `reason`) | |

Every changed end (`runs/m6r1/ends_diff.py`). All 10 are far hitters' balls, all are `out` in the truth, and all
winners are right; A had 7 of these winners right, through the next serve.

| Scene | Rally t | A | B | Truth |
|---|---|---|---|---|
| end_change_match | 404.90 | unknown / none | out / A | A, out |
| end_change_match | 606.77 | unknown / B | out / B | B, out |
| full_game_201 | 231.90 | unknown / A | out / A | A, out |
| full_game_201 | 546.77 | unknown / A | out / A | A, out |
| full_game_202 | 286.73 | unknown / A | out / A | A, out |
| full_game_202 | 298.93 | unknown / none | out / A | A, out |
| nvz_faults | 135.77 | unknown / A | out / A | A, out |
| nvz_faults | 194.47 | unknown / A | out / A | A, out |
| nvz_faults_pose | 100.63 | unknown / A | out / A | A, out |
| two_bounce_faults | 194.90 | unknown / none | out / A | A, out |

The bound's evidence for each (`runs/m6r1/ray_trace.py` → `ray_trace.log`, with the scene's camera):
- the deciding detection is the flight's last linked one, 0.60–1.07 s after a far-side hit (14–29 linked detections);
- its floor point lies 0.64–1.59 m behind the near baseline, far beyond the floor points' margins (0.06–0.07 m on D-PUB).

**The hypothesis held for 3 of F-v2-63's 9 wrong winners:** end_change_match 404.90, full_game_202 298.93 and
two_bounce_faults 194.90. The six left are all paired rallies, none a serve fault:
- three are near-side last hits, never called by design: full_game_203 300.27, parity_errors 29.77 and 40.63;
- one is a net end, which B does not call: end_change_match 236.97;
- two are far-side lobs whose last detection the bound does not put outside: end_change_match 538.13 (A2 at y 13.3)
  and full_game_202 94.40 (B2 at y 9.1).

end_change_match 236.97 and 538.13 are the two misses that hold the paired-winner gate at 40 of 42.

### On D-PUB (A's and B's final runs, `final_diff.py finalA finalB`)
- **One end changes: Orlando rally 57 (890.52–894.93 s).**
  - It goes `unknown` → `out`; the winner stays A. B1's shot at 894.93 becomes `error_out`.
  - Its `rally_end` event's `reason` follows. Hits, bounces, contacts, players and the technique table are identical.
  - The score progression's note "winner from the next serve" goes; the "parity" note stays.
  - B1's K11 gains one out error.
  - The finals (Orlando 3–5), parity violations (24) and rally rows are unchanged.
  - The deciding detection is the last of the flight, 0.63 s after B1's hit: floor point (2.05, −0.33), margin 0.065 m,
    no candidate in between.
  - QC to check on the frames: did the ball bounce in before it left the picture? A bounce in with no candidate is the
    bound's accepted risk.
- **Orlando 39.71 does not change.** Its last hit is A2's, near-side, at 49.37; the next candidate is a paddle at 51.22.
  Round 3's variant read it `net`, and B reads only `out`, only after far-side hits.
- **Daytona.** The bound fires once, after A1's hit at 610.79 (floor point (1.15, −0.36)). Rally 37's first end is
  already a service fault, so nothing changes. `pub_score` .878 / .879, winner 21/41: PASS, unchanged.
- **Women:** nothing fires.
- Dev set 173/216, 22/81, 13/52, unchanged (events identical).

## Tests, budgets, cleanup
- **Unit:** 591 passed at B (587 at A).
- **Acceptance** (`-n 6 --dist loadfile`, 48 min, slowed by B's keyframes and the unit suite running beside it): 320
  passed, 5 failed, 8 skipped (`runs/m6r1/acceptance.log`).
  - The five failures are the carry: AC-4.7's rally winner (paired 40 of 42, better than the carried 39), two-bounce
    (16/18), finals (1/3), parity (4/4 · 2/12), and `test_ac_4_2_rally_count_exact` (42/43).
  - Round 3's run read 287 passed, 39 skipped. The technique tests now run: `test_m6.py` 31 passed and AC-6.3 [OWN]
    skipped. `test_metrics.py` 34/34.
- **ruff** check and format: clean.
- **Budgets** (`keys.py`): technique 604 / 700 lines and 8 / 8 keys; outcome 559 / 560; pose keys 6 / 6; decoder
  557 / 560; ball + event 1,750 / 1,750.
- **Correction:** A's commit body says "5,178 s of detection". 5,178 s is women's processing total; detection alone is
  3,052 s (the AC-6.4 table).
- **Cleanup:** the B worktree, the trial and snapshot folders and the pytest folders are deleted. `finalA/`, `finalB/`,
  `simdumpA/`, `simdumpB3/`, `explore/`, `tp/<clip>/pose_final.parquet` and the scripts and logs named here are kept in `runs/m6r1/` (1.2 GB). No process of mine
  is running.

## Questions (CURRENT › Questions)
- **56.** 7.C.2 from a camera behind and above: keep the image rule, or report a paddle-above-wrist only when it rises
  more than a level paddle can (which turns the simulator's paddle-up FAULTs uncertain)?
- **57.** The technique constants beyond the 8-key cap; the knee band has no column.
- **58.** K20 and set_at_opponent_contact share a name but not a definition.

## Not verified
- Real-footage technique verdicts: QC's keyframe review is round 2's. The knee readings on the roster clips look wrong
  (above).
- B's one D-PUB change, Orlando 890.52, was not checked on the frames.
- stroke_side is not built: it is not one of the eight checks and has no verdict. AC-6.3 [OWN] grades it with the
  keyframes, given handedness; it comes with round 2's real-footage work.
- `tools/replay_stage.py` passes no ball or camera to the outcome stage, so B does nothing there (it already passed no
  pose for the kitchen rule). B was measured with `pba reanalyze` only.
- The technique pose was decoded with FFmpeg; the frozen event pose with Media Foundation (round 6). QC's re-run of the
  technique pose should use FFmpeg.
