# M3 round 3 — builder evidence

Hypothesis: a change between two observed flight paths is a contact with a tracked player or the ground;
player-connected paths identify the match ball. No detector pass, download, 3-D fit or identity change is included.

The builder uses the saved public streams and own1. Measurements below are on Windows; runtime is informational (D18).
Images and generated tables stay in ignored `runs/m3r3/` or the existing `own/pub/` run folders.

## Implementation

Contacts use image trajectories, calibrated player reach and existing paddle detections. A continuous piecewise fit
estimates the contact clock, including missing observations. A smooth-curve comparison rejects ordinary curved flight;
quadratic fits require observations on both sides. Longer gaps use the separately observed incoming and outgoing curves.
Interpolation at an accepted contact follows the two fitted sides. Hits retain the tracked id and have unknown x/y/z;
bounces project only their contact pixel to the ground, including out-of-bounds landings. Unexplained breaks emit no event.
Observed body-box outlines disambiguate overlapping same-side teammates; close paddle evidence has priority.

The frozen identity activity and corrections run before ball/contact analysis. Contact output cannot feed identity.
The M0 rally placeholder still reads the resulting ball table and is not tuned.

## Baseline and validation

Baseline is `aba5890` (QC changes on accepted `1c347c5`). `runs/m3r3/before-tests.log` records 9 failures and 10 skips:
the eight AC-3.1 event tests and the second-ball test fail. No hit/bounce rows existed. Full baseline public probe output is
in `runs/m3r3/before-pirates-orlando-men-ball.log` and `before-pirates-daytona-ball.log`.

Work resumed at the owner's request on 2026-11-13. This is round-3 evidence, not a claim that M3 or AC-3.5 is accepted.
Individual evidence logs are under `runs/m3r3/`; interrupted tests/replays are not final validation results.

Final measurements are in the appendix and CURRENT's Builder log. The earlier targeted acceptance run (`gates-final2.log`)
had 18 passes / 10 skips / 1 deselection; it preceded the final actor-only fallback and is not the full-suite result.
The final actor step changes neither ball rows nor contact clocks. Four public/own1 event tables were compared exactly
excluding only player_id to verify that separation.

Final full suite: **522 passed / 159 skipped / 1 failed in 2,580.09 s (43:00)**, no errors and no xfails
(`runs/m3r3/full-resume.log`, JUnit `full-resume.xml`, 682 tests). All eight AC-3.1 cases pass in both auto and roster modes;
the ball suite has ten passes, including `second_ball`, and the one long-session failure explained below. The inherited
skips cover later milestones/round 4, auto-mode literal-roster checks and missing at-spec OWN labels; none was introduced
by the builder. The accepted round-2 suite was 507 passed / 167 skipped / 1 xfail; this round adds seven contact unit cases,
activates eight event gates and the second-ball gate, and exposes the ownership/long-session fixture conflict.

Ruff and formatting pass (167 files). Nine focused unit checks pass. Seven new contact cases cover 30/60 fps clocks,
missing samples, literal hitter ids, landing coordinates, unknown airborne xyz, candidate-order determinism, foreign-ball
rejection, empty ownership and overlapping teammates. Budgets: ball/hits/bounces **12/10/2 = 24 keys**, tracker **148** lines,
combined ball/event code **688** lines; identity stays **25 keys / 1,023 lines**.

Final smoke: **57 passed / 3 skipped in 1,258.17 s** (`smoke-resume.log`, JUnit `smoke-resume.xml`), including R15/R15b
and all regression families. The three skips are the two auto-mode literal-roster checks and the manual OWN review test.
Own1 ledger (`own-ledger-resume.log`, 3,759 in-rally frames, zero assignment warnings) is unchanged:

| Level | Frames <6000 | Frames >=6000 |
|---|---|---|
| L0 | 1.000 | 1.000 |
| L1 | .682 | .771 |
| L2 | .668 | .768 |
| L3 | .664 | .763 |
| L4 | .638 | .749 |
| L5 | .705 | .812 |

### QC fixture conflict

`tests/acceptance/test_m3_ball.py::_long_session` deletes all person detections. Under the round-3 ownership contract this
leaves no tracked player to connect a path to. A 900-frame reproduction (`runs/m3r3/empty-people.log`) has locked calibration,
0 player rows, 470 standalone 2-D ball rows, and 0 owned ball rows. The builder has not changed this QC-owned test or added a
fallback that bypasses ownership. CURRENT › Questions records the two possible QC fixture resolutions.

Exact gate reproduction on final code: **1 failed in 345.93 s**, nine games each with recall 0, wrong 0, stray 0 and
0 rows (`runs/m3r3/long-session-resume.log`, JUnit `long-session-resume.xml`). This is an open acceptance failure;
it is not counted as a pass or a skip. `track/ball.py` has no diff from the accepted round-2 implementation.

## Visual review

Frame strips and contact crops are builder inspection evidence, not a replacement for QC's held-out AC-3.5 labels.
`*-strip.jpg` samples the surrounding play; `*-contacts-*.jpg` shows each emitted event at frame −3, frame, frame +3 and
scene context. Exact precision/recall against independently labelled rallies is **not verified by builder**.

Inspected Orlando sequences: approximately 71–75.5, 281–286 and 699.7–704 seconds. Near-camera A1 service contacts around
281.55 and 699.97 seconds are visible and found. The earlier near-camera A2 serve and a later overhead in the first rally
are missed. The third rally contains a 0.434-second observation gap spanning the near-side bounce/return; its return is
missed. An incoming-flight sample before A1's actual volley is still an extra hit in the second rally. A late ground bounce
is misclassified as a hit in the third. These are observed limitations, not claims that AC-3.5 passes.

## Completed visual checks (2026-11-13)

The lists in the measured appendix are **emitted events**, not human ground truth. Contact sheets show frame -3 / frame /
frame +3 and scene context. Images stay in ignored `runs/m3r3/`; none is committed. These checks do not replace QC's labels.

| Clip / inspected interval | What the frames show |
|---|---|
| Orlando 71–75.5 s | Far B2 return, near bounce and A1 groundstroke are found. Near-camera A2 serve around 71.2 s and the later far overhead are missed. Exact far-return contact is partly occluded. |
| Orlando 281–286 s | Near-camera A1 serve at 16876 is found, as are the return and later exchanges. Frame 17074 is an extra incoming-flight hit before the actual A1 volley at 17086. |
| Orlando 699.7–704 s | Near-camera A1 serve at 41956 and far B2 return at 42024 are found. Near A2 return around 702.2 s is missed; a 0.434 s detection gap spans the bounce/return. Frame 42166 appears to be a floor bounce misclassified as hit. |
| Daytona 251–259 s | Near-camera A2 serve at 15079 is found. Frame 15054 is preparation/release, not paddle contact; 15125 is a bounce labelled hit. Gray B2 return at 15143 is assigned B1. Frame 15344 is ambiguous ground/shoe contact. |
| Daytona 315–321 s | Near groundstroke at 19061 is found and assigned A1. Ground contacts are visible at 18960/19039 and after the exchange. Serve is partly outside the left edge and no serve/return hit is emitted; exact serve contact is not verified by builder. |
| Daytona 485.5–497 s | Near-camera white-shirt serve at 29128 is found, but assigned A2 rather than B1. Black-shirt return at 29201 and red-shirt volley at 29348 also have wrong hitters. Gray B2 contacts at 29284/29390/29475 and red A1 at 29447/29644 are visible. Frame 29544 is near a bounce/shortly-before-hit sequence; precise clock not verified. Red contact 29603 is assigned A2. Frame 29687 is a bounce labelled hit; 29738 is a post-point paddle pickup/tap. |
| Women 40.2–55.8 s | Initial serve near the right image edge is not verified. Actual exchanges found include 1347 B2, 1439 A1 and 1566 A2. Frame 1387 is a floor bounce labelled hit. Other-court rows survive: e.g. 1404/1469/1474, 1522/1533, 1559/1561 and 1608/1615. Frame 1447 is the far black-shirt contact assigned A2. |
| Women 139–152 s | Visible near-camera A2 serve around 139.5 s has no hit row; no events occur from 139–143 s. Near bounce at 4349, A2 return at 4359 and A1 contact at 4425 are found. Frame 4411 is a bounce labelled hit. Later events follow another court's ball (4430, 4448, 4491, 4502, 4524). |
| Women 295–312 s | Far-side serve is missed. Near A1 return at 8936 and A2 contact at 9133 are found; far B1 return at 9086 is visible. Frame 9208 is far black-shirt contact assigned A2. Background-ball rows occur at 8864, 9100/9113, 9138/9145, 9163/9175, 9244/9292/9305; some replace the main ball. |

Women's adjacent-court contamination is a **known defect**, not merely an unverified statistic. Both gated clips also have
missed or mistyped contacts. A populated events table and 100% non-null hitter ids do not establish event accuracy.
The event `conf` field is currently a constant 1.0, not an independently calibrated probability of a correct event/hitter.

### Attribution limits traced to existing player rows

`runs/m3r3/actor-diagnostic-resume.log` preserves the table/box check. At Daytona 29128 the white-shirt server's B1 row is
absent and an A2 row lies near that foreground position. At 29201 the actual far black-shirt A2 player has no row. At 15143
the returning B2 player's detection is occluded; its assigned box is 4.56 m from his tracked ground position and is rejected.
These rows/hashes were retained exactly as required. Other cases (e.g. red contact 29603 behind a teammate) remain an
event-attribution ambiguity even with both ids present. No identity tuning was introduced to hide either kind of error.

### Visual evidence paths

All are local, ignored files under `runs/m3r3/`: `pirates-orlando-men-{71,281,699.7}-contacts-*.jpg`,
`pirates-daytona-{251,315,485.5}-contacts-*.jpg`, `pirates-women-{40.2,142,295}-contacts-*.jpg`.
The source strips are `<video>-<start>-strip.jpg`; the additional women's strip at 136 s shows the missed near-camera serve.

<!-- MEASURED_APPENDIX -->

## Measured appendix — final code, Windows

| Simulation (roster seam) | Hit F1 / hitter correctness | Bounce F1 / median landing error | Ball recall / wrong / stray |
|---|---|---|---|
| end_change_match | .923 / .982 | .906 / .033 m | .978 / .004 / .000 |
| high_fps | .955 / 1.000 | .959 / .030 m | .956 / .002 / .003 |
| second_ball | .955 / 1.000 | .959 / .030 m | .956 / .002 / .003 (before .52 / .47 / .20) |

These numerical scores use cached fixed detections/players; the independent acceptance runs test both auto and roster modes.
Raw counts are in `runs/m3r3/sim-final-resume.log`. No event existed at baseline.

| D-PUB metric | Before | After |
|---|---|---|
| Orlando flight correct / wrong | .991 / .002 | .991 / .002 |
| Daytona flight correct / wrong | .970 / .020 | .974 / .013 |
| Daytona flight + second correct / wrong | .861 / .123 | .960 / .012 |
| Daytona second-ball correct / wrong | .000 / .948 | .845 / .000 |
| Orlando identity / all-four coverage / at least three | 129/130 / .852 / .988 | unchanged |
| Daytona identity / all-four coverage / at least three | 55/55 / .904 / .995 | unchanged |

Both final public probes print **AC-3.0c PASS and AC-3.0b PASS**. `pba qc` passes on all four runs.
Those sanity checks do not measure real event accuracy. Women has no published ball-centre gate.

| Clip | Ball rows before → after | Rallies before → after | Hits / bounces | Hits A1/A2/B1/B2 | With hitter | Rows removed/replaced as not ours | Ball + event seconds | Analysis seconds |
|---|---|---|---|---|---|---|---|---|
| pirates-orlando-men | 36267 → 35884 | 39 → 41 | 594 / 397 | 188/164/108/134 | 100% | 420 | 61.75 | 118.93 |
| pirates-daytona | 40285 → 31254 | 20 → 52 | 492 / 348 | 115/128/118/131 | 100% | 13635 | 101.60 | 157.39 |
| pirates-women | 14366 → 13378 | 41 → 46 | 553 / 341 | 156/298/44/55 | 100% | 1390 | 43.90 | 68.93 |
| own1 | 5145 → 3742 | 14 → 23 | 97 / 91 | 45/38/5/9 | 100% | 1581 | 7.61 | 18.59 |

The removal counter compares baseline (frame,u,v) rows with owned-path selection before contact interpolation;
a row replaced by the match-ball candidate is counted, so this is not simply the net row-count difference.
Rally counts are the unchanged M0 placeholder. Analysis seconds exclude writing the review page.
CLI wall times: Orlando 138.18 s, Daytona 182.83 s, women 97.25 s, own1 23.96 s. Timings are informational (D18),
and were collected with other checks running. No GPU inference was performed.

### Immutable inputs and identity

Before = after SHA256, checked against the pre-edit snapshots (including own1’s original fixed detection file):

| Run | players.parquet SHA256 | detections.jsonl.gz SHA256 |
|---|---|---|
| pirates-orlando-men | `458ae1e7fbf0419f2fc1b4d73e81e25e951c94862d90378c59e7315af875314b` | `343fbe9f7c515470325083c738e38e5246c49f59ed656799b74c0a59ddb3f70d` |
| pirates-daytona | `f764a1ce5f65dda2485f5ea27967e5f7d4f4a05db98287046646a83d043c2a9b` | `efee7f7bc9b1a6406e03efff725ccc6e120b1823ef3e3604815b63fd18a8ded4` |
| pirates-women | `04a318c522b816a3b8d82d9690a051cfb95c01ddb92e6bc3c230a2cca624c12a` | `835ea592bf855d1dcb26a9c373951b437f65d621e923325ae96b30c66b4e01b6` |
| own1 | `71b13a7c60294bb330bd7038b3cd6b5b6394668f24bee0178b6010f2a2542f6a` | `283ac61d21e20f85e5138e8218ae53d380ca79a5d3a863e3e920cd9fc84319ab` |

### Full public ball probes

G.4: a second analysis from the same saved stream, camera, metadata and corrections wrote all seven tables as both Parquet
and CSV. **14/14 hashes match per run, 56/56 overall** (`runs/m3r3/g4-resume.log` and
`runs/m3r3/determinism/<id>/hashes.json`). Repeated analysis seconds: Orlando 151.51, Daytona 156.00, women 70.22, own1 19.39.

Contact interpolation check (`runs/m3r3/interpolation-resume.log`): at Daytona frames 29618/29619/29621/29622, error against
the published centres changed **28.92/40.35/25.71/21.14 px → 16.16/18.38/5.91/3.75 px**. The contact-aware curves improve
the gap but two rows still exceed the probe's 15 px radius. The published 318 s labels contain no baseline `interp` rows;
the specific three-row interpolation claim there is not verified by builder. The entire 318 s window remains in the probe.

#### pirates-orlando-men

```text
pirates-orlando-men: 477 labelled frames in 18 windows, R = 15 px; stored ball boxes per frame 1.68
  flight         n 441 | B1 conf>=0.25 0.891, any 0.937, ceiling 0.975 | track correct 0.991  wrong place 0.002  missing 0.007
  near_camera    n  36 | B1 conf>=0.25 0.083, any 0.306, ceiling 0.333 | track correct 0.111  wrong place 0.028  missing 0.861
  flight+second  n 441 | B1 conf>=0.25 0.891, any 0.937, ceiling 0.975 | track correct 0.991  wrong place 0.002  missing 0.007
  all windows    n 477 | B1 conf>=0.25 0.830, any 0.889, ceiling 0.927 | track correct 0.925  wrong place 0.004  missing 0.071
  ball rows 35884 (0.615 of the clip); source {'det': 29826, 'interp': 6058}; segments 672
  hazards: rows on a static place 0.000; rows inside {'insert 356.5-361s': 1, 'outro 955-974.1s': 58} (reported); det rows on a box > 130 px: 0
                        n  b1_conf    b1  correct  wrong
window_t0 kind
73        flight       29     0.93  0.93     0.97   0.00
88        flight       30     0.83  1.00     1.00   0.00
276       near_camera  15     0.00  0.27     0.00   0.00
291       flight       30     0.90  0.93     1.00   0.00
320       flight       29     0.97  0.97     0.93   0.03
349       flight       18     0.89  0.94     1.00   0.00
363       flight       29     1.00  1.00     1.00   0.00
378       flight       29     1.00  1.00     1.00   0.00
450       flight       28     0.89  0.96     1.00   0.00
494       flight       29     1.00  1.00     1.00   0.00
523       flight       17     0.59  0.76     1.00   0.00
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

#### pirates-daytona

```text
pirates-daytona: 519 labelled frames in 20 windows, R = 15 px; stored ball boxes per frame 2.22
  flight         n 461 | B1 conf>=0.25 0.744, any 0.863, ceiling 0.959 | track correct 0.974  wrong place 0.013  missing 0.013
  second_ball    n  58 | B1 conf>=0.25 0.586, any 0.724, ceiling 0.845 | track correct 0.845  wrong place 0.000  missing 0.155
  flight+second  n 519 | B1 conf>=0.25 0.726, any 0.848, ceiling 0.946 | track correct 0.960  wrong place 0.012  missing 0.029
  all windows    n 519 | B1 conf>=0.25 0.726, any 0.848, ceiling 0.946 | track correct 0.960  wrong place 0.012  missing 0.029
  ball rows 31254 (0.559 of the clip); source {'det': 25223, 'interp': 6031}; segments 518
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
494       flight       27     0.52  0.63     0.93   0.07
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

### Emitted events in the nine inspected stretches

Format: frame:type(player), where H = hit and B = bounce. This lists output, including errors described above.

**pirates-orlando-men, 71–75.5 s**

4304:B, 4320:H(B2), 4384:B, 4400:H(A1).

**pirates-orlando-men, 281–286 s**

16876:H(A1), 16924:B, 16943:H(B1), 17011:B, 17032:H(A2), 17060:H(B2), 17074:H(A1), 17086:H(A1).

**pirates-orlando-men, 699.7–704 s**

41956:H(A1), 42003:B, 42024:H(B2), 42134:B, 42166:H(A1), 42190:B.

**pirates-daytona, 251–259 s**

15054:H(A2), 15079:H(A2), 15125:H(B1), 15143:H(B1), 15210:B, 15230:H(A1), 15299:H(B1), 15344:H(A1), 15510:B.

**pirates-daytona, 315–321 s**

18960:B, 19039:B, 19061:H(A1), 19109:B, 19145:B, 19173:B, 19210:B.

**pirates-daytona, 485.5–497 s**

29128:H(A2), 29178:B, 29201:H(A1), 29254:B, 29284:H(B2), 29348:H(B1), 29390:H(B2), 29447:H(A1), 29475:H(B2), 29496:H(A2), 29544:H(B2), 29603:H(A2), 29620:H(B1), 29644:H(A1), 29660:H(B1), 29687:H(B1), 29724:B, 29738:H(B1).

**pirates-women, 40.2–55.8 s**

1318:H(A2), 1322:H(A2), 1338:B, 1347:H(B2), 1387:H(A2), 1389:H(A2), 1394:H(A2), 1404:H(A1), 1439:H(A1), 1447:H(A2), 1451:H(A1), 1459:B, 1469:H(A1), 1474:H(A1), 1476:H(A1), 1481:H(A2), 1494:H(B1), 1496:H(A1), 1500:H(A1), 1504:H(A1), 1513:H(A1), 1522:B, 1533:B, 1559:H(A1), 1561:H(A1), 1566:H(A2), 1605:H(A2), 1608:H(A2), 1615:B, 1665:B.

**pirates-women, 139–152 s**

4340:H(B2), 4349:B, 4359:H(A2), 4374:H(B2), 4404:H(A1), 4411:H(A2), 4425:H(A1), 4430:H(A2), 4434:H(A2), 4439:H(A1), 4448:B, 4491:B, 4502:H(A1), 4524:B.

**pirates-women, 295–312 s**

8843:B, 8864:B, 8920:B, 8936:H(A1), 8975:H(A2), 9077:B, 9086:H(B1), 9100:H(A2), 9113:H(A2), 9120:B, 9133:H(A2), 9138:H(A2), 9145:H(A2), 9163:B, 9175:B, 9183:H(A1), 9185:H(A2), 9208:H(A2), 9244:B, 9292:B, 9305:B.
