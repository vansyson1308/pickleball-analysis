# M3 round 2 evidence — whole-flight coverage

Baseline: `02bf4b5` (QC-only changes after accepted `1b70f6c`). QC explicitly authorized three commits in order: A session-length correction; B near-camera size correction; C the hypothesis that faint candidates support a flight without inventing one. No events, 3-D, ownership, advertisement handling, new weights or downloads.

## Baseline and preservation

The two new acceptance tests both fail before changes: long-session worst recall **.785714**, versus required .95; faint-stream recall **.584353**, wrong **.015434**, stray **.005296**, 2,266 rows. The command completed with 2 failures in 262.87 s (`runs/m3r2-gates-before-final.log`). QC's updated public labels have 347 Orlando and 300 Daytona centres; the current gate is measured on this grown sample, not round 1's smaller sample.

All three public detection files, player tables and run metadata were copied to `runs/m3r2/before/` before any refresh. Own1 is never regenerated. Initial hashes:

| Stream | Original detections SHA256 | Original players SHA256 |
|---|---|---|
| own1 | `283ac61d21e20f85e5138e8218ae53d380ca79a5d3a863e3e920cd9fc84319ab` | `71b13a7c60294bb330bd7038b3cd6b5b6394668f24bee0178b6010f2a2542f6a` |
| Orlando | `81d97c3dc089ce8d53b878b2f9bab36bb4a46503f8e57d73bea8e6a92954da99` | `458ae1e7fbf0419f2fc1b4d73e81e25e951c94862d90378c59e7315af875314b` |
| Daytona | `c903eace71bb894054bae3fa6df3661cbb9fdf5411310decde3d0b3c3a38ecc9` | `f764a1ce5f65dda2485f5ea27967e5f7d4f4a05db98287046646a83d043c2a9b` |
| Women | `d4ec934aadc60f17563d4154f8d6997e284f68d761bc15eebd1b4c54ab41b445` | `04a318c522b816a3b8d82d9690a051cfb95c01ddb92e6bc3c230a2cca624c12a` |

## A — session length

A place must occupy at least **0.006 of session time**, with at least **5 seconds** of evidence for short clips. This replaces the unconditional cumulative five-second cutoff. The minimum prevents calling a short flight a fixture; the session fraction prevents repeated visits in long matches from accumulating without limit. The 0.006 fraction lies between the previously measured Daytona true-ball neighbourhood maximum (1.89/932 seconds) and the offending recurring candidate (7.62/932 seconds). No position from those measurements enters production code.

Budget: the unused future 3-D `ball.radius_m` setting is replaced by `static_fraction`, keeping 14 ball keys. No implemented physics uses the removed setting. A unit case checks a flight in a 15-minute recording and five copies in a 75-minute recording: all expected rows and positions survive. Existing short-clip/FPS/stride tests are unchanged. Focused units: **33 passed**.

On the unchanged public streams, A preserves the labelled numbers: Orlando correct/wrong **.908/.012**, Daytona all windows **.737/.220**, not-second-ball **.913/.033**. Static fractions remain **.000/.001**, no det row above 130 px. Orlando's grown-sample gate and Daytona's completeness gate remain for B/C; they are not claimed as passes here. Ball rows and placeholder rally counts remain Orlando **32,678 / 44**, Daytona **36,959 / 25**, women **11,769 / 45**. No inference in A.

Direct 2-D scoring of the same nine games restores all 13,199 lost rows: **68,562 -> 81,761**. Recall range **.785714–.847405 -> .972038–.986970**; maximum wrong **.008755 -> .007102**, maximum stray **.000367 -> .000303**. The end-to-end A acceptance run passes: **9 passed, 1 deselected (faint, part C), 1 expected second-ball xfail in 852.45 s**. This includes all eight AC-3.0a tests. Ruff and the 14-key/141-line budget pass. B/C and final validation follow.

Repeating each actual public stream four times, without inference, also removes the length effect: Orlando retains **.948191 -> 1.000000** of the rows per copy (30,985 -> 32,678); Daytona **.931167 -> 1.000000** (34,415 -> 36,959). Every one of the four copies has the same row count as the standalone clip after A. Logs: `runs/m3r2-A-repeat-public-final.log`; numeric inputs/outputs stay untracked.

| Game | Recall before -> A | Wrong before -> A | Stray before -> A | Rows before -> A |
|---|---|---|---|---|
| 1 | 0.835458 -> 0.983761 | 0.007784 -> 0.006039 | 0.000000 -> 0.000000 | 6286 -> 7378 |
| 2 | 0.805447 -> 0.980919 | 0.008755 -> 0.005837 | 0.000367 -> 0.000303 | 10885 -> 13191 |
| 3 | 0.809855 -> 0.972038 | 0.006331 -> 0.005804 | 0.000000 -> 0.000000 | 7735 -> 9267 |
| 4 | 0.785714 -> 0.982523 | 0.007751 -> 0.006991 | 0.000000 -> 0.000000 | 5223 -> 6513 |
| 5 | 0.805066 -> 0.981700 | 0.007957 -> 0.005967 | 0.000000 -> 0.000000 | 6131 -> 7448 |
| 6 | 0.840610 -> 0.977117 | 0.007365 -> 0.007102 | 0.000000 -> 0.000000 | 3227 -> 3745 |
| 7 | 0.827583 -> 0.986970 | 0.007433 -> 0.005689 | 0.000000 -> 0.000000 | 9102 -> 10820 |
| 8 | 0.825794 -> 0.981061 | 0.007898 -> 0.006977 | 0.000000 -> 0.000000 | 10873 -> 12886 |
| 9 | 0.847405 -> 0.981854 | 0.008180 -> 0.006581 | 0.000000 -> 0.000000 | 9100 -> 10513 |

## Public measurements by part

A/B use the unchanged saved stream. Each part writes a scratch ball table from the production tracker, measures its wall time, computes the unchanged placeholder rally function, and runs the unmodified QC probe. Final C also runs the actual CLI reanalysis. Women has no published ball-centre fixture, so its counts/runtime are reported without a ball-accuracy claim.

### before

| Video | Stored boxes/frame | Ball rows | Ball seconds | Rallies |
|---|---:|---:|---:|---:|
| pirates-orlando-men | 1.104401 | 32678 | 2.951 | 44 |
| pirates-daytona | 1.184431 | 36959 | 4.557 | 25 |
| pirates-women | 0.619676 | 11769 | 2.484 | 45 |

```text
pirates-orlando-men: 347 labelled frames in 13 windows, R = 15 px; stored ball boxes per frame 1.10
  all windows      n 347 | B1 conf>=0.25 0.853, any 0.853, ceiling 0.916 | track correct 0.908  wrong place 0.012  missing 0.081
  not second_ball  n 347 | B1 conf>=0.25 0.853, any 0.853, ceiling 0.916 | track correct 0.908  wrong place 0.012  missing 0.081
  ball rows 32678 (0.560 of the clip); source {'det': 27742, 'interp': 4936}; segments 679
  hazards: rows on a static place 0.000; rows inside {'insert 356.5-361s': 0, 'outro 955-974.1s': 21} (reported); det rows on a box > 130 px: 0
                        n  b1_conf    b1  correct  wrong
window_t0 kind
88        flight       30     0.83  0.83     1.00   0.00
291       flight       30     0.90  0.90     1.00   0.00
320       flight       29     0.97  0.97     0.97   0.00
349       flight       18     0.89  0.89     0.83   0.00
378       flight       29     1.00  1.00     1.00   0.00
494       flight       29     1.00  1.00     1.00   0.00
523       flight       17     0.59  0.59     0.71   0.12
552       flight       30     0.80  0.80     1.00   0.00
639       flight       25     0.68  0.68     0.80   0.00
668       flight       30     0.97  0.97     0.97   0.00
697       near_camera  21     0.14  0.14     0.19   0.10
726       flight       29     1.00  1.00     1.00   0.00
842       flight       30     1.00  1.00     1.00   0.00
GATE AC-3.0a (all windows): FAIL — correct 0.908 < 0.92
GATE AC-3.0c (not second_ball): FAIL — correct 0.908 < 0.92
GATE AC-3.0b (all windows): FAIL — correct 0.908 < 0.92
```

```text
pirates-daytona: 300 labelled frames in 11 windows, R = 15 px; stored ball boxes per frame 1.18
  all windows      n 300 | B1 conf>=0.25 0.703, any 0.703, ceiling 0.877 | track correct 0.737  wrong place 0.220  missing 0.043
  not second_ball  n 242 | B1 conf>=0.25 0.731, any 0.731, ceiling 0.909 | track correct 0.913  wrong place 0.033  missing 0.054
  second_ball      n  58 | B1 conf>=0.25 0.586, any 0.586, ceiling 0.741 | track correct 0.000  wrong place 1.000  missing 0.000
  ball rows 36959 (0.662 of the clip); source {'det': 28553, 'interp': 8406}; segments 817
  hazards: rows on a static place 0.001; rows inside {'insert 240.5-245s': 12, 'outro 910-932.1s': 215} (reported); det rows on a box > 130 px: 0
                        n  b1_conf    b1  correct  wrong
window_t0 kind
170       flight       25     0.80  0.80     0.96   0.04
251       second_ball  30     0.43  0.43     0.00   1.00
305       flight       29     0.62  0.62     0.97   0.00
386       second_ball  28     0.75  0.75     0.00   1.00
413       flight       29     0.90  0.90     1.00   0.00
494       flight       27     0.52  0.52     0.85   0.15
521       flight       19     0.84  0.84     0.89   0.00
575       flight       29     0.86  0.86     0.97   0.03
710       flight       29     0.72  0.72     1.00   0.00
764       flight       29     0.45  0.45     0.66   0.00
818       flight       26     0.92  0.92     0.92   0.08
GATE AC-3.0a (all windows): PASS
GATE AC-3.0c (not second_ball): FAIL — correct 0.913 < 0.93
GATE AC-3.0b (all windows): FAIL — correct 0.737 < 0.75; wrong place 0.220 > 0.05
```

### A

| Video | Stored boxes/frame | Ball rows | Ball seconds | Rallies |
|---|---:|---:|---:|---:|
| pirates-orlando-men | 1.104401 | 32678 | 3.281 | 44 |
| pirates-daytona | 1.184431 | 36959 | 4.980 | 25 |
| pirates-women | 0.619676 | 11769 | 1.868 | 45 |

```text
pirates-orlando-men: 347 labelled frames in 13 windows, R = 15 px; stored ball boxes per frame 1.10
  all windows      n 347 | B1 conf>=0.25 0.853, any 0.853, ceiling 0.916 | track correct 0.908  wrong place 0.012  missing 0.081
  not second_ball  n 347 | B1 conf>=0.25 0.853, any 0.853, ceiling 0.916 | track correct 0.908  wrong place 0.012  missing 0.081
  ball rows 32678 (0.560 of the clip); source {'det': 27742, 'interp': 4936}; segments 679
  hazards: rows on a static place 0.000; rows inside {'insert 356.5-361s': 0, 'outro 955-974.1s': 21} (reported); det rows on a box > 130 px: 0
                        n  b1_conf    b1  correct  wrong
window_t0 kind
88        flight       30     0.83  0.83     1.00   0.00
291       flight       30     0.90  0.90     1.00   0.00
320       flight       29     0.97  0.97     0.97   0.00
349       flight       18     0.89  0.89     0.83   0.00
378       flight       29     1.00  1.00     1.00   0.00
494       flight       29     1.00  1.00     1.00   0.00
523       flight       17     0.59  0.59     0.71   0.12
552       flight       30     0.80  0.80     1.00   0.00
639       flight       25     0.68  0.68     0.80   0.00
668       flight       30     0.97  0.97     0.97   0.00
697       near_camera  21     0.14  0.14     0.19   0.10
726       flight       29     1.00  1.00     1.00   0.00
842       flight       30     1.00  1.00     1.00   0.00
GATE AC-3.0a (all windows): FAIL — correct 0.908 < 0.92
GATE AC-3.0c (not second_ball): FAIL — correct 0.908 < 0.92
GATE AC-3.0b (all windows): FAIL — correct 0.908 < 0.92
```

```text
pirates-daytona: 300 labelled frames in 11 windows, R = 15 px; stored ball boxes per frame 1.18
  all windows      n 300 | B1 conf>=0.25 0.703, any 0.703, ceiling 0.877 | track correct 0.737  wrong place 0.220  missing 0.043
  not second_ball  n 242 | B1 conf>=0.25 0.731, any 0.731, ceiling 0.909 | track correct 0.913  wrong place 0.033  missing 0.054
  second_ball      n  58 | B1 conf>=0.25 0.586, any 0.586, ceiling 0.741 | track correct 0.000  wrong place 1.000  missing 0.000
  ball rows 36959 (0.662 of the clip); source {'det': 28563, 'interp': 8396}; segments 817
  hazards: rows on a static place 0.001; rows inside {'insert 240.5-245s': 12, 'outro 910-932.1s': 215} (reported); det rows on a box > 130 px: 0
                        n  b1_conf    b1  correct  wrong
window_t0 kind
170       flight       25     0.80  0.80     0.96   0.04
251       second_ball  30     0.43  0.43     0.00   1.00
305       flight       29     0.62  0.62     0.97   0.00
386       second_ball  28     0.75  0.75     0.00   1.00
413       flight       29     0.90  0.90     1.00   0.00
494       flight       27     0.52  0.52     0.85   0.15
521       flight       19     0.84  0.84     0.89   0.00
575       flight       29     0.86  0.86     0.97   0.03
710       flight       29     0.72  0.72     1.00   0.00
764       flight       29     0.45  0.45     0.66   0.00
818       flight       26     0.92  0.92     0.92   0.08
GATE AC-3.0a (all windows): PASS
GATE AC-3.0c (not second_ball): FAIL — correct 0.913 < 0.93
GATE AC-3.0b (all windows): FAIL — correct 0.737 < 0.75; wrong place 0.220 > 0.05
```

## B: the ball near the lens

`max_size_diag` .025 -> .04 admits 55-80 px balls at 1080p while rejecting 240 px graphics. Two-resolution units: 9 PASS; graphic acceptance: 1 PASS / 10 deselected (141.19 s). No new key.

| Clip | Ball seconds | Rows | Rallies | Stored boxes/frame |
|---|---:|---:|---:|---:|
| pirates-orlando-men | 7.519 | 33199 | 45 | 1.1044 |
| pirates-daytona | 10.100 | 36959 | 25 | 1.1844 |
| pirates-women | 2.001 | 11803 | 45 | 0.6197 |

Timings are W measurements under concurrent validation; no runtime gate. Women has no ball GT.

```text
pirates-orlando-men: 347 labelled frames in 13 windows, R = 15 px; stored ball boxes per frame 1.10
  all windows      n 347 | B1 conf>=0.25 0.853, any 0.853, ceiling 0.916 | track correct 0.916  wrong place 0.009  missing 0.075
  not second_ball  n 347 | B1 conf>=0.25 0.853, any 0.853, ceiling 0.916 | track correct 0.916  wrong place 0.009  missing 0.075
  ball rows 33199 (0.569 of the clip); source {'det': 28318, 'interp': 4881}; segments 706
  hazards: rows on a static place 0.000; rows inside {'insert 356.5-361s': 0, 'outro 955-974.1s': 38} (reported); det rows on a box > 130 px: 0
                        n  b1_conf    b1  correct  wrong
window_t0 kind
88        flight       30     0.83  0.83     1.00   0.00
291       flight       30     0.90  0.90     1.00   0.00
320       flight       29     0.97  0.97     0.97   0.00
349       flight       18     0.89  0.89     1.00   0.00
378       flight       29     1.00  1.00     1.00   0.00
494       flight       29     1.00  1.00     1.00   0.00
523       flight       17     0.59  0.59     0.71   0.12
552       flight       30     0.80  0.80     1.00   0.00
639       flight       25     0.68  0.68     0.80   0.00
668       flight       30     0.97  0.97     0.97   0.00
697       near_camera  21     0.14  0.14     0.19   0.05
726       flight       29     1.00  1.00     1.00   0.00
842       flight       30     1.00  1.00     1.00   0.00
GATE AC-3.0a (all windows): FAIL — correct 0.916 < 0.92
GATE AC-3.0c (not second_ball): FAIL — correct 0.916 < 0.92
GATE AC-3.0b (all windows): FAIL — correct 0.916 < 0.92
```

```text
pirates-daytona: 300 labelled frames in 11 windows, R = 15 px; stored ball boxes per frame 1.18
  all windows      n 300 | B1 conf>=0.25 0.703, any 0.703, ceiling 0.877 | track correct 0.737  wrong place 0.220  missing 0.043
  not second_ball  n 242 | B1 conf>=0.25 0.731, any 0.731, ceiling 0.909 | track correct 0.913  wrong place 0.033  missing 0.054
  second_ball      n  58 | B1 conf>=0.25 0.586, any 0.586, ceiling 0.741 | track correct 0.000  wrong place 1.000  missing 0.000
  ball rows 36959 (0.662 of the clip); source {'det': 28563, 'interp': 8396}; segments 817
  hazards: rows on a static place 0.001; rows inside {'insert 240.5-245s': 12, 'outro 910-932.1s': 215} (reported); det rows on a box > 130 px: 0
                        n  b1_conf    b1  correct  wrong
window_t0 kind
170       flight       25     0.80  0.80     0.96   0.04
251       second_ball  30     0.43  0.43     0.00   1.00
305       flight       29     0.62  0.62     0.97   0.00
386       second_ball  28     0.75  0.75     0.00   1.00
413       flight       29     0.90  0.90     1.00   0.00
494       flight       27     0.52  0.52     0.85   0.15
521       flight       19     0.84  0.84     0.89   0.00
575       flight       29     0.86  0.86     0.97   0.03
710       flight       29     0.72  0.72     1.00   0.00
764       flight       29     0.45  0.45     0.66   0.00
818       flight       26     0.92  0.92     0.92   0.08
GATE AC-3.0a (all windows): PASS
GATE AC-3.0c (not second_ball): FAIL — correct 0.913 < 0.93
GATE AC-3.0b (all windows): FAIL — correct 0.737 < 0.75; wrong place 0.220 > 0.05
```
