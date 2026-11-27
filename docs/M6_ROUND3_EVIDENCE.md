# M6 round 3: honest technique on real footage, and the carry

This is the builder's evidence, 2026-11-28. The brief is ACCEPTANCE M6 round 3 (DECISIONS D30), M6's last round: part A
(honest technique on real footage) and part B (the carry), each measured on its own.

- Commits: `1d11299` (part A), then docs (this file). Part B has no commit: each item was traced first, and none could
  move its target under the guards. There is no sample ledger, because B moved no event.
- Scratch: `runs/m6r3/` (not committed). It holds the scripts named below, their logs, and the final runs `final/` with
  keyframes for every near-side shot (QC stages them).

## A — Hypothesis

A knee reading's error on real footage is what the player's own straight legs scatter by when read the way a knee is
read (a window's median), carried through his camera's depth. It is measurable per player, small on QC's scenes and
large on D-PUB.

## A — Measured before building

Scripts: `runs/m6r3/sysprobe.py`, `xprobe.py`, `wprobe.py`, `kneeerr.py`, `zsig_sim.py`.

| | QC high | QC low | D-PUB |
|---|---|---|---|
| depth factor s = tan θ · away · turn at knee rows, p50 (range) | 0.47 (0.43–0.89) | 0.20 (0.13–0.55) | 0.10–0.12 (0.05–0.26) |
| frame jitter of the height ratio | 0.014 | 0.008 | 0.005 |
| straight legs' ratio spread over single frames | 0.015–0.021 | 0.008–0.009 | 0.009–0.016 |
| the same over a knee's ±0.25 s windows (first estimator, overlapping) | 0.005 | 0.003–0.004 | 0.007–0.013 |
| **the same, shipped (non-overlapping windows)** | **0.005–0.007** | **0.004** | **0.007–0.021** |
| as a knee near straight, 1 sd (shipped) | 2–3° | 3–5° | 11–40° |
| real knee error, p80 (truth known) | 4° | 3–7° | QC: 25–40° on lunges |

- **The angle's band is set by the depth more than by the spread.** Per player the spreads overlap (QC high A1 .0068,
  Orlando A1 .0078, women A2 .0071). The same ratio error is 4–5× more degrees at D-PUB's depth (0.10) than at the high
  scene's (0.47).
- A window's median still lowers the scenes' white noise (single frames 0.015–0.021 on the high scene), and the
  ±0.25 s windows are what a knee reading is.
- **Contact height (`fit_z_sigma_m`).** On QC's high scene 90 % of the true heights lie within 1.96 sigma (honest);
  on the low scene 57 %. At QC's D-PUB cases the sigma is 5–25 mm (Question 63).

## A — What was built

**(a2) The knee's error band (`technique/body.py` `build`, `spread`, `ratio_band`; `checks.py` `Seen.knee`).**
- **`Build.leg_ratio_sd`.** Each player's straight-leg height ratio is read as a knee is read: medians over windows of
  a knee reading's size (2 · round(KNEE_S · fps) + 1 frames) that do not overlap, each with at least 3 frames.
  `leg_ratio_sd` is the robust spread (1.4826 × MAD) of those medians over the longest BUILD_TOP (5 %) of the windows.
  With fewer than BUILD_MIN such windows it falls back to the longest frames' own spread.
- **`ratio_band(knee, depth, d_rho)`.** The angle that error moves through the camera's depth: the larger of the
  readings at ρ ± d_rho, from `knee_deg`'s own formula. It is infinite for an unknown error or depth.
- **`Seen.knee` returns (median, noise band, error band).**
  - noise band = floor + n_se · spread / √n (round 2's);
  - error band = floor + max(noise, ratio_band(median, median depth, n_se · leg_ratio_sd));
  - `knee_band` [1.0, 2.0] as before (no new key).
  - A reading outside KNEE_RANGE or failing the leg check returns infinite bands, value kept.
- **knee_vs_waist_bend decides by the error band**: no verdict within it of the limit; the `band` column and the
  caption carry it.
- **ready_position keeps the noise band** (Question 62).
- **The estimator's first version used overlapping windows (one per frame).** The review showed that their longest 5 %
  come from a few stances, which shrinks the spread. With non-overlapping windows:

  | Spread | QC high A1 / A2 | QC low A1 / A2 | Orlando A1 / A2 | Daytona A1 / A2 / B1 / B2 | women A1 / A2 |
  |---|---|---|---|---|---|
  | overlapping | .0052 / .0048 | .0033 / .0042 | .0074 / .0123 | .0081 / .0138 / .0101 / .0113 | .0096 / .0074 |
  | **shipped** | **.0068 / .0053** | **.0040 / .0043** | **.0078 / .0138** | **.0124 / .0161 / .0142 / .0206** | **.0158 / .0071** |

  - QC's scenes score identically with either.
  - On D-PUB only Daytona #163 moves (87 ± 30 `ok` → 87 ± 64 `uncertain`); the first final run is kept as
    `runs/m6r3/explore/tech_report_overlap.md`.
  - **A small sample.** Each spread rests on the longest 5 % of a player's non-overlapping windows: about 10–12 on QC's
    scenes and on Daytona A1, up to about 50 on Orlando. Some may share one long stance. The review's model of
    misaligned stances gives 0.6–1.6× the true spread (the overlapping version about the same there). Its collapse,
    2–5× too small with few stances, is gone.
  - Two unit tests fail on the overlapping version and pass now.

**(a1) contact_in_front's band: built, measured, not shipped (Question 63).**
- I built the fit's height error (`fit_z_sigma_m` × 1.96, moved along the wrist's ray). It drops QC's scenes
  (35 → 29 of 36 high, 20 → 17 of 22 low) and understates D-PUB's error 7–10×.
- contact_in_front is round 2's: no band, the same call.

**(a3) "—" for a value outside the physical range (`checks.physical`, `keyframes.caption`).**
- `physical(check, value, fastest)` is the table's own range: contact_in_front within REACH_M (1.6 m), a knee within
  KNEE_RANGE (80–190°), a foot speed up to `qc.max_player_speed_mps` (8 m/s).
- Outside it the caption shows "—"; the table keeps the value.
- D-PUB values shown as "—" (all checks):

  | Clip | Dashes | Values | ready_position | contact_in_front | knee_vs_waist_bend | foot speeds |
  |---|---|---|---|---|---|---|
  | Orlando | 61 | 1,166 | 25 | 15 | 18 | 3 |
  | Daytona | 172 | 1,491 | 133 | 27 | 12 | 0 |
  | women | 15 | 409 | 7 | 8 | 0 | 0 |

  - All are `uncertain` except 7 `ready_position` flags (1 Orlando, 6 Daytona). Their verdict comes from the paddle
    being down, not from the knee.
  - On QC's 30 drawn keyframes, 5 values (Orlando) and 15 (Daytona) now show "—", and 64 and 62 are still shown
    (`runs/m6r3/qc_draw.py`).
  - The one value QC judged implausible, Orlando #253 contact_in_front 1.35 m, is inside the reach and still shown
    (Question 63).

**(a4) Stances between points: not built.**
- Every near-half player already has 98–783 build frames, and the D-PUB builds' straight legs were checked on the image
  in round 2.
- The players without legs (Orlando's and women's B pair) never play the near half, and from the far side a knee's
  flexion hardly shows.
- More pose would only cost AC-6.4.

**Lines and keys:** technique 755 / 760 lines, 13 / 13 keys (`qc/probes/m3/keys.py`). Config: one comment
(`knee_band`).

## A — QC's technique scenes (gates; `runs/m6r3/sim_replay.py` on round 2's analyses, scored as `test_m6.py`)

| Check | High round 2 | High round 3 | Low round 2 | Low round 3 | Gates high / low |
|---|---|---|---|---|---|
| ready_position | .966 (113/117) | .966 (113/117) | .864 (51/59) | .864 (51/59) | .90 / .85 |
| set_at_opponent_contact | .950 (115/121) | .950 (115/121) | .970 (65/67) | .970 (65/67) | .90 / .85 |
| early_prep | .905 (19/21) | .905 (19/21) | .900 (9/10) | .900 (9/10) | .90 / .85 |
| contact_in_front | .972 (35/36) | .972 (35/36) | .909 (20/22) | .909 (20/22) | .90 / .85 |
| knee_vs_waist_bend | .964 (27/28) | .964 (27/28) | .889 (16/18) | .889 (16/18) | .90 / .85 |
| stationary_at_contact | .960 (48/50) | .960 (48/50) | 1.000 (34/34) | 1.000 (34/34) | .90 / .85 |
| backpedal | .961 (49/51) | .961 (49/51) | .971 (34/35) | .971 (34/35) | .90 / .85 |
| confident wrong, pooled | 3 / 424 | 3 / 424 | 4 / 245 (.016) | 4 / 245 (.016) | — / ≤ .05 |

- knee_vs_waist_bend's band, p50 / p90: 6.6° / 8.2° on the high scene and 10.3° / 13.6° on the low scene. The real
  errors there are 4° and 3–7° at p80, so the band covers them.
- `test_m6.py` passes everything but AC-6.3 [OWN], and `test_metrics.py` passes 34 of 34: 74 passed and 1 skipped
  across the two files, in the acceptance run below.

## A — D-PUB (reported; QC judges its own keyframes at the verdict)

Final runs `runs/m6r3/final/<clip>`: `pba reanalyze` with `1d11299`'s code (from the working tree, just before the
commit) and LOCO scorer models, one clip after another on an idle machine (`runs/m6r3/final_all.sh`). They start
from the same copies as round 2: the frozen D-PUB runs plus `runs/m6r1/tp`.

**Verdict counts per check and clip, ok / flag / uncertain (share uncertain).** Before is round 2's final runs
(`runs/m6r2/final`); after is this round's (`runs/m6r3/final/tech_report.md`).

| Check | Orlando before | Orlando after | Daytona before | Daytona after | women before | women after |
|---|---|---|---|---|---|---|
| ready_position | 13 / 65 / 397 (.84) | 13 / 65 / 397 (.84) | 14 / 59 / 458 (.86) | 14 / 59 / 458 (.86) | 5 / 12 / 152 (.90) | 5 / 12 / 152 (.90) |
| set_at_opponent_contact | 212 / 305 / 14 (.03) | 212 / 305 / 14 (.03) | 251 / 334 / 13 (.02) | 251 / 334 / 13 (.02) | 76 / 108 / 5 (.03) | 76 / 108 / 5 (.03) |
| early_prep | 30 / 21 / 75 (.60) | 30 / 21 / 75 (.60) | 42 / 27 / 78 (.53) | 42 / 27 / 78 (.53) | 8 / 8 / 13 (.45) | 8 / 8 / 13 (.45) |
| contact_in_front | 34 / 12 / 180 (.80) | 34 / 12 / 180 (.80) | 35 / 18 / 220 (.81) | 35 / 18 / 220 (.81) | 8 / 5 / 76 (.85) | 8 / 5 / 76 (.85) |
| **knee_vs_waist_bend** | 3 / 1 / 98 (.96) | **2 / 1 / 99 (.97)** | 3 / 2 / 118 (.96) | **0 / 0 / 123 (1.00)** | 0 / 1 / 23 (.96) | **0 / 0 / 24 (1.00)** |
| stationary_at_contact | 78 / 45 / 108 (.47) | 78 / 45 / 108 (.47) | 85 / 55 / 138 (.50) | 85 / 55 / 138 (.50) | 39 / 15 / 35 (.39) | 39 / 15 / 35 (.39) |
| backpedal | 210 / 13 / 8 (.03) | 210 / 13 / 8 (.03) | 252 / 17 / 9 (.03) | 252 / 17 / 9 (.03) | 81 / 7 / 1 (.01) | 81 / 7 / 1 (.01) |
| serve_legality | 0 / 0 / 54 (1.00) | 0 / 0 / 54 (1.00) | 1 / 0 / 31 (.97) | 1 / 0 / 31 (.97) | 0 / 0 / 16 (1.00) | 0 / 0 / 16 (1.00) |

- Only knee_vs_waist_bend moves: 1 / 5 / 1 verdicts change, every one to `uncertain`, with the value kept. Every other
  check is round 2's, row for row: the same verdicts, values and bands within 6e-14.
- **Serve FAULTs: none on any clip** (nothing to confirm).
- **K20:** every player's value equals round 2's.

**Every D-PUB knee verdict, value ± band, against QC's reading of the frame** (`runs/m6r3/qc_draw.py`; QC's nine from
`qc/audits/m6_round2_review.json`):

| Shot | Round 2 | Round 3 | QC on the frame | Round 3: verdict, covered |
|---|---|---|---|---|
| Orlando #27 A1 | 112 ± 5 ok | 112 ± 22 ok | ~140–150° | right, not covered |
| Orlando #107 A1 | 112 ± 7 ok | 112 ± 20 ok | ~140–150° | right, not covered |
| Orlando #150 A1 | 180 ± 1 flag | 180 ± 28 flag | straight | right, covered |
| Orlando #151 A2 | 130 ± 12 ok (**wrong**) | 130 ± 51 uncertain | ~165–175° | — |
| Daytona #131 A2 | 130 ± 6 ok | 130 ± 34 uncertain | ~150–160° | — |
| Daytona #163 B2 | 87 ± 16 ok | 87 ± 64 uncertain | ~110–120° | — |
| Daytona #182 B1 | 179 ± 1 flag | 179 ± 48 uncertain | straight | — |
| Daytona #209 B2 | 172 ± 5 flag | 172 ± 67 uncertain | straight | — |
| Daytona #266 B1 | 128 ± 6 ok (**wrong**) | 128 ± 53 uncertain | ~170° | — |
| women #7 A1 | 165 ± 9 flag | 165 ± 66 uncertain | (builder: fairly straight) | — |

- **Wrong: 0 on every clip** (round 2: 1 on Orlando, 1 on Daytona). **Covered: 1 of 3 (gate 80 %): fails.**
- Orlando #27 and #107 read 30° deeper than the frame with a band of ± 20–22°. A1's straight legs are steady (spread
  .0078), so his scatter cannot reach that error.
- The error is the posture's: the hips sitting back read as the knee moving forward (Question 64). The bias QC
  describes (0° on straight legs, 25–40° in lunges) is this one.
- Five right verdicts became `uncertain` (Daytona #131, #163, #182, #209 and women #7), and so did round 2's two
  wrong ones.

**AC-6.4 and the stage (W, idle; `run.json`).**

| Clip | Ball + events (round 2) | Technique (round 2) | Reanalyze | Pose share of the total (unchanged) |
|---|---|---|---|---|
| women | 79.5 s (79.0) | 7.7 s (7.6) | 110.2 s | 24 % |
| Orlando | 130.7 s (123.5) | 22.5 s (20.2) | 191.1 s | 37 % |
| Daytona | 136.5 s (137.8) | 19.3 s (19.4) | 192.7 s | 22 % |

- The event code is unchanged, so its ±7 s is the machine's own variation; this round's first final run read Orlando
  at 123.7 s.
- Women's stage is 79.5 s against the limit of 132 s. AC-6.4 passes: no pose was added.
- **Keyframes** (every near-side shot; QC stages them from `runs/m6r3/final/<clip>/keyframes`): Orlando 150 of 151,
  Daytona 156 of 158, women 64 of 65.

## B — the carry: traced, nothing shipped

- **F-v2-60, the server's pose as scorer evidence.**
  - Its targets are AC-4.7's rally count (42 of 43) and the paired winners (40 of 42).
  - Every AC-4.7 scene is built without pose. `qc/sim/scenarios.make` uses `DetConfig(seed=...)` with `pose=False`
    for full_game, end_change_match, parity_errors, two_bounce_faults and nvz_faults. Only nvz_faults_pose and the two
    technique scenes have keypoints.
  - So the server's pose cannot move a rally there. On D-PUB it would move events with no AC-4.7 target to show for
    it. Not built.
- **F-v2-63's net end (end_change_match 236.97).** This is one of the two misses that hold the paired winners at 40 of
  42 (`runs/m6r3/netend.py`, `explore/netend.log`).
  - The ball's end is decoded right. B2's shot at 244.00 s falls at the net on his own half: a decoded bounce at
    245.13 s at (5.41, 6.83) m. So `play` gives the `net` end, and A wins.
  - The next serve overrules it (`_choose`). The truth's rally 19, A2's one-shot serve fault at 250.50–251.54 s, is
    not decoded (F-v2-60). The next decoded serve is B1's at 258.97 s, and a side-out there says B won 236.97.
  - So the miss is F-v2-60's, not the net end's. The rally count's missing rally is the same serve fault.
  - The other paired miss, 538.13, is a far-side lob whose last detection the ray bound does not put outside (M6
    round 1 B).
- **F-v2-61, the identity swaps (parity_errors 53.00, 249.43).** parity_errors has no pose either, so pose cannot
  re-identify the partners there. Identity is unchanged and players are byte-identical.
- So AC-4.7 stays at its carried values: rally count 42 of 43, winner 40 of 42 paired.

## Guards

- **D-PUB, against round 2's final runs** (`runs/m6r1/final_diff.py`, `runs/m6r2/metrics_diff.py`):
  - events, contacts and players are byte-identical on all three clips, and so are shots and rallies in every column;
  - `metrics.json` has no difference outside K20, K22 and K23;
  - players' sha256: 458ae1e7…, f764a1ce…, 04a318c5…;
  - technique differs only in knee_vs_waist_bend's band and verdict. Every other row's value and band is round 2's
    (within 6e-14: the depth product is formed in another order).
- Daytona `pub_score`: end matched .878, one per point .879, winner 21 of 41 (PASS).
- Every probe log each clip has (`pub_ball`, `pub_crossings`, `pub_events`, `pub_rallies`, `pub_score`) is identical
  to round 2's.
- Dev set: 173/216, 22/81, 13/52.
- **AC-4.7, AC-4.1 and every simulator gate: unchanged.** The event code is untouched, and the technique runs after
  the outcome and feeds nothing back.
  - The five carried acceptance failures are round 2's with the same values: the rally count and winner (42 vs 43),
    two-bounce .889, the full games' finals, parity .333 / .167.
  - AC-4.1 passes. Winner pairing stays 40 of 42.
- **Budgets (`keys.py`):** technique 755 / 760 lines, 13 / 13 keys; outcome 559 / 560; pose keys 6 / 6.
- **QC paths untouched.** Ruff clean.

## Tests

- Unit, whole suite at `1d11299`: 603 passed (26.7 min, alongside the acceptance run). QC's L run of round 2: 599.
- Acceptance (`-n 6 --dist loadfile`, 36.1 min): 329 passed, 5 failed (the carry, same failures and values as round 2),
  8 skipped.
- Both suites ran after the final D-PUB runs, on the committed code.
- New or changed tests in `tests/unit/test_technique.py`:
  - the straight legs' scatter over windows, with white noise against the frames' own spread;
  - one sample per window of the longest stances: per-stance ratio errors and leg lengths, frames out of order;
  - a few stances (30 of 17 frames, apart): the spread is a knee window's (median of 8 seeds within 0.6–1.6×). Both
    of these fail on the overlapping version (`runs/m6r3/explore/test_old.py`);
  - `ratio_band`: zero error, depth, past straight, unknown error;
  - knee_vs_waist_bend decides by the scatter (140° goes `ok` → `uncertain` at a spread of 0.03) and ready_position
    by the noise;
  - captions: "—" for −3.84 m, 255° and 8.18 m/s at 8 m/s.

## Reviews

An independent review of the diff (diff-reviewer) ran three times.
- **First pass:**
  - a contact band that was shown but ignored was removed (Question 63);
  - ready_position's band went to Question 62;
  - (a2)'s coverage went to Question 64;
  - a table test was added;
  - `abs(depth)` was fixed;
  - the config comment and the docstrings were fixed.
- **Second pass, high:** the straight-leg spread used overlapping windows, whose longest 5 % come from few stances.
  - Fixed: non-overlapping windows (above).
  - Its unit test had one leg length, so the selection never ran. Replaced by the per-stance test.
- **Second pass, medium:**
  - the band's model is symmetric, while QC's error grows with the bend (Question 64);
  - the code cites Questions 62–63, written in this hand-back.
- **Second pass, low:**
  - docstrings fixed: the fallback, the test helper and "in time order" (the build now sorts);
  - the round-2 product order (within 6e-14, stated above);
  - the `fastest` default (`np.inf`) kept: only `write_keyframes` calls it, with the config value.
- **Third pass, on the fix:**
  - the collapse is resolved and the binning has no bug (NaN frames, window 0, empty input, the slices);
  - a medium remains, the small sample above, which is not specific to the overlap. One median per contiguous posed
    run, and a count in `run.json`, would be the next step; not done this round (5 lines left in the budget);
  - the first new test did not separate old from new; the few-stances test does;
  - the evidence numbers were stale, now fixed.

## Questions (for QC; in CURRENT › Questions)

- **62. ready_position's band.** The error band drops QC's low scene (51 → 27 of 59). Keep the noise band, or the
  error band with camera-aware ready truth?
- **63. contact_in_front's band.** The fit's height sigma is honest on the high scene but understates D-PUB 7–10×;
  shipping it drops both scenes. The rule with re-based truth, a camera bound, or carried?
- **64. The hips back.** Covering the knee's error on D-PUB needs the posture term. That term costs QC's low scene
  knee_vs_waist_bend (16 → 10 of 18) unless its truth is camera-aware. As shipped, 0 wrong but 1 of 3 covered.

## M6's close (D30)

- **AC-6.1** (angle and geometry fixtures): pass.
- **AC-6.2** (both scenes): pass, the same as round 2.
- **AC-6.4** (pose ≤ 50 %): pass, 24 % / 37 % / 22 %.
- **AC-6.5** (K22 / K23): pass (`test_metrics.py` 34 of 34).
- **AC-6.3 [OWN]** waits for D-OWN.
- **Root causes for the owner on D-PUB's knees** (Questions 62–64):
  - the cameras' depth, 0.05–0.26: a 30° bend moves the height ratio by about 0.01;
  - the keypoint model's posture-bound error, 0.007–0.021 over a window;
  - the hips-back ambiguity, which grows with the bend.
- **AC-4.7 and the D-PUB carry** stay at their values (part B): F-v2-60 (no pose in AC-4.7's scenes), F-v2-63's net
  end (overruled by F-v2-60's missed serve fault) and F-v2-61.

## Not verified

- QC's own review of the D-PUB knee verdicts and keyframes (at the verdict). The frame angles above are QC's round-2
  readings of the same shots.
- Part B's items on D-PUB: not built, so not measured there.
- The hips-back term (Question 64) and the error band for ready_position (Question 62) were measured with the first,
  overlapping estimator; the shipped one's spread is 1.0–1.2× as wide on QC's low scene.
