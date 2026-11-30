# M3 round 4 — builder evidence

Hypothesis: depth distinguishes a contact with our tracked player or the ground from a ball passing behind them.
Flights between contacts are fitted in the calibrated camera with gravity and quadratic aerodynamic drag.
The baseline is `bc93aa8` (QC changes on accepted round 3 `4e4f85c`). No inference, downloads, identity tuning,
rally/score/shot classification or review-tool development is included.

## Implementation

The six initial state components are fitted to observed ball centres with gravity, quadratic drag and physical ground
anchors. First, independently observable fits calibrate the detector's effective box diameter (median and MAD). A second
pass uses the box sizes as noisy depth measurements, including on short flights. Player positions never enter the fit;
they validate the resulting contact only afterwards. This avoids manufacturing depth confidence by pulling a ball toward
a proposed hitter. A well-observed foreign free flight cannot be pulled onto our court by a proposed ground contact.
The fitter uses the camera's actual principal point and lens model. Contacts outside the existing tracking volume are
rejected even when part of their flight crosses its boundary.

The fit reports reprojection residual and state uncertainty. Ground/air decisions use the vertical covariance component;
a proposed hit below the configured contact height is withheld when ground contact remains ambiguous. Observability is checked at each reported position/contact:
a short outgoing arc with uncertain velocity does not invalidate its independently observed ground contact. If an
interval includes an unobserved contact and fails the physical fit, local incoming/outgoing windows are fitted separately.
Flight measurements stop at the detected breaks; missed or false breaks can leave missing or truncated measurements.
Rows belonging to a demonstrably foreign flight are removed; unobservable depth remains null. Interpolated image centres
inside fitted flights follow the projection of the physical arc. Observed detector centres remain unchanged.

Hit coordinates and shot speed, apex, clearance and landing come from the fit. Bounces use their contact pixel on the
ground, z = 0. A shot row exists for every emitted hit; unavailable outgoing measurements remain null. Rally id, index,
shot type and outcome remain M4 placeholders. Confidence is a bounded fit-quality score combining reprojection residual,
position uncertainty and distance to the hitter's reachable volume; it is not a calibrated probability of a paddle contact.

All four new thresholds are physical quantities in `config/default.yaml`. Identity still uses the frozen activity input;
players never read the ball, contacts or 3-D fit. Replays guard both players and detections SHA256 before proceeding.

## Validation

The official baseline command `pytest -q tests/acceptance/test_m3.py -k 'ac_3_2 or ac_3_3'` failed all eight cases
in 596.59 s: no shots and no ball XYZ (`runs/m3r4/before-tests.log`, JUnit `before-tests.xml`).
Final results and real-footage measurements follow below. Windows runtimes are informational under D18.
No ball ground-truth fixture exists for the women's clip: its labelled ball gate is **not verified by builder**;
the label-free contacts probe is run on it. All public imagery remains untracked.

Ten new unit cases cover cropped/centred cameras at 30/60 fps, missing observations, gravity-only reference trajectories,
energy loss under drag, insufficient observations, foreign/ambiguous flights whose depth must not be manufactured by a proposed hitter, and agreement of
metric ball/contact/shot outputs, including a floor bounce incorrectly proposed as a hit. No pre-existing unit test or QC-owned test is changed.

The 15 false hits in QC's published audit were rebuilt from the original videos. Frame sheets are local only:
`runs/m3r4/<video>-audit-<page>.jpg`. The builder inspected the sheets, including all eight foreign-court cases and the
handling/timing cases. Rechecking this published sample is not a fresh precision estimate. QC's held-out audit and
formal AC-3.5 precision/recall are **not verified by builder**.

## Own1 ledger

`python qc/probes/m2/own_decompose.py runs/phase0-own1-before` on the final implementation:
3,759 in-rally frames, zero assignment warnings. This is the interim stream, not at-spec AC-2.4 evidence.

| Level | First half before → after | Second half before → after |
|---|---|---|
| L0 | 1.000 → 1.000 | 1.000 → 1.000 |
| L1 | .682 → .682 | .771 → .771 |
| L2 | .668 → .668 | .768 → .768 |
| L3 | .664 → .664 | .763 → .763 |
| L4 | .638 → .638 | .749 → .749 |
| L5 | .705 → .705 | .812 → .812 |

## Builder's visual review of final replays

The scene strips were read again, then the emitted final contacts were inspected at frame −3 / frame / frame +3 with
scene context. This checks visible examples; it does not establish formal precision or recall. Contact clocks, player ids
and image paths are recorded in `runs/m3r4/*-visual.log`; no imagery is committed.

| Clip / interval | Observation |
|---|---|
| Orlando 71–75.5 s | Far B2 return at 4320 and near A1 groundstroke at 4400 are visible and found; bounces 4304/4384 retained. Near A2 serve around 71.2 s and the later far overhead are missed. No wrong hitter observed among these emitted hits. |
| Orlando 281–286 s | Near-camera A1 serve at 16876, far B1 return at 16943 and A2 return at 17032 are found, with two visible bounces. A1's paddle at 17086 is occluded; that contact's exact type/time is not verified by builder. |
| Orlando 699.7–704 s | Four visible bounces 42003/42134/42166/42190 remain. The visible near-camera A1 serve and subsequent returns are missed. The serve at 41956 was present in round 3; no incoming/outgoing metric flight passes the support conditions. This is a real recall regression, not an accuracy claim. |

The near-700 s example is a remaining recall regression: the round-3 2-D contact is not supported by an observable
metric flight. The builder has not treated the 3-D gate as proof of paddle contact or claimed real-footage recall passes.
Fit uncertainty is conditional on the chosen camera and drag model; it does not include uncertainty in those inputs.

| Clip / interval | Observation |
|---|---|
| Daytona 251–259 s | Event 15054 still shows the ball in A2's hand, before the actual serve: an early/false hit remains. Subsequent returns are missed. The three emitted bounces are visible ground contacts. |
| Daytona 315–321 s | Five bounces are visually consistent with the ground contacts; the additional event at 19210 is not verified by builder. The serve and the returns visible in the scene strip are missed; no hit remains in this interval. |
| Daytona 485.5–497 s | Visible contacts of B2 in grey at 29284/29475, B1 in white at 29620 and A1 in red at 29644 are found. Three wrong hitter ids remain: B1's serve (white shirt) at 29128 is labelled A2, and A1's contacts (red shirt) at 29496/29603 are labelled A2. The sparse identity gate still passes; this interval exposes the already reported post-end-change identity gap. Other returns are missed. The late event at 29738 looks like low paddle handling; its emitted bounce type is not verified by builder. |

The depth check does not establish paddle contact by itself: catching/holding the ball can agree with a player's depth.
That limitation remains visible in the new scene review as well as in the old published audit. These examples must not be
represented as AC-3.5 precision/recall passing. No identity adjustment is made to compensate for the hitter errors.

| Clip / interval | Observation |
|---|---|
| Women 40.2-55.8 s | Only the two visible match-court ground contacts at 1338/1665 remain. The paddle contacts seen in the scene strip are missed. Foreign hits 1404/1469/1500 and foreign bounces 1459/1522 from the earlier development replay are gone. |
| Women 139-152 s | Near A2's groundstroke at 4359 and A1's return at 4425 are visible and found; 4349/4411 are visible bounces. Far contacts are missed. The unsupported extra hits 4430/4434 and foreign bounces 4448/4491/4524 are gone. |
| Women 295-312 s | The low near A1 paddle contact at 8936 and far B1 return at 9086 are found; bounces 8843/9077/9120 agree with the frames. The precise paddle moment at near A2's 9133 return is occluded, not verified by builder. Other contacts in the stretch are missed. Foreign bounces 8864/9163/9175 are gone. |

Full-frame context at women's 8843/9086/9133 was also checked to distinguish the match court from the neighbouring
courts (`runs/m3r4/women-context-<frame>.jpg`). These are local inspection artifacts only. Finding some contacts does not
establish recall; exact serving/contact times not visible in the inspected frames are **not verified by builder**.

## Final measured results

Windows stage times below are observed during concurrent validation; they are informational, not a normalised L benchmark.

Full suite: **541 passed, 151 skipped**, zero failures/errors, in **7938.18 s (2:12:18) on W**.
Command: pytest -q --junitxml=runs/m3r4/full-final.xml; complete output: runs/m3r4/full-final.log.
The existing conditional skips cover later milestones, external footage measurements, automatic-id convention and
the training-script placeholder. No test was weakened or newly skipped.

- AC-3.1: 8 passed, 0 skipped.
- AC-3.2/3.3: 8 passed, 0 skipped.
- Ball AC-3.0: 11 passed, 0 skipped.
- Smoke subset of the same complete run (all 60 collected cases present): 57 passed, 3 skipped.

| Clip | Hits / bounces before -> after | Ball rows / XYZ rows | Removed total / depth | Rally count before -> after |
|---|---|---|---|---|
| pirates-orlando-men | 594/397 -> 186/372 | 35809 / 23518 | 495 / 75 | 41 -> 41 |
| pirates-daytona | 492/348 -> 203/348 | 31080 / 23416 | 13809 / 174 | 52 -> 52 |
| pirates-women | 553/341 -> 56/193 | 11569 / 5617 | 3199 / 1809 | 46 -> 55 |
| own1 | 97/91 -> 41/67 | 3728 / 2309 | 1595 / 14 | 23 -> 23 |

All hits have a tracked player and exactly one shots row; the table reports finite speed only where an outgoing fit exists.

| Clip | Shot/speed share | Residual median / p95 px | Speed median / p95 / max m/s | Speed >30 share | Stage seconds before -> after |
|---|---|---|---|---|---|
| pirates-orlando-men | 1.000/0.710 | 0.659/2.447 | 10.271/17.871/31.987 | 0.0076 | 61.8 -> 1001.4 |
| pirates-daytona | 1.000/0.744 | 0.770/2.518 | 8.711/17.670/25.135 | 0.0000 | 101.6 -> 783.4 |
| pirates-women | 1.000/0.589 | 0.784/2.713 | 7.937/16.676/23.463 | 0.0000 | 43.9 -> 615.5 |
| own1 | 1.000/0.488 | 0.459/1.663 | 9.309/17.423/18.995 | 0.0000 | 7.6 -> 160.6 |

## Published audit: all 15 false hits

| Key | Clip / frame | After | Fit decision and remaining limitation |
|---|---|---|---|
| E2 | pirates-orlando-men / 6961 | gone | no supported metric flight |
| E12 | pirates-orlando-men / 31734 | gone | ambiguous ground contact height |
| E13 | pirates-orlando-men / 33981 | gone | no supported metric flight |
| E33 | pirates-daytona / 8832 | still hit | supported metric contact; still incorrect by the original visual audit: ball bounced on the floor and caught by hand before the serve |
| E34 | pirates-daytona / 11361 | gone | no supported metric flight |
| E37 | pirates-daytona / 18759 | gone | no supported metric flight |
| E38 | pirates-daytona / 22011 | gone | no supported metric flight |
| E46 | pirates-daytona / 40981 | still hit | supported metric contact; still incorrect by the original visual audit: the contact is 8 frames earlier |
| E49 | pirates-daytona / 48188 | gone | no supported metric flight |
| E50 | pirates-daytona / 50918 | gone | flight outside hitter reach |
| E64 | pirates-women / 8191 | gone | no supported metric flight |
| E65 | pirates-women / 10417 | gone | no supported metric flight |
| E66 | pirates-women / 11975 | gone | no supported metric flight |
| E68 | pirates-women / 14701 | gone | no supported metric flight |
| E70 | pirates-women / 19496 | gone | no supported metric flight |

## Immutable inputs and identity

The following complete SHA256 hashes equal the pre-change values. No identity or detector change was used.

- pirates-orlando-men: players `458ae1e7fbf0419f2fc1b4d73e81e25e951c94862d90378c59e7315af875314b`; detections `343fbe9f7c515470325083c738e38e5246c49f59ed656799b74c0a59ddb3f70d`.
- pirates-daytona: players `f764a1ce5f65dda2485f5ea27967e5f7d4f4a05db98287046646a83d043c2a9b`; detections `efee7f7bc9b1a6406e03efff725ccc6e120b1823ef3e3604815b63fd18a8ded4`.
- pirates-women: players `04a318c522b816a3b8d82d9690a051cfb95c01ddb92e6bc3c230a2cca624c12a`; detections `835ea592bf855d1dcb26a9c373951b437f65d621e923325ae96b30c66b4e01b6`.
- own1: players `71b13a7c60294bb330bd7038b3cd6b5b6394668f24bee0178b6010f2a2542f6a`; detections `283ac61d21e20f85e5138e8218ae53d380ca79a5d3a863e3e920cd9fc84319ab`.

G.4 repeats the complete pipeline with the stored camera and identical metadata/corrections.

- pirates-orlando-men: all 14 CSV/Parquet hashes identical.
- pirates-daytona: all 14 CSV/Parquet hashes identical.
- pirates-women: all 14 CSV/Parquet hashes identical.
- own1: all 14 CSV/Parquet hashes identical.

## Events in the nine visually reviewed stretches

Notation: B = bounce (no player); H/player = hit and emitted player id. Image sheets remain local under runs/m3r4/.

| Clip / interval (s) | Emitted frame:type/player |
|---|---|
| pirates-orlando-men / 71-75.5 | 4304:B, 4320:H/B2, 4384:B, 4400:H/A1 |
| pirates-orlando-men / 281-286 | 16876:H/A1, 16924:B, 16943:H/B1, 17011:B, 17032:H/A2, 17086:H/A1 |
| pirates-orlando-men / 699.7-704 | 42003:B, 42134:B, 42166:B, 42190:B |
| pirates-daytona / 251-259 | 15054:H/A2, 15210:B, 15344:B, 15510:B |
| pirates-daytona / 315-321 | 18960:B, 19039:B, 19109:B, 19145:B, 19173:B, 19210:B |
| pirates-daytona / 485.5-497 | 29128:H/A2, 29178:B, 29254:B, 29284:H/B2, 29475:H/B2, 29496:H/A2, 29603:H/A2, 29620:H/B1, 29644:H/A1, 29687:B, 29724:B, 29738:B |
| pirates-women / 40.2-55.8 | 1338:B, 1665:B |
| pirates-women / 139-152 | 4349:B, 4359:H/A2, 4411:B, 4425:H/A1 |
| pirates-women / 295-312 | 8843:B, 8936:H/A1, 9077:B, 9086:H/B1, 9120:B, 9133:H/A2 |

## Complete public probe outputs

### pirates-orlando-men: events

```text
pirates-orlando-men: 186 hits, 372 bounces in 16.2 min (11 hits per minute)
  hits per player {'A1': 66, 'A2': 62, 'B2': 31, 'B1': 27}; without a player id 0
  reach: median 0.50 m, p90 0.85 m, p99 1.02 m; far (> 2 m) 0 = 0.000; no players row 0 = 0.000
  depth: 179 hits with a box; size ratio median 1.54; ball behind the hitter (ratio < 0.5) 0.000
  same player again within 1.0 s: 21 = 0.113 of the hits
  events inside {'insert 356.5-361s': 0, 'outro 955-974.1s': 0}
  anchors (kinks of QC's labelled ball paths): event within 3 frames for 7 of 9
      73 s flight      frame 4384: bounce  (+0)
      73 s flight      frame 4400: hit A1 (+0)
     276 s near_camera frame 16548: no event within 3 frames
     320 s flight      frame 19202: bounce  (+0)
     450 s flight      frame 26993: hit A2 (-1)
     523 s flight      frame 31353: hit A2 (-3)
     552 s flight      frame 33111: bounce  (+0)
     697 s near_camera frame 41783: no event within 3 frames
     842 s flight      frame 50496: bounce  (+0)
GATE AC-3.5a (possible contacts): PASS
```

### pirates-orlando-men: ball

```text
pirates-orlando-men: 477 labelled frames in 18 windows, R = 15 px; stored ball boxes per frame 1.68
  flight         n 441 | B1 conf>=0.25 0.891, any 0.937, ceiling 0.975 | track correct 0.991  wrong place 0.002  missing 0.007
  near_camera    n  36 | B1 conf>=0.25 0.083, any 0.306, ceiling 0.333 | track correct 0.111  wrong place 0.028  missing 0.861
  flight+second  n 441 | B1 conf>=0.25 0.891, any 0.937, ceiling 0.975 | track correct 0.991  wrong place 0.002  missing 0.007
  all windows    n 477 | B1 conf>=0.25 0.830, any 0.889, ceiling 0.927 | track correct 0.925  wrong place 0.004  missing 0.071
  ball rows 35809 (0.613 of the clip); source {'det': 29766, 'interp': 6043}; segments 672
  hazards: rows on a static place 0.000; rows inside {'insert 356.5-361s': 1, 'outro 955-974.1s': 58} (reported); det rows on a box > 130 px: 0
                        n  b1_conf    b1  correct  wrong
window_t0 kind
73        flight       29     0.93  0.93     0.97   0.00
88        flight       30     0.83  1.00     1.00   0.00
276       near_camera  15     0.00  0.27     0.00   0.00
291       flight       30     0.90  0.93     1.00   0.00
320       flight       29     0.97  0.97     0.97   0.00
349       flight       18     0.89  0.94     1.00   0.00
363       flight       29     1.00  1.00     1.00   0.00
378       flight       29     1.00  1.00     1.00   0.00
450       flight       28     0.89  0.96     1.00   0.00
494       flight       29     1.00  1.00     1.00   0.00
523       flight       17     0.59  0.76     0.94   0.06
537       flight       29     0.66  0.72     1.00   0.00
552       flight       30     0.80  0.80     1.00   0.00
639       flight       25     0.68  0.88     0.96   0.00
668       flight       30     0.97  1.00     1.00   0.00
697       near_camera  21     0.14  0.33     0.19   0.05
726       flight       29     1.00  1.00     1.00   0.00
842       flight       30     1.00  1.00     1.00   0.00
GATE AC-3.0c (flight): PASS
GATE AC-3.0b (flight+second): PASS
```

### pirates-orlando-men: identity

```text
pirates-orlando-men: 130 labels in 39 frames -> correct 129, wrong id 1, no row 0; identity correctness 0.992
   frame 6084 (t=101.5 s): A1 expected, ['B2'] found
```

### pirates-orlando-men: coverage

```text
pirates-orlando-men: 9496 sampled frames outside insert/outro; detector offers >= 4 people in the tracking area in 6559 (0.691); of those: all four ids 0.852, >= 3 ids 0.988
```

### pirates-orlando-men: qc

```text
[PASS] table_schemas: all 7 tables present with SPEC columns
[PASS] metrics_schema: valid against metrics.schema.json
[PASS] detections_present: 58390 frames; 222876 person boxes in 99.9% of frames; 64486 ball boxes in 80.5% of frames
[PASS] players_present: 205837 player rows (min 1)
[PASS] player_speed: max player speed 6.539345346160946 m/s (limit 8.0)
[PASS] ball_speed: max ball speed 31.987329238254066 m/s (limit 35.0)
[PASS] players_per_side: max 2 players on one side in a frame, max 2 ids per team in a frame (limit 2)
[PASS] calibration: calibration status: manual; failed requires manual points
{"passed": true, "qc_json": "C:\\Users\\MSI\\Documents\\Pickleball\\own\\pub\\pirates-orlando-men\\run\\qc.json"}
```

### pirates-daytona: events

```text
pirates-daytona: 203 hits, 348 bounces in 15.5 min (13 hits per minute)
  hits per player {'A2': 57, 'B1': 52, 'B2': 52, 'A1': 42}; without a player id 0
  reach: median 0.50 m, p90 0.80 m, p99 0.89 m; far (> 2 m) 0 = 0.000; no players row 0 = 0.000
  depth: 187 hits with a box; size ratio median 1.38; ball behind the hitter (ratio < 0.5) 0.000
  same player again within 1.0 s: 33 = 0.163 of the hits
  events inside {'insert 240.5-245s': 0, 'outro 910-932.1s': 1}
  anchors (kinks of QC's labelled ball paths): event within 3 frames for 3 of 7
     251 s second_ball frame 15060: no event within 3 frames
     305 s flight      frame 18289: no event within 3 frames
     494 s flight      frame 29619: hit B1 (+1)
     588 s flight      frame 35252: bounce  (-1)
     723 s flight      frame 43354: no event within 3 frames
     764 s flight      frame 45802: hit B1 (+1)
     818 s flight      frame 49042: no event within 3 frames
GATE AC-3.5a (possible contacts): PASS
```

### pirates-daytona: ball

```text
pirates-daytona: 519 labelled frames in 20 windows, R = 15 px; stored ball boxes per frame 2.22
  flight         n 461 | B1 conf>=0.25 0.744, any 0.863, ceiling 0.959 | track correct 0.978  wrong place 0.009  missing 0.013
  second_ball    n  58 | B1 conf>=0.25 0.586, any 0.724, ceiling 0.845 | track correct 0.845  wrong place 0.000  missing 0.155
  flight+second  n 519 | B1 conf>=0.25 0.726, any 0.848, ceiling 0.946 | track correct 0.963  wrong place 0.008  missing 0.029
  all windows    n 519 | B1 conf>=0.25 0.726, any 0.848, ceiling 0.946 | track correct 0.963  wrong place 0.008  missing 0.029
  ball rows 31080 (0.556 of the clip); source {'det': 25106, 'interp': 5974}; segments 515
  hazards: rows on a static place 0.000; rows inside {'insert 240.5-245s': 12, 'outro 910-932.1s': 159} (reported); det rows on a box > 130 px: 0
                        n  b1_conf    b1  correct  wrong
window_t0 kind
102       flight       30     0.60  0.77     1.00   0.00
129       flight       29     0.66  0.83     1.00   0.00
170       flight       25     0.80  0.88     0.92   0.04
210       flight       25     0.60  0.72     1.00   0.00
251       second_ball  30     0.43  0.57     0.70   0.00
305       flight       29     0.62  0.79     0.97   0.00
318       flight       17     0.76  0.82     0.82   0.12
386       second_ball  28     0.75  0.89     1.00   0.00
413       flight       29     0.90  1.00     1.00   0.00
453       flight       28     0.75  0.93     1.00   0.00
494       flight       27     0.52  0.63     1.00   0.00
521       flight       19     0.84  0.95     0.95   0.00
561       flight       23     0.96  1.00     1.00   0.00
575       flight       29     0.86  0.86     0.93   0.00
588       flight       19     1.00  1.00     1.00   0.00
710       flight       29     0.72  0.90     1.00   0.00
723       flight       21     0.76  0.86     0.95   0.05
750       flight       27     0.85  0.96     1.00   0.00
764       flight       29     0.45  0.72     1.00   0.00
818       flight       26     0.92  1.00     1.00   0.00
GATE AC-3.0c (flight): PASS
GATE AC-3.0b (flight+second): PASS
```

### pirates-daytona: identity

```text
pirates-daytona: 55 labels in 18 frames -> correct 55, wrong id 0, no row 0; identity correctness 1.000
```

### pirates-daytona: coverage

```text
pirates-daytona: 9046 sampled frames outside insert/outro; detector offers >= 4 people in the tracking area in 6140 (0.679); of those: all four ids 0.904, >= 3 ids 0.995
```

### pirates-daytona: qc

```text
[PASS] table_schemas: all 7 tables present with SPEC columns
[PASS] metrics_schema: valid against metrics.schema.json
[PASS] detections_present: 55869 frames; 764531 person boxes in 100.0% of frames; 66173 ball boxes in 72.9% of frames
[PASS] players_present: 196666 player rows (min 1)
[PASS] player_speed: max player speed 7.549955516089795 m/s (limit 8.0)
[PASS] ball_speed: max ball speed 25.13466898915437 m/s (limit 35.0)
[PASS] players_per_side: max 2 players on one side in a frame, max 2 ids per team in a frame (limit 2)
[PASS] calibration: calibration status: manual; failed requires manual points
{"passed": true, "qc_json": "C:\\Users\\MSI\\Documents\\Pickleball\\own\\pub\\pirates-daytona\\run\\qc.json"}
```

### pirates-women: events

```text
pirates-women: 56 hits, 193 bounces in 15.0 min (4 hits per minute)
  hits per player {'A2': 24, 'A1': 19, 'B1': 10, 'B2': 3}; without a player id 0
  reach: median 0.49 m, p90 0.83 m, p99 0.97 m; far (> 2 m) 0 = 0.000; no players row 0 = 0.000
  depth: 55 hits with a box; size ratio median 1.44; ball behind the hitter (ratio < 0.5) 0.000
  same player again within 1.0 s: 2 = 0.036 of the hits
  events inside {'insert 220.5-224.5s': 0, 'outro 886-907.9s': 0}
GATE AC-3.5a (possible contacts): PASS
```

### pirates-women: qc

```text
[PASS] table_schemas: all 7 tables present with SPEC columns
[PASS] metrics_schema: valid against metrics.schema.json
[PASS] detections_present: 27211 frames; 338914 person boxes in 100.0% of frames; 16862 ball boxes in 49.1% of frames
[PASS] players_present: 92233 player rows (min 1)
[PASS] player_speed: max player speed 6.692205445173494 m/s (limit 8.0)
[PASS] ball_speed: max ball speed 23.46324154180707 m/s (limit 35.0)
[PASS] players_per_side: max 2 players on one side in a frame, max 2 ids per team in a frame (limit 2)
[PASS] calibration: calibration status: manual; failed requires manual points
{"passed": true, "qc_json": "C:\\Users\\MSI\\Documents\\Pickleball\\own\\pub\\pirates-women\\run\\qc.json"}
```
