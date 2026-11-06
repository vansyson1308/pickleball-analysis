# STATUS

Current milestone: **M1 — Calibration**

| Milestone | State | QC verdict |
|---|---|---|
| M0 Foundation | done (merged 2026-11-07) | **PASS** AC-0.1–0.7 |
| M1 Calibration | in progress | — |
| M2 Players | todo | — |
| M3 Ball / 3-D / events | todo | — |
| M4 Rallies / shots / rules / score | ScoreEngine merged early (82/82 test_score) | — |
| M5 Metrics | todo | — |
| M6 Pose & technique | todo | — |
| M7 Report / video / trends | todo | — |
| M8 Broadcast/YouTube mode (low priority) | backlog | — |

D-OWN interim footage received 2026-11-07 (see `qc/fixtures/own/MANIFEST.md`): own1 = 6 m 20 s fixed phone camera 1.48 m high. Court model fails on it → manual point calibration added to M1 (AC-1.4 interim, AC-1.5). Proper footage (camera ≥ 2.5 m, 1080p) to follow later; [OWN] results on own1 are interim.

## Open QC findings (builder: fix these first)
_none — F-M0-1..3 verified fixed on W (see QC log)_

## QC log
- 2026-11-07 QC: baseline review of upstream. Court model good (YOLO26m-pose 14 kps, val mAP50-95(P) 0.975). Object model YOLO26n recall 0.59 (2 of 4 players detected on test frame). Both checkpoints statically verified: pickle globals only torch/ultralytics/collections/builtins.set; `torch.load(weights_only=True)` with allowlist succeeds.

- 2026-11-07 QC verdict **M0 PASS** (m0 @ 1531c01 + main @ f0c691c). L: `pytest -q` 203 passed / 183 skipped (later milestones gated by qc/CURRENT_MILESTONE), test_m0 35/35 incl. 24 crafted malicious checkpoints rejected without execution; ruff clean. W (GTX 1650, py3.10): pytest 203 passed; `pba analyze data/test.mp4 --start 0 --end 60` **44.81 processed fps** (AC-0.7 ≥ 10), precision fp32 for all models via GTX-16 blocklist (F-M0-1), persons in 99.7 % of frames, ball 27.5 %, 5992 player rows, max player speed 7.72 m/s, `pba qc` all 7 checks PASS (F-M0-2 checks present). AC-0.6 player bound holds by construction — accuracy judged in M2. Watch item for M3: ball boxes in only 27.5 % of frames at native 640.

- 2026-11-07 QC: own1 court-model check — only centreline kps confident (9/10/11), others < 0.15 or wrong. QC hand calibration from line fits on a 60-frame median plate: focal 869 px (hFOV 72.5°), camera at (3.29, −3.59, 1.48) m, mean residual 2.50 px over 13 points incl. post bases/tops; overlay verified visually. Camera static (< 0.4 px drift over the clip).
- 2026-11-07 QC: m4-score reviewed & merged — PBA_ALL_MILESTONES=1 test_score.py 82/82 + 28 unit tests.

## Builder log
### 2026-11-07 builder — M0 (branch `m0`)
**Built**
- Packaging: `pyproject.toml` (`pba` entry point, extras `[dev]`, `[gui]`; no `supervision`), `requirements.txt` → `-e .[dev,gui]`, `.gitignore` (runs/, downloaded weights under `models/pretrained/`, schema JSON un-ignored).
- `config/default.yaml` (every SPEC threshold, incl. later milestones) + `config.py` (`load_config(path=None, overrides=None)`, attribute + dict access, deep merge; `analyze_detections` also accepts a partial mapping).
- `safety.verify_checkpoint`: opcode walk with symbolic stack (strings + memo) so `STACK_GLOBAL` is resolved; exact/class-only allowlist (torch storages/rebuild helpers, `torch.nn.modules.*` and `ultralytics.nn.modules.*` CamelCase classes, `ultralytics.nn.tasks.*Model` only — loader functions refused); EXT1/2/4 and unresolvable operands rejected (fail closed); zip (all `*.pkl`) and legacy multi-pickle files. Used by every load: `detect.models.load_yolo`, pretrained download (also SHA-256 pinned), legacy GUI `ModelManager`.
- `types.py` (Box, FrameDetections, MatchMeta, MatchData — `MatchData.info` added for fps/image size/calibration summary), `geometry.py` (SPEC §3 table read-only, net sag, zones, at-line, court masks).
- `detect/`: court (fixed-cam schedule 2 s → 30 s), COCO persons (`yolo26s.pt`, safety-gated download, fallback to object-model Person class if unavailable), ball/paddle (imgsz 1280, capped at 2× native size), device `auto` (CPU fallback with warning, FP16 only on CUDA via `quantize=16`/`half` depending on Ultralytics version), batch inference.
- `pipeline.analyze_detections` / `analyze_video` (+ `reanalyze_dir`); `io/` reader, schemas, writers (Parquet with explicit Arrow schema + CSV for all 7 tables, strict-JSON `metrics.json`), `detections.jsonl.gz` dump of the FrameDetections stream.
- M0 stages: ground homography from court kps (feet only); player tracker (court+margin gating without clipping, ≤ 2 slots per side, brute-force optimal assignment with speed gate, linear interpolation only between known points, tracks split where consecutive samples imply > 8 m/s, boxes cut by the bottom image edge ignored, centred-mean smoothing); 2-D ball track (x/y/z NaN — no 3-D before M3); provisional rallies by ball activity (`end_reason` lost_ball/clip_end, `rally_end` events with `method: m0_ball_activity`); metrics layout (SPEC §7, all keys, K15–K17 + `match.n_rallies` filled, rest null); `schemas/metrics.schema.json` (draft 2020-12).
- CLI: `analyze`, `reanalyze`, `report` (minimal offline Vietnamese report.html), `qc` (schemas, metrics schema, player speed, ball speed from fit samples/`speed_out`, players per side → `qc.json`, exit 1 on failure), `gui`, `trends`/`label` exit 2 "not implemented in M0".
- Upstream defects: #2 (no clipping; core + legacy), #4 (rally count, core + legacy), #5 (own tracker, no supervision, IDs by assignment), #8 (device auto/CPU fallback, CLI/GUI default `auto`), #9 (true interpolation; legacy no longer extrapolates). #1 also removed from the legacy GUI (no ball speed from ground projection); core never projects the ball.
- Old engine moved to `pickleball_analysis/gui/legacy/` (marked LEGACY, no tkinter there); `gui/__init__` is lazy; `main.py` and `pba gui` → `gui/app.py`. Calib/score/technique/pose stubs raise NotImplementedError (`angle_deg`, `knee_angle_deg` implemented).
- Tests: 146 unit tests in `tests/unit/` (~8 s on L) incl. CLI smoke on a 2-s clip cut at test time (shipped models only, no network).

**Measured (L, CPU, 2 cores, Python 3.13)**
- `pytest -q tests/unit`: 146 passed. Same suite on Python 3.10.20 / numpy 2.2.6 / pandas 2.3.3 / ultralytics 8.4.203 venv: 146 passed, no FutureWarnings. `ruff check .` + `ruff format --check .`: clean.
- AC-0.2 `pba analyze data/test.mp4 --out runs/bcast --start 0 --end 60`: completed, 1798 frames, 9 m 12 s wall, **3.27 processed fps on CPU** (persons 230 s, objects 313 s, court 11 calls 5.7 s). All 7 tables (Parquet + CSV) + metrics.json valid.
- AC-0.6 `pba qc runs/bcast`: all PASS — max player speed 7.98 m/s, no ball speeds (no 3-D fit yet), ≤ 2 players/side. Players rows 6031 (817 interpolated), speed median 0.86 m/s, p99 5.9 m/s; ball 1130 rows (750 det), 30 segments; 2 provisional rallies; ground-homography median reprojection 0.56 px (11/11 court samples valid).
- First D-BCAST run before the track-split fix had max 9.73 m/s (93 rows > 8, 90 of them interpolated across dropouts) → fixed in f57decc.
- AC-0.7 (W GPU fps): not measured here — QC please run on W and read `processed_fps` in `runs/bcast/run.json`.

**Known gaps / notes for QC**
- Player speed ≤ 8 m/s is guaranteed by construction (gating + track split), so AC-0.6 on players is a sanity bound, not an accuracy measure; on D-BCAST positions are often wrong because the court is sampled on the fixed-camera schedule while the broadcast camera pans/cuts (stale homography). Broadcast handling is M8; accuracy is M2.
- Team A = near side at start (M0 convention); no side switches/re-ID (M2). A spectator inside the margins with higher confidence can take a free slot at initialisation (M2).
- Provisional rallies are ball-activity segments; on broadcast highlights they are not meaningful (M4).
- No mirror detection for court kps (M1); `calibration.focal_px` null, `locked` false.
- Ruff ≥ 0.16 also formats Markdown code blocks (it reformatted SPEC.md); `*.md` is excluded in `pyproject.toml` — reverted, SPEC untouched.

### 2026-11-07 builder — QC findings F-M0-1..3 + merge of origin/main (QC suite)
**Fixed (claimed, QC to verify on W)**
- F-M0-1: `detect/precision.Predictor` wraps every model. FP32 unless FP16 passes a startup self-check (first `detect.fp16_check_frames` frames run in FP32 and FP16; FP16 used only if FP32 found boxes and FP16 agrees on count within 20 % and top confidence within 0.1; FP16 crash → FP32). `detect.half: auto` (default) skips FP16 entirely on GPUs matching `detect.fp16_blocklist: ["GTX 16"]`; `true` forces the self-check, `false` = FP32. Decision + reason per model is logged and written to `run.json › precision`. Legacy GUI FP16 checkbox now defaults off. Tests: fake predictors in `tests/unit/test_qc_findings_m0.py` (GTX 1650 → FP16 never attempted; broken FP16 → fallback with warning; good FP16 → enabled once; count/conf/crash disagreements; CPU/`false`).
- F-M0-2: `pba qc` adds `detections_present` (FAIL if persons in < `qc.min_person_frame_frac` 50 % of frames or ball in < `qc.min_ball_frame_frac` 5 %, from `detections.jsonl.gz`, else `run.json › detections`; FAIL if neither exists) and `players_present` (`qc.min_player_rows`); `player_speed` / `players_per_side` now FAIL on an empty players table. Tests reproduce the W symptom (court found, 0 persons/balls/paddles) → FAIL; 33 % person frames → FAIL; healthy run → PASS.
- F-M0-3: `effective_imgsz` never exceeds the source long side (640×360 → all models at 640; 1080p → objects 1280, persons 960); `max_upscale` keys removed. `detect.batch: 8`. Frame decode runs on a background thread (`video.prefetch: 32`). `run.json` now records `batch`, `imgsz`, `precision`, `detections`, `processed_fps`.
- Found while merging the QC suite: data/test.mp4 shows no court for ~1 s, so the 2-s clip in `tests/acceptance/test_m0.py` got no homography → empty players → new qc FAIL. The court schedule now searches every `court.search_every_s` (0.25 s) until a usable court (≥ `court.min_kps` confident kps) is found, then follows the 2 s / 30 s schedule.

**Measured (L, CPU)**
- `pytest -q tests/acceptance -k m0`: 35 passed. `pytest -q tests/unit`: 168 passed. Python 3.10 venv: `tests/unit` + `tests/acceptance/test_m0.py` 203 passed (FutureWarnings as errors). `ruff check .` / `ruff format --check .` clean (incl. qc/).
- `pba analyze data/test.mp4 --out runs/bcast --start 0 --end 60` (FP32, all models imgsz 640, batch 8): 1798 frames, **5.86 processed fps on CPU** (was 3.27; objects 313 s → 74 s), 5 m 10 s wall. `pba qc`: all 7 checks PASS — persons in 99.7 % of frames, ball in 26.4 %, 6007 player rows, max player speed 8.00 m/s (bound), no ball speeds, ≤ 2/side.
- Trade-off: at native 640 the object model finds fewer balls than at upscaled 1280 (508 ball boxes vs ~750 tracked detections before). SPEC 5.2's imgsz ≥ 1280 still applies to ≥ 1280-px sources; a dedicated ball model is M3b.
- Full `pytest -q` (unit + all acceptance + qc/sim): 27 failed, 241 passed, 118 skipped. All 27 failures are later-milestone accuracy tests (test_m2 IDF1/speed/distance, test_m4 rallies/shots/score, test_m5 K3/K18, test_metrics K1/K3/K4/K5/K11/K18/K19/K20) — see Questions. Nothing that passed before fails now.

### 2026-11-07 builder — M4 score engine only (branch `m4-score`, parallel to M1)
**Built**: `events/score.py` `ScoreEngine` per API_CONTRACT (pure, no CV): side-out doubles 0-0-2, server 1/2, side out to the right-court player [5.B.2], server switches sides on points won, parity [5.B.3] via `expected_side`; rally scoring [14.A]; singles; `game_to`/`win_by`; rallies after game over ignored; `replay()` no-op. Additions beyond the contract (backward compatible): kw `end_change=True` → `end_change_at = (game_to+1)//2` (6/8/11, [21.B]) and persistent `state()["ends_switched"]`; `state()["server_role"]` ("starting"|"partner", doubles; None singles) for identity-based parity checks; `ScoreEngine.parity_check(team_score, starting_server_side)` (SPEC 5.7) and `parity_ok(team, side)`. Rally-winner derivation from end reason is not in here (pipeline M4 work).
**Measured (L)**: `PBA_ALL_MILESTONES=1 pytest -q tests/acceptance/test_score.py` 82/82 passed; `tests/unit/test_score_engine.py` 28 passed; plain `pytest -q` green; ruff clean. No test in test_score.py looks inconsistent with RULES_DIGEST §4.

## Questions
_(builder → QC)_
**QC answers 2026-11-07:** (1) metrics shapes accepted as proposed, BUT where `tests/acceptance/test_metrics.py` reads a different path/shape, the test wins — read it before M5. (2) `detections.jsonl.gz` + `pba reanalyze DIR`: accepted, added to SPEC §8. (3) Milestone gating: done by QC via `qc/CURRENT_MILESTONE` (now 1). (4) Env: QC now uses its own checkout `/home/claude/qcwt`; builder, run from your worktree and `pip install -e .` there.
- metrics.json shapes I chose where SPEC §7 is not explicit (please confirm or correct before M5): K8 as two keys `K8_speedup_count` {count} + `K8_speedup_win_rate` {rate}; K24 as `K24_points_won_on_serve`, `K24_points_won_on_return`, `K24_side_outs` {count}; K6 extra `pct_at_opp_contact`; K18 extra `pct_time_2_4m`; K11 `{"counts": {net,out,two_bounce,nvz}}`; K14 `{"soft": dist, "drive": dist}`; K15/K16/K17 `{"value"}`; K22 `K22_technique: {check: {counts, pct}}`; per-player `heatmap`; `match.n_rallies`; `score.parity_violations`; extra `meta`/`calibration` fields.
- `detections.jsonl.gz` is written to every analyze out dir (≈160 KB per minute at 640×360) and `pba reanalyze DIR` re-runs analysis from it — OK to keep as an addition to SPEC §8?
- AC-0.1 says full `pytest -q` passes, but M2/M4/M5/metrics acceptance tests gate on "table non-empty" / "metrics has players", and M0 deliberately fills players (fixes #2/#5), provisional rallies (#4) and the metrics skeleton (SPEC §7 layout with nulls). So those 27 tests run and fail instead of skipping. I did not empty those tables or stub out `compute_metrics` to force skips, because that would hide working M0 code. Please choose: gate them by milestone (e.g. a `PBA_MILESTONE` env var or marker), xfail them until their milestone, or tell me to make `compute_metrics` raise NotImplementedError until M5 (that alone clears only the test_metrics part).
- Environment on L: the system-wide editable install (`/usr/local/bin/pba`, `import pickleball_analysis` outside a checkout) currently resolves to `/home/claude/qc-m0`, not this branch's worktree. My smoke runs used `python -c "from pickleball_analysis.cli import main; ..."` from the worktree root. Run QC's `pba` from the checkout under test, or reinstall `pip install -e .` there first.
