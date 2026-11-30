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

## C: faint observations support a flight

Storage uses `objects.ball_store_conf: .03`; `ball.conf: .25` still defines confident activity and QC detection presence. Confidence is stored without rounding so .249999 cannot become a confident box. Motion linking uses all stored candidates, but each emitted stretch needs confident observations spanning `min_track_s` (.15 s). Paths compete first by confident observed time, then by their full duration: adding faint extensions cannot displace a better-supported flight. No extra ball key or identity change.

The initial duration-first C selector passed all 10 sim checks, but partial public replay exposed a longer weak path displacing a shorter flight (15 confident observations versus 27). Those results and the stopped full-suite log are marked `superseded`; final validation below uses confident support. Two regression units cover this competition at 30/60 fps. Focused units: 20 PASS. Direct faint-stream recall .58435 -> .96168, wrong .01543 -> .02555, stray .00530 -> .00428; 2,266 -> 3,735 rows.

`python scripts/refresh_ball.py RUN --device cuda:0` runs only the existing safety-checked object model with the saved source frames, batch and image size. It splices only the JSON `balls` value, hashes the exact remaining bytes and canonical records with `balls` removed, and replaces the gzip file atomically after every frame matches. Missing/extra frames or failed inference leave the original untouched. `ball_refresh.json` records precision, model hash, counts, coordinate agreement and seconds. Original streams are backed up under `runs/m3r2/before/`.



### Complete saved-stream results

C uses the three refreshed streams in `../own/pub/<id>/run`. Each was re-analysed twice through the CLI (points and roster for the men; points for the women). The 14 CSV/Parquet files are byte-identical between replays on all three clips and own1; all four `pba qc` checks pass.

| Clip | Stored boxes/frame before -> C | Ball rows before / A / B / C | Rallies before / A / B / C | Ball-only GPU seconds |
|---|---|---|---|---|
| pirates-orlando-men | 1.104 -> 1.677 | 32678 / 32678 / 33199 / 36267 | 44 / 44 / 45 / 39 | 5479.1 |
| pirates-daytona | 1.184 -> 2.223 | 36959 / 36959 / 36959 / 40285 | 25 / 25 / 25 / 20 | 5134.2 |
| pirates-women | 0.620 -> 1.223 | 11769 / 11769 / 11803 / 14366 | 45 / 45 / 45 / 41 | 2138.7 |

Refresh: GTX 1650 Max-Q, FP32 (the configured FP16 blocklist), imgsz 1280, batch 8; existing checkpoint SHA256 `05e01ebe77f3256426d0e54ffad83abf3da2d1fcadc2bcf10dbd5714fdded459`. Refresh times include stream verification/compression and concurrent jobs. Only the existing object model ran; only its ball values were merged. All other detection fields were retained verbatim. The original detection streams remain in `runs/m3r2/before/`. No media is committed.

Ball-stage times during concurrent validation were 10.961 / 13.471 / 4.156 s (Orlando / Daytona / women). Paired timings for every part, after all other validation jobs finished, are below.

Full C probe output (the same tables were produced by direct tracking and by the CLI):

```text
pirates-orlando-men: 347 labelled frames in 13 windows, R = 15 px; stored ball boxes per frame 1.68
  all windows      n 347 | B1 conf>=0.25 0.853, any 0.911, ceiling 0.954 | track correct 0.942  wrong place 0.006  missing 0.052
  not second_ball  n 347 | B1 conf>=0.25 0.853, any 0.911, ceiling 0.954 | track correct 0.942  wrong place 0.006  missing 0.052
  ball rows 36267 (0.621 of the clip); source {'det': 30150, 'interp': 6117}; segments 683
  hazards: rows on a static place 0.000; rows inside {'insert 356.5-361s': 1, 'outro 955-974.1s': 84} (reported); det rows on a box > 130 px: 0
                        n  b1_conf    b1  correct  wrong
window_t0 kind
88        flight       30     0.83  1.00     1.00   0.00
291       flight       30     0.90  0.93     1.00   0.00
320       flight       29     0.97  0.97     0.97   0.00
349       flight       18     0.89  0.94     1.00   0.00
378       flight       29     1.00  1.00     1.00   0.00
494       flight       29     1.00  1.00     1.00   0.00
523       flight       17     0.59  0.76     0.94   0.06
552       flight       30     0.80  0.80     1.00   0.00
639       flight       25     0.68  0.88     0.96   0.00
668       flight       30     0.97  1.00     1.00   0.00
697       near_camera  21     0.14  0.33     0.19   0.05
726       flight       29     1.00  1.00     1.00   0.00
842       flight       30     1.00  1.00     1.00   0.00
GATE AC-3.0a (all windows): PASS
GATE AC-3.0c (not second_ball): PASS
GATE AC-3.0b (all windows): PASS
```

```text
pirates-daytona: 300 labelled frames in 11 windows, R = 15 px; stored ball boxes per frame 2.22
  all windows      n 300 | B1 conf>=0.25 0.703, any 0.830, ceiling 0.947 | track correct 0.773  wrong place 0.200  missing 0.027
  not second_ball  n 242 | B1 conf>=0.25 0.731, any 0.855, ceiling 0.971 | track correct 0.959  wrong place 0.021  missing 0.021
  second_ball      n  58 | B1 conf>=0.25 0.586, any 0.724, ceiling 0.845 | track correct 0.000  wrong place 0.948  missing 0.052
  ball rows 40285 (0.721 of the clip); source {'det': 32078, 'interp': 8207}; segments 710
  hazards: rows on a static place 0.001; rows inside {'insert 240.5-245s': 14, 'outro 910-932.1s': 236} (reported); det rows on a box > 130 px: 0
                        n  b1_conf    b1  correct  wrong
window_t0 kind
170       flight       25     0.80  0.88     0.92   0.04
251       second_ball  30     0.43  0.57     0.00   0.90
305       flight       29     0.62  0.79     0.97   0.00
386       second_ball  28     0.75  0.89     0.00   1.00
413       flight       29     0.90  1.00     1.00   0.00
494       flight       27     0.52  0.63     0.85   0.15
521       flight       19     0.84  0.95     0.95   0.00
575       flight       29     0.86  0.86     0.93   0.00
710       flight       29     0.72  0.90     1.00   0.00
764       flight       29     0.45  0.72     1.00   0.00
818       flight       26     0.92  1.00     1.00   0.00
GATE AC-3.0a (all windows): PASS
GATE AC-3.0c (not second_ball): PASS
GATE AC-3.0b (all windows): FAIL — wrong place 0.200 > 0.05
```

### Preservation and determinism

All 147,521 confident boxes are matched one-to-one: Orlando 64,486 -> 64,486; Daytona 66,173 -> 66,173; women 16,862 -> 16,862. Largest centre shift and largest box-edge change are **0 px** in every stream. Stored confidence differences are below 0.00005 and disappear when rounded to the old four-decimal precision. The detailed audit is `runs/m3r2/C-<id>-strong.json`.

Both exact non-ball JSON bytes (only the balls value omitted) and canonical records with the `balls` field removed have equal before/after SHA256:

`pirates-orlando-men`:
```text
raw before = after:       d921f49dcb25c0a127c2f4a2d849d512033f339798c23356c5eaf8279640ed53
canonical before = after: 9541ff20948c9246236f71b1cf3af9282257b0521241fdc4fad1a57fd59aeda7
```

`pirates-daytona`:
```text
raw before = after:       110d003d841d537c6ec3b66467b19740c79e6e80779e790103beebc2705546d6
canonical before = after: 4010f031bf77a4055d4dcbe431a3afd75d5d9d907f2eee70aca8cc4fdc960cf6
```

`pirates-women`:
```text
raw before = after:       00ad48e1ec15e25bcf7251413e66024f2f03ffa171312f2466cab828cb6e7a34
canonical before = after: 31c18f7f14d06c4bdafc8fefb9e21fbf6f0066aaab9a822214233c51e6c592e4
```

The confident-only frozen identity activity remains untouched. Player-table SHA256 before = after:

| Run | players.parquet SHA256 |
|---|---|
| own1 | `71b13a7c60294bb330bd7038b3cd6b5b6394668f24bee0178b6010f2a2542f6a` |
| pirates-orlando-men | `458ae1e7fbf0419f2fc1b4d73e81e25e951c94862d90378c59e7315af875314b` |
| pirates-daytona | `f764a1ce5f65dda2485f5ea27967e5f7d4f4a05db98287046646a83d043c2a9b` |
| pirates-women | `04a318c522b816a3b8d82d9690a051cfb95c01ddb92e6bc3c230a2cca624c12a` |

Own1 detections were not regenerated: SHA256 `283ac61d21e20f85e5138e8218ae53d380ca79a5d3a863e3e920cd9fc84319ab`. The final-code ledger is:

```text
in-rally frames: 3759; roster: C:\Users\MSI\Documents\Pickleball\pickleball-analysis\qc\fixtures\own\own1_roster.json; warnings: 0
level           <6000     >=6000   (share of in-rally frames with >= 4)
L0              1.000      1.000
L1              0.682      0.771
L2              0.668      0.768
L3              0.664      0.763
L4              0.638      0.749
L5              0.705      0.812
worst in-rally seconds (L1>=4 but L5<4): 32s:30, 33s:26, 5s:16, 7s:16, 207s:12, 6s:11, 31s:6, 71s:5, 325s:5, 151s:2
assignment warnings: {}
```

Identity/coverage before -> after: Orlando 129/130 -> 129/130, all four .852 -> .852, at least three .988 -> .988; Daytona 55/55 -> 55/55, all four .904 -> .904, at least three .995 -> .995. Orlando retains the same one identity error at frame 6084; identity was not tuned.

Final dedicated M3 acceptance: **10 passed, 1 expected xfail in 2023.44 s** (all eight AC-3.0a checks and both new AC-3.0c checks). Before this round the two new AC-3.0c tests failed. The final-code nine-game range remains .972-.987, maximum wrong .00710, maximum stray .00030; faint recall/wrong/stray are .96168/.02555/.00428. Full-suite counts and isolated W timings follow below. Fresh unpublished QC windows and the women’s ball accuracy are **not verified by builder** (no supplied women’s ball GT). Daytona AC-3.0b remains the expected round-3 failure; insert/outro rows are reported, not tuned.

### Final W timing and validation

One timing pass per version/clip, after inference, CLI replay and pytest jobs had exited. Input preparation is excluded. Before/A/B use the original confident box set at its old stored precision; the detailed audit proves that set is unchanged. C uses all stored candidates. Every timed output is DataFrame-identical to its saved per-part table. No timing is an L claim.

| Clip | Before s | A s | B s | C s |
|---|---|---|---|---|
| pirates-orlando-men | 2.186 | 2.254 | 2.332 | 2.958 |
| pirates-daytona | 3.393 | 3.335 | 3.295 | 4.405 |
| pirates-women | 1.045 | 1.049 | 1.025 | 1.693 |

- Accepted round-1 full suite: 491 passed / 167 skipped / 1 xfailed. The two new round-2 gates were reproduced failing before edits. Final full suite: **507 passed / 167 skipped / 1 expected xfailed, 3767.99 s**; no failure.
- The 60 collected smoke node IDs were matched against the full-suite JUnit: **57 passed / 3 existing skips**. R15 and R15b both passed. Dedicated M3: **10 passed / 1 expected xfailed, 2023.44 s**; all eight AC-3.0a and both AC-3.0c gates passed.
- `ruff check .` and `ruff format --check .`: PASS (165 files formatted). M3 budget: **14 ball keys, 148 tracker lines**. M2: **25 keys, 1,023 identity lines**. No existing test was weakened and no QC-owned file was edited by the builder.
- Upstream QC commit `21c1c06` records owner sign-off of the D-PUB identity labels. It changes only ACCEPTANCE text and the two identity fixtures’ note fields; numeric labels, code and tests are unchanged.
- New-video storage is covered by the shared object detector, live runner and serialization unit checks. A new full multi-model `pba analyze` video run is **not verified by builder** this round; the three approved ball-only passes exercised the real detector. Fresh unpublished QC windows and women’s ball accuracy remain **not verified by builder**. Round 3 is not started.

Logs/data: `runs/m3r2-C-full-final.log`, `runs/m3r2/full-junit.xml`, `runs/m3r2/C-tests.json`, `runs/m3r2-C-ball-gates-final.log`, `runs/m3r2-timing-final.log`, `runs/m3r2/isolated-timing.json`, `runs/m3r2/C-<id>-G4.json`, and each public run’s `ball_refresh.json`. All run outputs and media remain untracked.
