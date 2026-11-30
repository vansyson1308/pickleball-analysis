# M3 round 1 evidence (2026-11-11 to 2026-11-12)

Hypothesis: the 2-D track is the match ball; selection uses temporal support across the clip instead of committing to one detection at each frame. Baseline `8d039fc` (QC-only changes after `3c85327`). No detector, inference threshold, event, physics or identity implementation changes in the ball-only candidate.

## Tracker and contract

The tracker normalizes image coordinates by the image diagonal. It removes oversized candidates and places with at least five seconds of accumulated detector responses in neighbouring spatial cells. It builds concurrent motion paths, then gives the longest supported paths exclusive output intervals. Short or motionless fragments do not produce rows. Interpolation is limited to 0.16 seconds between linked observations and never crosses an interval owned by another path. `x/y/z` remain NaN; source is `det` or `interp`.

The persistence measurement on Daytona showed the offending stationary candidate had 7.62 seconds of nearby responses, while the labelled true-ball candidates had median 0.48 seconds and maximum 1.89 seconds. The five-second cutoff is based on that real-stream separation, not a fixture location. The 0.025-diagonal size limit is 55.1 px at 1080p; the labels' balls are at most 40 px. No clip name, scenario, seed, label or fixture coordinate enters production code. Second-ball ownership and insert/outro handling remain later work.

Budget: 14 ball keys; 141 nonblank/noncomment tracker lines (caps 14 / 350). Existing identity stays 25 keys / 1,023 lines. `max_gap_frames` is replaced by `max_gap_s`; the existing config-key unit assertion is migrated to the new name, with no relaxed assertion. Six new ball unit cases cover temporal support, resolution/FPS/stride invariance, long gaps, empty output, reordered candidates and byte determinism. Two integration cases prove that emptying the output ball/rallies cannot change players or the proposal, in automatic and roster modes. Focused unit run: 40 passed.

## Before measurements

`tests/acceptance/test_m3_ball.py`: **8 failed, 1 xfailed**, 426.96 s. The xfail is the deliberately deferred second-ball case.

| Sim case | Recall | Wrong | Stray |
|---|---:|---:|---:|
| end_change_match | .928637 | .071279 | .320814 |
| high_fps | .936402 | .061203 | .364563 |
| high_fps + static | .754923 | .245077 | .399117 |
| high_fps + graphic | .931346 | .066259 | .364871 |

Public baseline: both AC-3.0a gates FAIL. Orlando correct/wrong .458/.542, static .542, 170 oversized det rows; Daytona .316/.669. Full probe outputs are preserved in `runs/m3r1/before-<id>-ball.log`. Candidate/detection streams are unchanged:

| Video | SHA256 of detections | Ball rows | Rally count | Ball-stage s | Identity | All four / at least three |
|---|---|---:|---:|---:|---|---|
| pirates-orlando-men | `81d97c3dc089ce8d53b878b2f9bab36bb4a46503f8e57d73bea8e6a92954da99` | 49,521 | 5 | 1.547 | 129/130 | .852/.988 |
| pirates-daytona | `c903eace71bb894054bae3fa6df3661cbb9fdf5411310decde3d0b3c3a38ecc9` | 44,524 | 5 | 1.537 | 55/55 | .904/.995 |

Own1 fixed stream SHA256 `283ac61d21e20f85e5138e8218ae53d380ca79a5d3a863e3e920cd9fc84319ab`: L5 .705/.812. W 108k before: 89.9 s, 431,950 rows. Prior accepted full suite: 475 passed / 159 skipped; current M3 gates were then added by QC.

## Existing integration dependency (authorized zero-diff separation)

`pipeline.py` passes `rallies_from_ball(ball)` into `track_players`; `track/players.py` uses its boundaries in `segment_tracks`, and automatic proposal also checks whether rallies exist. Therefore changing only `track/ball.py` can change player ids. This contradicts the task's assumption that identity does not read the ball output.

Measured ball-only candidate: own1 L5 **.667/.812**, with unchanged L1/L2 and first-half L4 **.638 -> .606**. Orlando player correctness **129/130 -> 88/130**, while coverage is .884/.988 and rally count **5 -> 44**. These failures are not hidden or fixed by changing tests. Owner/QC authorized the separation on 2026-11-11: the M0 tracker from `3c85327` is moved verbatim to `events/identity_activity.py`, with its frozen defaults and the unchanged `rallies_from_ball`; only identity/proposal/tag inputs use it. The output ball, rallies, corrections and review remain on the new tables. This compatibility path has no new YAML keys and is deleted in M4. Its original functions/classes match the reference AST exactly. The superseded full/smoke/review jobs were stopped when this authorized integration change became necessary; their partial logs are retained and do not count as passes.

## After measurements

Standalone M3 acceptance: **8 passed, 1 xfailed**, 582.67 s. The ball implementation was unchanged during the subsequent authorized pipeline separation; the final full suite also passes these gates.

| Sim case | Recall before -> after | Wrong before -> after | Stray before -> after |
|---|---:|---:|---:|
| end_change_match | .928637 -> .980210 | .071279 -> .006373 | .320814 -> .000000 |
| high_fps | .936402 -> .987759 | .061203 -> .006120 | .364563 -> .002670 |
| high_fps + static | .754923 -> .985631 | .245077 -> .006120 | .399117 -> .002676 |
| high_fps + graphic | .931346 -> .987759 | .066259 -> .006120 | .364871 -> .002670 |

Both public streams pass **AC-3.0a**. Daytona's AC-3.0b FAIL remains expected: its 251-second window follows the other moving ball (F-v2-21, next round). Insert/outro counts are reported without tuning rallies (F-v2-19, M4). Public ball tables are byte-identical in CSV and Parquet on replay with reversed candidate order; unique frame, `det`/`interp` sources and NaN `x/y/z` checks pass.

| Public measurement | Orlando before -> after | Daytona before -> after |
|---|---:|---:|
| Correct / wrong / missing | .458/.542/.000 -> .987/.004/.008 | .316/.669/.015 -> .750/.228/.022 |
| Rows / clip fraction | 49,521/.848 -> 32,678/.560 | 44,524/.797 -> 36,959/.662 |
| Static fraction / oversized det rows | .542/170 -> .000/0 | .224/0 -> .001/0 |
| Insert / outro rows | 68/1,145 -> 0/21 | 21/346 -> 12/215 |
| Output rally count | 5 -> 44 | 5 -> 25 |
| Ball-stage seconds | 1.547 -> 4.593 | 1.537 -> 6.483 |
| Identity correctness | 129/130 -> 129/130 | 55/55 -> 55/55 |
| All four / at least three | .852/.988 -> .852/.988 | .904/.995 -> .904/.995 |
| Identity invariant violations | 0 -> 0 | 0 -> 0 |

Ball-stage times are wall time around the 2-D tracker, excluding detection loading, identity and review generation. After timings were measured during concurrent final validation, so they are reported as observed, not a controlled speed comparison. Detection SHA256 values above remained unchanged. `pba reanalyze` used the approved QC points and roster fixtures, with no inference or download; `pba qc` passes on both runs. The one existing Orlando identity mismatch is A1 at frame 6084 (101.5 s), where B2 is found.

## Identity preservation proof

Reference players came from the accepted `3c85327` runs; `8d039fc` changes only QC material. The original M0 functions/classes have identical ASTs to `3c85327`, with the import path relocated. Using the standard table writer after the separation gives these **identical before/after** `players.parquet` SHA256 values:

| Run | SHA256 before = after |
|---|---|
| own1 | `71b13a7c60294bb330bd7038b3cd6b5b6394668f24bee0178b6010f2a2542f6a` |
| pirates-orlando-men | `458ae1e7fbf0419f2fc1b4d73e81e25e951c94862d90378c59e7315af875314b` |
| pirates-daytona | `f764a1ce5f65dda2485f5ea27967e5f7d4f4a05db98287046646a83d043c2a9b` |
| pirates-women | `04a318c522b816a3b8d82d9690a051cfb95c01ddb92e6bc3c230a2cca624c12a` |

Own1 final ledger L5 is **.705/.812 -> .705/.812**. L0=1/1, L1=.682/.771, L2=.668/.768, L3=.664/.763. The unmodified QC ledger still rebuilds L4 from the new output rallies and prints .606/.749; production identity uses the frozen activity instead. That intermediate probe mismatch is recorded in CURRENT Questions, not used to tune identity. Final player bytes and L5 are unchanged. Output own1 rallies are 8 -> 16.

All four actual CLI replays also reproduce the four hashes above, and `pba qc` passes for each. The generated review pages' embedded rally ids/times match their output `rallies.parquet`; their displayed player ids/coordinates match `players.parquet`. This is an automated data-consistency check, not browser interaction. Women's output rallies are 15 -> 45; own1 8 -> 16, Orlando 5 -> 44, Daytona 5 -> 25. Rally logic was not tuned.

Smoke set: **57 passed, 3 skipped in 1532.95 s** (unchanged counts), including R15/R15b and all regression families. The two automatic-mode roster-id checks and the at-spec OWN check are the existing skips; interim own1 was measured separately above.

Full suite: **491 passed, 167 skipped, 1 expected xfail in 2587.45 s**; no failures. It includes all M2 acceptance and I5 tests, R15/R15b, and the M3 round-1 gates. The accepted M2c baseline was 475 passed / 159 skipped in 1965.02 s, before QC opened M3 and added its round-specific checks. Current skips cover later rounds/milestones and unavailable at-spec footage; the builder added no skips or weakened checks. Ruff check and format check pass (162 files); both complexity probes print OK. Browser interaction is **not verified by builder** this round; no public images, thumbnails or clips are committed.

## W scaling: all readings, including the unfavorable pair

The initial `probe_scaling.py 108000` baseline was **89.9 s**. After full tests and all replay jobs finished, an unchanged `8d039fc` reference copy was warmed on 600 frames, then the unmodified probe ran sequentially on reference and current code. The first pair was **78.1 -> 98.4 s**. Because this suggested a slowdown, the order was reversed and stage timers were added only in an ignored measurement script: current **94.8 s**, then reference **97.2 s**. Every run emitted 431,950 player rows with A1/A2/B1/B2. No production change occurred between these measurements.

| Reverse-order profile, seconds | Reference | Current |
|---|---:|---:|
| Calibration timeline | 25.302394 | 22.442826 |
| Output ball | .044775 | .081699 |
| Frozen identity activity | — | .089366 |
| Player tracking, including candidate iteration | 71.101448 | 71.137003 |
| Identity annotation | .000239 | .001035 |
| Full analyze | 97.2 | 94.8 |

The added ball/activity work costs **0.126290 s** relative to the reference ball pass; unchanged player tracking differs by **0.035555 s** in this profile. The large wall-time difference is not reproduced in the reverse pair. This supports timing variation rather than a substantial identity regression, but **W wall-time no-slowdown is inconclusive**, not claimed as a clean gate pass. L's <=60-second measurement remains QC's responsibility. All readings are retained in `runs/m3r1-scale-{before,reference,after,reverse-reference,reverse-after}-final.log`; no identity tuning was made to improve a timing number.

## Full public ball probe outputs

Unmodified `qc/probes/m3/pub_ball.py RUN GT TIMELINE --windows` output, on the fixed streams.

### pirates-orlando-men — before

```text
pirates-orlando-men: 236 labelled frames in 8 windows, R = 15 px
  B1 detector offers the ball      0.941   (ceiling with gaps <= 8 interpolated: 0.983)
  B2 track  correct 0.458   wrong place 0.542   missing 0.000
  ball rows 49521 over 49521 frames (0.848 of the clip); source: {'det': 44800, 'interp': 4721}; segments 353
  hazards: rows on a static candidate 0.542; rows inside {'insert 356.5-361s': 68, 'outro 955-974.1s': 1145}; det rows on a box > 60 px: 170
            n    b1  correct  wrong
window_t0
88         30  0.83     1.00   0.00
320        29  0.97     0.72   0.28
378        29  1.00     0.00   1.00
494        29  1.00     1.00   0.00
552        30  0.80     0.00   1.00
668        30  0.97     0.00   1.00
726        29  0.97     0.97   0.03
842        30  1.00     0.00   1.00
GATE AC-3.0a (D-PUB): FAIL — correct 0.458 < 0.92; wrong place 0.542 > 0.03; static 0.542 > 0.01; 170 rows on a box > 60 px
GATE AC-3.0b (D-PUB): FAIL — correct 0.458 < 0.92; wrong place 0.542 > 0.03; static 0.542 > 0.01; 170 rows on a box > 60 px
  (rows inside insert/outro are reported, gated with the rallies: AC-4.x)
```

### pirates-orlando-men — after

```text
pirates-orlando-men: 236 labelled frames in 8 windows, R = 15 px
  B1 detector offers the ball      0.941   (ceiling with gaps <= 8 interpolated: 0.983)
  B2 track  correct 0.987   wrong place 0.004   missing 0.008
  ball rows 32678 over 32678 frames (0.560 of the clip); source: {'det': 27742, 'interp': 4936}; segments 679
  hazards: rows on a static candidate 0.000; rows inside {'insert 356.5-361s': 0, 'outro 955-974.1s': 21}; det rows on a box > 60 px: 0
            n    b1  correct  wrong
window_t0
88         30  0.83     1.00   0.00
320        29  0.97     0.97   0.00
378        29  1.00     1.00   0.00
494        29  1.00     1.00   0.00
552        30  0.80     1.00   0.00
668        30  0.97     0.97   0.00
726        29  0.97     0.97   0.03
842        30  1.00     1.00   0.00
GATE AC-3.0a (D-PUB): PASS
GATE AC-3.0b (D-PUB): PASS
  (rows inside insert/outro are reported, gated with the rallies: AC-4.x)
```

### pirates-daytona — before

```text
pirates-daytona: 136 labelled frames in 5 windows, R = 15 px
  B1 detector offers the ball      0.721   (ceiling with gaps <= 8 interpolated: 0.853)
  B2 track  correct 0.316   wrong place 0.669   missing 0.015
  ball rows 44524 over 44524 frames (0.797 of the clip); source: {'det': 36705, 'interp': 7819}; segments 512
  hazards: rows on a static candidate 0.224; rows inside {'insert 240.5-245s': 21, 'outro 910-932.1s': 346}; det rows on a box > 60 px: 0
            n    b1  correct  wrong
window_t0
251        30  0.43     0.00   1.00
305        29  0.62     0.00   1.00
413        29  0.90     0.45   0.55
521        19  0.84     0.89   0.00
575        29  0.86     0.45   0.55
GATE AC-3.0a (D-PUB): FAIL — correct 0.316 < 0.7; wrong place 0.669 > 0.25; static 0.224 > 0.01
GATE AC-3.0b (D-PUB): FAIL — correct 0.316 < 0.75; wrong place 0.669 > 0.05; static 0.224 > 0.01
  (rows inside insert/outro are reported, gated with the rallies: AC-4.x)
```

### pirates-daytona — after

```text
pirates-daytona: 136 labelled frames in 5 windows, R = 15 px
  B1 detector offers the ball      0.721   (ceiling with gaps <= 8 interpolated: 0.853)
  B2 track  correct 0.750   wrong place 0.228   missing 0.022
  ball rows 36959 over 36959 frames (0.662 of the clip); source: {'det': 28553, 'interp': 8406}; segments 817
  hazards: rows on a static candidate 0.001; rows inside {'insert 240.5-245s': 12, 'outro 910-932.1s': 215}; det rows on a box > 60 px: 0
            n    b1  correct  wrong
window_t0
251        30  0.43     0.00   1.00
305        29  0.62     0.97   0.00
413        29  0.90     1.00   0.00
521        19  0.84     0.89   0.00
575        29  0.86     0.97   0.03
GATE AC-3.0a (D-PUB): PASS
GATE AC-3.0b (D-PUB): FAIL — wrong place 0.228 > 0.05
  (rows inside insert/outro are reported, gated with the rallies: AC-4.x)
```
