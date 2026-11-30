# QC test infrastructure (QC-owned — builder must not edit)

**v2 (2026-11-08):** M2 acceptance = `tests/acceptance/test_m2.py` (auto + roster modes) and the FROZEN
`tests/acceptance/test_m2_regression.py` (14 club situations, roster mode). The 2026-11-07 robustness suite is archived in
`qc/archive/` (not collected). `Scenario.roster()` / `Scenario.match_meta(roster=True)` build the coach's roster from the sim's
`person_ids`; `qc.acc.analyzed(sc, roster=True)` runs the semi-automatic mode. Probes: `qc/probes/m2/keys.py` (complexity budget),
`probe_scaling.py` (AC-2.6). Fixture `qc/fixtures/own/own1_roster.json` = hand-made roster for own1 (frame 457).

`qc/sim/` is an **independent** simulator of doubles pickleball seen by a fixed court camera. It never imports
`pickleball_analysis`, except the thin adapter `qc.sim.detections.to_stream()`, which wraps the raw frames into
`pickleball_analysis.types.Box` / `FrameDetections` (SPEC §4.1). The acceptance tests in `tests/acceptance/`
feed that stream to `analyze_detections` and compare the result with the simulator's ground truth.

## Run

```bash
pytest -q tests/acceptance qc/sim/tests          # whole QC suite (milestones not built yet are skipped)
pytest -q qc/sim/tests                           # simulator self-consistency only (~30 s)
pytest -q tests/acceptance/test_score.py         # AC-4.1 rule cases
PBA_OWN_DIR=/path/to/club/clips pytest -q tests/acceptance -m own   # [OWN] criteria (club footage)
python qc/fixtures/make_pose_fixtures.py         # regenerate qc/fixtures/pose_cases.json
```

Skipping rules: a test is skipped when `pickleball_analysis` does not yet re-export `analyze_detections`, when
the module/attribute it needs is missing (`qc.acc.require`), or when a builder stub raises
`NotImplementedError`. `[OWN]` tests (`@pytest.mark.own`) run only with `PBA_OWN_DIR` set. Scenarios and
`analyze_detections` results are cached per process, so M2–M5 share one pipeline run per scenario.

## Simulator modules

| module | content |
|---|---|
| `court.py` | SPEC §3 world frame, 14 keypoint table, net sag model, zones, "at the line", mirror permutations |
| `camera.py` | `random_camera` (AC-1.1 ranges, looking at the court centre, square pixels, principal point at centre), `project(K,R,t,xyz)`, noisy keypoints (σ 1.5 px, conf 0.9), `mirror_kps` (`lr`, `tb`, `both`) |
| `physics.py` | quadratic-drag flight (k = 0.012 1/m), bounce e = 0.7 + Coulomb friction, net collision, launch solver |
| `motion.py` | player paths: cubic Hermite through keyframes, peak speed capped |
| `rally.py` | match generator (`SimConfig`): serve/return/third shot/dinks…, positions, faults, score, end change |
| `score_ref.py` | QC reference score engine (side-out 0-0-2, rally scoring, singles, win by 2, parity 5.B.3) |
| `shot_ref.py` | QC reading of the SPEC §5.7 shot-type rules (precedence below) |
| `pose.py` | COCO-17 stick figure (knee angle, trunk lean, wrist), hand/paddle model |
| `detections.py` | `render()` → raw stream (person cylinders 1.75 m, ball 0.074 m ≥ 3 px, paddles, court kps, pose), noise, dropouts, false positives, a spare ball lying outside the court; `to_stream()` adapter |
| `gt.py` | ground-truth tables with SPEC §4.2 column names (+ QC extra columns) |
| `metrics_eval.py` | event F1 (±k frames, Hungarian), IDF1 / ID switches (≤ 0.5 m, motmetrics definition), position errors, K3/K18 reference values |
| `technique_gt.py` | clear-cut M6 technique cases with GT verdicts |
| `scenarios.py` | named deterministic scenarios (below) |

## Scenarios

| scenario | content | used by |
|---|---|---|
| `basic_game(seed=1)` | 12 rallies, default noise, 2 spectators + referee | sim tests |
| `crossings(seed=2)` | 14 rallies, frequent stacking switch, poach across the centre, one-up-one-back | AC-2.1/2.2 |
| `end_change_match(seed=3)` | full game to 11 + 10 rallies of game 2 after the end change (≥ 30 rallies), crossings, bystanders | AC-2.x, 3.x, 4.2, 5.3 |
| `full_game(seed)` | one complete game to 11 (seeds 201–203 in tests) | AC-4.3 final score |
| `parity_errors(seed=5)` | 30 % of serves with one team in swapped courts | AC-4.3 parity |
| `two_bounce_faults(seed=6)` | receiver volleys the serve / server volleys the return (≥ 8 faults) | AC-4.2 |
| `nvz_faults(seed=7)` | volleys with feet 0.4–0.6 m inside the NVZ | M4 rules |
| `rally_scoring_game`, `singles_game`, `high_fps` (60 fps), `clean` (no detector noise) | options / robustness | M2, M3 |
| `technique_cases(seed=12)` | pose stream with clear-cut cases for all 8 checks | AC-6.2 |
| `camera_poses(n, seed)` | random fixed cameras | AC-1.1/1.2 |

Default scenario camera: 5 m high, 5 m behind the near baseline, centred, hFOV 80°, aimed at (3.048, 3.5, 0),
1920×1080 — all 14 keypoints, the players behind both baselines and the bystanders are in view.

## AC → test map (thresholds copied from docs/ACCEPTANCE.md)

| AC | test | threshold |
|---|---|---|
| 0.2 / 0.6 | `test_m0.py::test_cli_*` (2-s clip of data/test.mp4) | all SPEC §4.2 tables + columns, metrics.json layout/schema, player speed ≤ 8 m/s, ball speed ≤ 35 m/s |
| 0.3 | `test_m0.py::test_headless_imports` | no tkinter / customtkinter after importing every non-gui submodule |
| 0.4 | `test_m0.py::test_shipped_models_*` | both models accepted without unpickling + `test_malicious_checkpoint_rejected` (24 crafted payload/protocol/container cases, sentinel proves non-execution) |
| 0.5 | `test_m0.py::test_device_auto_*`, `test_load_config_*` | `device="auto"` default; config keys |
| 1.1 | `test_m1.py` (60 cameras × 10 frames, σ 1.5 px) | median focal err ≤ 3 %, median 3-D reproj ≤ 3 px, median ground err ≤ 0.10 m |
| 1.2 | `test_m1.py::test_ac_1_2_*` (`lr`, `tb`, `both`) | camera centre ≤ 0.3 m, ground err ≤ 0.10 m |
| 1.3 | `test_m1.py::test_ac_1_3_*` (slow, first 10 s of D-BCAST) | `calibration.reproj_err_px` ≤ 3 |
| 2.1 | `test_m2.py` | IDF1 ≥ 0.95, ID switches ≤ 1 per 10 rallies, bystanders never players |
| 2.2 | `test_m2.py` | median foot error ≤ 0.15 m, speed RMSE ≤ 0.4 m/s, distance error ≤ 5 % |
| 2.3 | `test_m0.py::test_cli_qc_and_sanity`, `test_m2.py` | ≤ 2 players per side, speed ≤ 8 m/s |
| 3.1 | `test_m3.py` | bounce F1 ≥ 0.90 (±3 frames), landing median ≤ 0.25 m, hit F1 ≥ 0.90, correct player ≥ 95 % |
| 3.2 | `test_m3.py` | speed err median ≤ 10 %, apex ≤ 0.25 m, net clearance ≤ 0.10 m |
| 3.3 | `test_m3.py::test_ac_3_3_*` | airborne 3-D ball within 0.3 m (z) / 0.5 m (xy) of truth |
| 3.4 | `test_m3.py::test_ac_3_4_*` | `pba label --help`, `scripts/train_ball.py --help` |
| 4.1 | `test_score.py` (82 cases) | 100 % |
| 4.2 | `test_m4.py` | rally count exact, winner ≥ 95 %, idx ≥ 95 %, type macro ≥ 85 %, two-bounce faults ≥ 90 % |
| 4.3 | `test_m4.py` | final score exact ≥ 90 % of 3 full games; every injected parity error flagged |
| 5.1 / 5.2 | `test_metrics.py` (hand-built MatchData) | 1 % tolerance; K1, K3, K4, K5, K11, K15, K18, K19, K20 numerically; K1–K24 keys; num/den; null when den = 0 |
| 5.3 | `test_m5.py` | K3 median error ≤ 0.2 s; K18 error ≤ 0.15 m |
| 6.1 | `test_m6.py` + `qc/fixtures/pose_cases.json` | angle ±0.05°, knee angle ±0.5° |
| 6.2 | `test_m6.py` | serve legality FAULT/UNCERTAIN/OK fixtures, UNCERTAIN on low conf; ≥ 90 % correct per check on `technique_cases` |
| [OWN] 1.4, 2.4, 3.5, 4.4, 6.3 | `@pytest.mark.own` placeholders | QC manual run on D-OWN |

## QC readings of ambiguous SPEC points

1. **Point ball**: bounce at ball-centre z = 0 (SPEC §5.5); net clearance = ball-centre z at the net plane − net height there.
2. **Shot-type precedence** (`shot_ref.py`): idx 1 serve, idx 2 return, then overhead > lob > speedup > reset > dink > drop > drive.
   "Incoming shot fast (≥ 10 m/s)" = ball speed just before contact (not the previous shot's launch speed —
   physically every deep return leaves at > 10 m/s, which would make every third-shot drop a reset). Reset's
   "contact_z < 0.5 m in transition/back" applies only when the hitter's feet are not "at the line". The
   generator keeps margins from all thresholds so these readings rarely matter.
3. **Outcomes**: a rally ending on a double bounce is `end_reason = double_bounce` with the last shot's outcome
   `winner`; `error_double_bounce` is not generated. Shots ending in the net / out are excluded from type accuracy.
4. **Landing** of a volleyed shot is NaN (it never touched the ground); QC extra columns carry the projected landing.
5. **Rally end time**: second bounce (winner), out bounce, ground contact after a net hit, or the faulting contact.
6. **Score API**: call "S-R-n" (side-out doubles) or "S-R"; `server_side` = court of the current server; after a
   side out the right-court player serves first; `expected_side(team, "starting")` follows 5.B.3. Rally scoring:
   server court and the receiving team's game-winning point are not asserted. Final score = `[A, B]` of the last game.
7. **K3** "receiving player" = the returner only; "first frame at the line" = feet in (2.1336, 2.7336] m from the net.
   Percentages may be fractions or percent. K18 frame domain (in-rally vs all frames) not fixed: test accepts either.
8. **Ground back-projection (AC-1.1)**: median over cameras of the per-camera mean error at the 14 keypoints.
   Random camera poses are rejection-sampled until all 14 keypoints are inside the image (CAMERA_SETUP requires
   all four corners visible).
9. **Mirrored keypoints (AC-1.2)**: `lr` and `tb` relabelings are reflections; `both` is a 180° rotation, resolved
   by "camera end = near end" (SPEC §3). All three must give the true camera.
10. **Parity false alarms**: QC also requires ≤ 10 % false parity flags on correct rallies (not in ACCEPTANCE.md).
11. **Ends**: only the between-games end change is simulated (no mid-game switch at 6 for deciding games).
12. **Bystanders**: the referee stands 1.5 m outside the right sideline at the net (inside the SPEC 1.8 m candidate
    margin, on purpose); spectators stand outside the candidate area; the end-change walk goes round the left post.

## Open items

- AC-0.1, 0.7, 6.4, 7.x, G.x are run/reviewed manually by QC (install, W timing, report screenshots).
