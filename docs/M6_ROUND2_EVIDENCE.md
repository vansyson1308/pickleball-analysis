# M6 round 2: technique on real footage

This is the builder's evidence, 2026-11-27. The brief is ACCEPTANCE M6 round 2 (DECISIONS D29): one part, one commit.

- Commit: `3a595e8` (the part), then docs (this file).
- Scratch: `runs/m6r2/` (not committed). It holds the scripts named below, their logs, and the final runs `final/` with
  keyframes for every near-side shot (QC stages them).

## Hypothesis

QC's review of round 1 found every knee shown on D-PUB implausible, two reach values beyond any arm, and a serve FAULT on
a non-serve (F-v2-65, F-v2-66). The hypothesis was that a reading the camera cannot support must say so:

- the player's own body instead of the simulator's;
- a physical range;
- 7.C.2's envelope;
- for the serve, the paddle seen before any accusation.

Measured on QC's two technique scenes (the gates) and on D-PUB, reported before / after and judged by QC on its own
keyframes.

## What was built

**(a) Answer 56: 7.C.2's envelope (`technique/checks.py` `serve`, `technique/__init__.py` `serve_legality`).**
- The paddle's top over the wrist that holds it is a FAULT only beyond L · tan θ + "clearly":
  - L is `technique.serve_paddle_len_m`, 0.40 m (a 15.5–16.5 in paddle held at its butt);
  - θ is the depression of the server's wrist;
  - "clearly" is `serve_clear_m`, 0.25 m, at his depth, as before.
- `serve_legality(..., paddle_px=)` takes that line in pixels. Up to the margin the criterion is seen legal; between the
  margin and the line it is unseen. Without `paddle_px` the paddle criterion is round 1's; QC's serve fixtures pass.
- **A FAULT needs the paddle seen at the contact (F-v2-66).**
  - Women's shot 103 was called FAULT by 7.C.3 alone: a fitted contact at 1.20 m and the ball above the hips in the
    image, with no paddle box within 0.1 s.
  - QC saw no service swing on the frames. An accusation now needs the server's paddle box at the contact (GRIP rule,
    as round 1). It is UNCERTAIN.
  - The simulator is unchanged by this: its FAULT cases are paddle-up serves with their box.

**(b) The physical range (SPEC v2.16).** These give no verdict; the value is kept in `value`:
- contact_in_front beyond ±1.6 m (REACH_M);
- a knee below 80° or past 190° (KNEE_RANGE; round 1 dropped readings past 190° with no value).
- I also bound the foot speeds by the run check's own `qc.max_player_speed_mps` (8 m/s): stationary_at_contact,
  backpedal and the set check. Orlando had a "stationary" flag at 9.81 m/s. No new key; Question 61.

**(c) Each player's own body (`technique/body.py` `build`, `Build`).** Read once per player from all his posed frames:
- **The shoulders' half-width.** The upper quartile of his net-facing frames' spread (near half; else far half), as a
  share of a 1 m half-width: a turned torso reads narrower. It replaces SHOULDER_HALF_M in `facing_ratio` /
  `facing_sign` (removed). The far side's facing test (backpedal) needs it too.
- **The legs.** Over his near-half frames facing the net (within TURN of his own width), the longest 5 % of legs
  (BUILD_TOP):
  - the median knee height ratio is his straight leg's ρ0;
  - the median hip-to-ankle length is his straight leg's length.
  - The knee reading becomes x = 2 (ρ − ρ0) / (tan θ · away · turn).
- Each needs 10 frames (BUILD_MIN). A player without legs read on the near half (Orlando's and women's B pair,
  who never play there) gets `uncertain` knees; one without a width gets no facing test.
- The per-player reading is in `run.json › technique_builds` (`pba analyze` and `pba reanalyze`; `MatchData.info`).
- **Are the longest legs straight?** The pose rows are the event code's windows (ball in reach) and the technique's
  targets, nothing posed for the build. Between points the ball is often in reach (picked up, bounced before the serve),
  so they include stances and walks. A seeded sample of each Daytona player's build frames (`runs/m6r2/build_look.py`
  → `explore/buildlook/`, 12 frames) shows straight legs: standing between points, waiting, picking a ball up with
  straight legs. A player who never straightens while posed would get a bent ρ0 and read straighter (the review's
  case: a 155° "straight" leg reads a true 140° as 164°); nothing in the product detects that (Question 59).

**What the build could and could not do on D-PUB.** Measured before choosing the knee's check
(`runs/m6r2/legs.py`, `perleg.py`, `fitres.py`):
- The public cameras see the near players at tan θ · away ≈ 0.10–0.15 (median per player; QC's low scene 0.19, the
  high scene 0.47).
- There, a 30° knee bend moves the height ratio by about 0.01. On Daytona:
  - the two legs of one body in one frame disagree by 0.05 in that ratio (interquartile range −0.027 to +0.025;
    simulator −0.023 to +0.022 on the high scene, −0.005 to +0.019 on the low);
  - a straight leg's ratio differs between players (ρ0 0.510–0.519 on Daytona) by more than a bend moves it.
- The build removes each player's offset but not that scatter. The scatter is not frame-to-frame jitter: the pose
  model's ratio jitters less than the simulator's (0.003 against 0.008–0.014 per frame). Its errors are slow and
  posture-bound: a knee keypoint placed at the shorts' hem (Daytona #276's left leg reads 0.67, its right 0.54), hips
  sat back, legs spread wide.
- So a knee reading must be borne out by a second, independent measurement: the leg's own length. A knee angle K
  shortens the hip-to-ankle distance to `leg_span(K, ρ0)` of the straight leg. That distance is measured across and up
  the plane through the ankles, each leg on its own, so a wide stance keeps it.
- When the length and the angle disagree by more than LEG_FIT (6 % of the leg), the reading gets no verdict, with the
  value kept. Its source: the ankle keypoint's height (±3 cm moves the plane ±0.3 m at tan θ ≈ 0.1, ±3 %), the hip
  keypoint (±2 %), the longest legs' own excess (+1–2 %).

**The check's residual** (length over the straight leg's, minus `leg_span` of the angle, per knee reading):

| | p10 | median | p90 |
|---|---|---|---|
| QC's high scene, knee_vs_waist / ready (truth ok and flag) | −0.029 | −0.014 to −0.023 | −0.000 |
| QC's low scene | −0.055 | −0.006 to −0.019 | +0.004 |
| D-PUB Orlando | −0.112 | −0.028 | +0.121 |
| D-PUB Daytona | −0.152 | −0.057 | +0.173 |
| D-PUB women | −0.092 | −0.031 | +0.142 |

On the simulator the two readings agree; on the public clips most readings do not. Every implausible knee QC named
reads deeper by the ratio than the leg's length allows (Daytona #4: 36° by the ratio, 91° by the length; #276 legs
spread wide).

**(d) Answer 57: config (`technique:` 13 / 13 keys).**
- Added: `prep_s` 1.5, `recovery_s` 0.8, `drop_serve_s` 0.8, `knee_band` [1.0, 2.0] (one key: the floor in degrees
  and the standard errors of the median), `serve_paddle_len_m` 0.40.
- Estimation internals stay named constants with unit and source: WINDOW_S, KNEE_S, SWING_S, HOLD, SEEN, PADDLE_S,
  GRIP, TURN, REACH_M, KNEE_RANGE, LEG_FIT (`checks.py`); SHOULDER_Z_M, BUILD_HALF_Q, BUILD_TOP, BUILD_MIN
  (`body.py`); CLEARLY (`__init__.py`).
- **The `band` column** (`io/tables.py`, SPEC §4.2 v2.16): the knee checks' ± in degrees; null elsewhere and for a
  reading outside the range or the leg check.
- **The caption** shows value ± band: "khuỵu gối, không gập lưng: 130 ± 6 deg — đạt".

**(e) Answer 58: K20 (`metrics/kpis.py`).**
- K20 reads the set check's `value` for that opponent contact where the technique has one, else the tracker's speed.
- The block gives `n_track`, the contacts read from the tracker (schema `rate_tracked`).
- QC's K20 fixture has no technique table: it reads the tracker as before (34/34).

**(f) The low camera's two checks.**
- **early_prep:** each wrist sample is now measured from the hips in its own frame's trunk lengths. Round 1 used one
  median trunk. A player near the low camera grows in the picture during the second before his shot, so a held
  backswing looked like motion and the reading came out 300–450 ms late (1103, 3518, 5878; `explore/prep_dbg.py`).
- **knee_vs_waist_bend: the low ball.** A shot whose own contact height the fit left empty now reads the physics
  fit's ball at the contact frame (the ball table's fitted `z` within NEAR_S, 0.07 s). Two of the scene's low balls
  had one (2105: 0.21 m, truth 0.20; 3057: 0.33 m, truth 0.35).
  - My first version read the ball's image on the hitter's plane. The review pointed out that this is a 3-D height
    outside the physics fit (AGENTS.md), so it went; both rows come out the same.
  - The other two missing rows have a wrong fitted height: 1517 fit 0.73 m (truth 0.51) and 4937 1.20 m (truth 0.57).
- **knee_vs_waist_bend: the reading.** With the rows present, the scene's 115° low balls read 125–128° by the ratio
  and are right (`ok`).
  - The scene's own keypoints are biased by about ±0.01 in the ratio there: clean projections of its joints read
    115.1° and 172.0°, its noisy keypoints 122–124° and 162°.
  - The leg's length reads them at 114–115°; the residual −0.05 is inside LEG_FIT.

## QC's technique scenes, before / after (`runs/m6r2/tech_eval.py`, scored as `test_m6.py` does)

Before is the round-1 build at `ec86413` (`tech_before.log`); after is this commit (`tech_r2d.log`).

| Check | High before | High after | Low before | Low after | Gates high / low |
|---|---|---|---|---|---|
| ready_position | .966 (113/117) | .966 (113/117) | .864 (51/59) | .864 (51/59) | .90 / .85 |
| set_at_opponent_contact | .950 (115/121) | .950 (115/121) | .970 (65/67) | .970 (65/67) | .90 / .85 |
| early_prep | .952 (20/21) | .905 (19/21) | **.700 (7/10)** | **.900 (9/10)** | .90 / .85 |
| contact_in_front | .972 (35/36) | .972 (35/36) | .955 (21/22) | .909 (20/22) | .90 / .85 |
| knee_vs_waist_bend | .964 (27/28) | .964 (27/28) | **.722 (13/18)** | **.889 (16/18)** | .90 / .85 |
| stationary_at_contact | .960 (48/50) | .960 (48/50) | 1.000 (34/34) | 1.000 (34/34) | .90 / .85 |
| backpedal | .961 (49/51) | .961 (49/51) | .971 (34/35) | .971 (34/35) | .90 / .85 |
| serve_legality (found serves) | 5/5 | 5/5 | 5/5 | 5/5 | .90 / .85 |
| confident wrong, pooled | 2 / 429 | 3 / 429 | 6 / 250 (.024) | 4 / 250 (.016) | — / ≤ .05 |

- `test_m6.py`: all pass but AC-6.3 [OWN] (40 + 34 with `test_metrics.py`: 74 passed, 1 skipped). QC's baseline today:
  38 passed, 2 failed.
- Margins are thin in three places. One more miss fails each: the high scene's early_prep (19/21), the low scene's
  early_prep (9/10) and its ready_position (51/59).
- **Per-player builds on the scenes:**
  - near team A: half-width 0.203 / 0.203 m (high scene), 0.199 / 0.199 m (low), against the simulator's 0.2;
  - ρ0 0.510 / 0.509 (high) and 0.503 / 0.502 (low), against 0.5, from 174–184 and 140–154 frames;
  - the far team B has no legs read: they never play the near half there.

**Every remaining miss on the low scene**, traced:

| Check | Frame, player | Truth | Read | Why |
|---|---|---|---|---|
| ready_position | 772, 842, 1145 A2; 2926, 4251, 4995, 5074 A1 | ok (155°) | uncertain at 150–167° | within the band of 140 / 170 |
| ready_position | 3395 A1 | flag | no row | A1's serve found at 3376, 14 frames late (truth 3362): he is inside his own recovery_s |
| set_at_opponent_contact | 3531, 6562 A1 | ok (0 m/s) | flag (0.86, 0.58 m/s) | still at the contact, moving off within the ±0.14 s slope (round 1's 1667 on the high scene) |
| early_prep | 5878 A2 | ok (+350 ms) | flag (−67 ms) | the hold drifts as he moves 0.5 m sideways close to the camera: the held wrist's offset turns in the image (37 px over 0.6 s) |
| contact_in_front | 1517 A2 | ok (0.33 m) | uncertain, 1.78 m | its fitted contact height is wrong (0.73 m against 0.51): beyond reach, no call |
| contact_in_front | 3057 A2 | flag | uncertain | no fitted contact height |
| knee_vs_waist_bend | 1517 A2, 4937 A1 | low balls | no row | the fit puts the contact at 0.73 m and 1.20 m (truth 0.51, 0.57) |
| backpedal | 2059 A2 | flag (2.4 m/s) | ok (1.35 m/s) | the slope window starts before the step back |

**The high scene's one new miss:** early_prep 6016 A1 (truth +350 ms, read −200 ms).
- The hitter's knees bend into the low ball inside his backswing hold. The truth's posture switches at t − 0.25 s.
- The hips drop 0.12 m in one frame, so the wrist-to-hip offset steps by 0.15 trunk lengths. The hold splits in two and
  the later half is taken.
- Round 1 read it right because the step fell on the other side of the hold test. That test is borderline either way.

## D-PUB (reported; QC judges its own keyframes at the verdict)

Final runs `runs/m6r2/final/<clip>`: `pba reanalyze` at this commit with LOCO scorer models, one clip after another on
an idle machine (`final_all.sh`). Each run copies the frozen D-PUB run and the round-1 technique pose
(`runs/m6r1/tp`); this round adds no pose targets.

**Verdict counts per check and clip, ok / flag / uncertain (share uncertain).** Before is round 1's final runs
(`runs/m6r1/finalB`); after is this commit (`runs/m6r2/final/tech_report.md`).

| Check | Orlando before | Orlando after | Daytona before | Daytona after | women before | women after |
|---|---|---|---|---|---|---|
| ready_position | 23 / 128 / 324 (.68) | 13 / 65 / 397 (.84) | 16 / 174 / 341 (.64) | 14 / 59 / 458 (.86) | 1 / 18 / 150 (.89) | 5 / 12 / 152 (.90) |
| set_at_opponent_contact | 212 / 306 / 13 (.02) | 212 / 305 / 14 (.03) | 251 / 334 / 13 (.02) | 251 / 334 / 13 (.02) | 76 / 108 / 5 (.03) | 76 / 108 / 5 (.03) |
| early_prep | 29 / 22 / 75 (.60) | 30 / 21 / 75 (.60) | 46 / 23 / 78 (.53) | 42 / 27 / 78 (.53) | 8 / 8 / 13 (.45) | 8 / 8 / 13 (.45) |
| contact_in_front | 42 / 19 / 165 (.73) | 34 / 12 / 180 (.80) | 58 / 22 / 193 (.71) | 35 / 18 / 220 (.81) | 15 / 6 / 68 (.76) | 8 / 5 / 76 (.85) |
| knee_vs_waist_bend | 11 / 1 / 54 (.82) | 3 / 1 / 98 (.96) | 22 / 1 / 65 (.74) | 3 / 2 / 118 (.96) | 0 / 1 / 18 (.95) | 0 / 1 / 23 (.96) |
| stationary_at_contact | 78 / 46 / 107 (.46) | 78 / 45 / 108 (.47) | 85 / 55 / 138 (.50) | 85 / 55 / 138 (.50) | 39 / 15 / 35 (.39) | 39 / 15 / 35 (.39) |
| backpedal | 211 / 14 / 6 (.03) | 210 / 13 / 8 (.03) | 252 / 17 / 9 (.03) | 252 / 17 / 9 (.03) | 81 / 5 / 3 (.03) | 81 / 7 / 1 (.01) |
| serve_legality | 0 / 0 / 54 (1.00) | 0 / 0 / 54 (1.00) | 1 / 0 / 31 (.97) | 1 / 0 / 31 (.97) | 0 / 1 / 15 (.94) | 0 / 0 / 16 (1.00) |

- Technique rows: 1,976 / 2,260 / 694 (round 1: 1,940 / 2,225 / 689). The extra rows are knee_vs_waist_bend: shots
  whose own contact height the fit left empty but whose ball the fit has at the contact.
- **Serve FAULTs: none on any clip.** Women's 103 is UNCERTAIN: no paddle box at the contact (F-v2-66). Daytona 68
  stays OK as a drop serve; QC found it unverifiable (the server at the picture's edge).
- **Speeds above 8 m/s:** one reading each of stationary_at_contact (9.81 m/s), backpedal and the set check, all on
  Orlando: no verdict, value kept (none on Daytona and women).

**Each player's build** (`run.json › technique_builds`): the half-width and its frames; the leg ratio ρ0, the leg length
and their frames.

| Clip | A1 | A2 | B1 | B2 |
|---|---|---|---|---|
| Orlando | 0.203 m (18,927); 0.522, 0.827 m (783) | 0.217 m (15,988); 0.501, 0.832 m (612) | 0.184 m (16,551); no legs | 0.188 m (17,075); no legs |
| Daytona | 0.232 m (5,111); 0.511, 0.811 m (170) | 0.215 m (8,789); 0.514, 0.873 m (386) | 0.208 m (8,771); 0.514, 0.958 m (336) | 0.215 m (9,374); 0.506, 0.916 m (350) |
| women | 0.151 m (4,026); 0.481, 0.731 m (98) | 0.182 m (12,770); 0.487, 0.790 m (505) | 0.155 m (4,240); no legs | 0.171 m (5,511); no legs |

- "No legs": B never plays the near half on Orlando and women, so their knees are `uncertain` (far-side
  ready_position: `flag` only when the wrist is down).
- The women's ρ0 below 0.5 and their shorter legs are what one expects of their keypoints and height. Daytona's
  sampled build frames are straight legs (above, (c)).

**knee_vs_waist_bend with a verdict** (all near side, value ± band):
- **Orlando:** #27 A1 73.41 s 112 ± 5 ok; #107 A1 364.08 s 112 ± 7 ok; #150 A1 467.72 s 180 ± 1 flag; #151 A2
  468.92 s 130 ± 12 ok.
- **Daytona:** #131 A2 393.18 s 130 ± 6 ok; #163 B2 490.32 s 87 ± 16 ok; #182 B1 520.39 s 179 ± 1 flag; #209 B2
  594.78 s 172 ± 5 flag; #266 B1 754.17 s 128 ± 6 ok.
- **women:** #7 A1 13.71 s 165 ± 9 flag.
- I looked at all ten on the frames (`runs/m6r2/explore/kfC`, `runs/m6r2/final/<clip>/keyframes`). Each line gives
  the reading, then what the frame shows:
  - Orlando #27 and #107: 112°, legs bent into a dink at about 130°, bending at the waist too. Deeper than the frame,
    and the verdict (`ok`, the knees bend) is right.
  - Daytona #131: 130°, a wide stance at about 140–150°.
  - Daytona #182 and #209: 179° and 172°, straight legs walking. Right.
  - women #7: 165°, a fairly straight forehand stance. Right.
  - **Daytona #266: 128°, wrong.** B1 bends at the waist with nearly straight legs (about 160°). The verdict should be
    `flag`.
  - Daytona #163: 87 ± 16°. A lunge with the front knee at about 120–130° and the back leg straight: the verdict is
    right, the value deeper than the frame.
  - The previous final run (before the near half's width; not kept) also decided Daytona #46 (103°),
    #62 (119°, about 140° on the frame) and #80 (108 ± 25°, a lunge); they are `uncertain` now.
  - Orlando #150: 180°, straight legs standing. Right.
  - **Orlando #151: 130 ± 12°, wrong.** A2 stands with nearly straight legs (about 165–170°); the verdict should be
    `flag` on a low ball.
  - **So of the ten knee verdicts on D-PUB, eight are right and two are wrong (Daytona #266, Orlando #151).** The right
    ones' values run deep, by 20–40° in lunges and dinks. QC judges them on its own draw.
- QC's round-1 shots now: #4, #82, #250, #276 give no knee verdict (the leg's length does not bear the reading out).
  Orlando #15's reach (−2.66 m) and Daytona #276's (2.89 m) are beyond 1.6 m: no verdict, value kept.

**K20 (Answer 58), before → after, with n_track:**
- **Orlando:** A1 67/128 → 64/128 (0); A2 50/125 → 50/125 (1); B1 73/142 → 67/142 (6); B2 64/136 → 61/136 (2).
- **Daytona:** A1 71/144 → 63/144 (3); A2 73/145 → 63/145 (1); B1 73/155 → 73/155 (1); B2 87/154 → 77/154 (3).
- **women:** A1 13/39 → 10/39 (1); A2 21/40 → 20/40 (0); B1 36/56 → 32/56 (0); B2 25/54 → 19/54 (3).
- The set check's ok count is at most K20's numerator for every player (e.g. Daytona A1 55 ≤ 63); the difference is the
  paddle up.

**Keyframes** (`pba keyframes`, every near-side shot, all three clips; QC stages them from `runs/m6r2/final/<clip>/
keyframes`): Orlando 150 of 151, Daytona 156 of 158, women 64 of 65.

**AC-6.4 and the stage (W, idle; `run.json`).**

| Clip | Ball + events (round 1) | Technique (round 1) | Reanalyze | Pose (event + technique, unchanged) | Processing total | Pose share |
|---|---|---|---|---|---|---|
| women | 79.0 s (79.7) | 7.6 s (1.0) | 109.8 s | 738 + 496 s | 5,178 s | 24 % |
| Orlando | 123.5 s (130.8) | 20.2 s (3.7) | 184.6 s | 1,615 + 1,242 s | 7,711 s | 37 % |
| Daytona | 137.8 s (140.4) | 19.4 s (4.1) | 194.9 s | 1,399 + 821 s | 10,013 s | 22 % |

- The technique stage grew by 6–17 s: the build reads every pose row once (about 0.2 ms each).
- Women's ball + events stage is 79.0 s, against a limit of 132 s; with the technique it is 86.6 s.

## Guards
- **D-PUB, against round 1's final runs** (`runs/m6r1/final_diff.py`, `runs/m6r2/metrics_diff.py`):
  - events, contacts and players are byte-identical on all three clips;
  - shots identical in every column; rallies identical in every column (end reasons, winners);
  - `metrics.json`: no difference outside K20, K22 and K23;
  - players' sha256: 458ae1e7…, f764a1ce…, 04a318c5….
- Daytona `pub_score`: end matched .878, one per point .879, winner 21 of 41 (PASS). Every probe log
  (`pub_crossings`, `pub_rallies`, `pub_events`, `pub_score`) is identical to round 1's on all three clips. Dev set:
  173/216, 22/81, 13/52.
- **AC-4.7, AC-4.1 and every simulator gate: unchanged.** The event code is untouched. The five carried acceptance
  failures are round 1's with the same values (rally count 42 vs 43, two-bounce .889, finals [True, False, False],
  parity .333 / .167), and AC-4.1 passes. Winner pairing is not re-scored on its own: the technique runs after the
  outcome and feeds nothing back, so it stays 40 of 42.
- **Budgets (`keys.py`):** technique 724 / 760 lines, 13 / 13 keys; outcome 559 / 560; pose keys 6 / 6.
- **QC paths untouched.** Ruff clean.
- **Identity frozen.** The event code is unchanged and never reads the technique's pose rows.

## Tests
- Unit: 598 passed, 1 failed in the full run (37 min). The failure was `test_tables_writers.py`'s SPEC column list,
  which did not have v2.16's `band`; fixed, and that file re-run: 13/13. I did not re-run the whole suite.
- The full unit and acceptance runs were made before the review's last two low fixes (the lookup window in seconds, the
  near half's width). After them `test_technique.py`, `test_kpis.py` and `test_tables_writers.py` pass (55), and both
  technique scenes score identically (`tech_r2e.log`).
- New tests cover:
  - the build and the knee read with it;
  - a knee without a build, outside the range, or not borne out by the leg's length;
  - the reach range and the speed bound;
  - 7.C.2's envelope, and a FAULT needing the paddle;
  - the low ball from the fit's ball;
  - a far player's width without legs;
  - the band column and caption;
  - K20 from the set check, and a glitch speed left to the tracker.
- Acceptance (`-n 6 --dist loadfile`, 49 min): 329 passed, 5 failed (the carry: AC-4.7's four and the rally count,
  same failures and values as round 1), 8 skipped. Round 1: 320 passed; the 9 more are `test_m6.py`'s low-camera
  gates.

## Reviews
An independent review of the diff (diff-reviewer) found two high and three medium items. All are fixed here or put to
QC:
- **The low ball read from the ball's image was a 3-D height outside the physics fit (AGENTS.md).** Replaced by the
  fit's own ball; the scene's rows are the same.
- **Far-side players lost their facing test** (builds read the near half only). The width now comes from the near half,
  else the far half.
- **A second pass on the fixes** found nothing serious. Two low items were fixed:
  - the fit lookup window is in seconds (NEAR_S; 2 frames at 30 fps, 4 at the roster clips' 59.94);
  - the near half's width is preferred over a pooled one, so a player who changes ends keeps the near-side knee gate's
    meaning (the far half reads about 10 % narrower);
  - D-PUB: Orlando +2 and Daytona +1 knee rows; women and both scenes unchanged. The final runs were redone at that
    code.
- **K20 counted the set check's impossible speeds.** They go to the tracker now.
- **An envelope that could not be computed fell back to the strict margin** (the accusing direction). It is now
  unseen.
- **A FAULT needing the paddle is beyond the brief.** Kept, Question 61.
- **The build's "straight" legs are not checked to be straight.** Shown on Daytona's frames, Question 59.
- Low items:
  - stale docstrings;
  - the 0.5 m direction named (DIRECTION_M);
  - BUILD_* sources;
  - `pba analyze` writes the builds to `run.json` too.

## Questions (for QC; in CURRENT › Questions)
- **59. Knees from the public cameras.** Is "mostly uncertain, a verdict only where the leg's length bears the angle out"
  the intended outcome until a side camera?
  - The decided readings still run deep in lunges.
  - The build's straight legs are taken as the longest posed legs, unchecked. Should round 3 pose stances between
    points for it?
- **60. contact_in_front's band.** From these cameras, an error δ in the fitted contact height moves the reading by
  δ / tan θ, about 7–10 δ. A band from it?
- **61. Two readings of SPEC v2.16 to confirm:** a serve FAULT needs the paddle seen at the contact; foot speeds bounded
  by `qc.max_player_speed_mps`.

## Not verified
- I did not look at the Orlando and women build frames (the render was stopped to keep the final runs idle), nor at
  every decided value QC may draw.
- Whether the round-1 technique pose covers every frame the checks would want at this code: the targets did not change
  (the five new keys hold the old constants' values), so it should. I did not re-run `pba pose --technique` to check.
- The early_prep normalisation was measured on the scenes only; on D-PUB early_prep moved by a handful
  (Daytona 46 / 23 → 42 / 27) and I did not look at those shots.
