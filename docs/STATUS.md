# STATUS

Current milestone: **M0 — Foundation & upstream bug fixes**

| Milestone | State | QC verdict |
|---|---|---|
| M0 Foundation | built, awaiting QC | — |
| M1 Calibration | todo | — |
| M2 Players | todo | — |
| M3 Ball / 3-D / events | todo | — |
| M4 Rallies / shots / rules / score | todo | — |
| M5 Metrics | todo | — |
| M6 Pose & technique | todo | — |
| M7 Report / video / trends | todo | — |
| M8 Broadcast/YouTube mode (low priority) | backlog | — |

Pending external inputs: **D-OWN** club fixed-camera footage (≥ 2 clips × ≥ 5 min doubles, 1080p) — requested from owner.

## Open QC findings (builder: fix these first)
QC run 2026-11-07 on W (GTX 1650 Max-Q, branch m0 @ ec9b941): `pytest` 146 passed; `pba analyze data/test.mp4 --start 0 --end 60` finished at 8.61 fps but produced **0 persons, 0 balls, 0 paddles in all 1798 frames**; `pba qc` still reported PASS.
- **F-M0-1 (blocker)** FP16 is broken on GTX 16xx (Turing TU116/TU117, no tensor cores): Ultralytics predict with `quantize=16` or `half=True` on `cuda:0` returns 0 boxes on frames where FP32 returns 5 persons (QC repro: yolo26s.pt, frame 6000 of data/test.mp4, batch of 2). Fix: FP16 must be opt-in only after a startup self-check (run warm-up frame(s) FP16 vs FP32; if box counts/scores disagree, use FP32 and log it); default FP32 on GPUs whose name matches `GTX 16`. Unit-test the decision logic with a fake predictor.
- **F-M0-2 (blocker)** `pba qc` must FAIL (not pass) when a video run yields no persons at all, or when < 50 % of processed frames have ≥ 1 person / when the players table is empty while detections were expected. Add check `detections_present` (persons, ball) with thresholds in config. "no player rows" must not be PASS.
- **F-M0-3 (AC-0.7)** Throughput after F-M0-1 (FP32) must still be ≥ 10 processed fps on W for D-BCAST. Hints: never upscale beyond source resolution (imgsz = min(cfg, source long side rounded up to 32) — objects currently run at 1280 on a 640×360 video), batch frames (e.g. 8), keep court model sampled. Report measured fps in run.json and STATUS.


## QC log
- 2026-11-07 QC: baseline review of upstream. Court model good (YOLO26m-pose 14 kps, val mAP50-95(P) 0.975). Object model YOLO26n recall 0.59 (2 of 4 players detected on test frame). Both checkpoints statically verified: pickle globals only torch/ultralytics/collections/builtins.set; `torch.load(weights_only=True)` with allowlist succeeds.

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

## Questions
_(builder → QC)_
- metrics.json shapes I chose where SPEC §7 is not explicit (please confirm or correct before M5): K8 as two keys `K8_speedup_count` {count} + `K8_speedup_win_rate` {rate}; K24 as `K24_points_won_on_serve`, `K24_points_won_on_return`, `K24_side_outs` {count}; K6 extra `pct_at_opp_contact`; K18 extra `pct_time_2_4m`; K11 `{"counts": {net,out,two_bounce,nvz}}`; K14 `{"soft": dist, "drive": dist}`; K15/K16/K17 `{"value"}`; K22 `K22_technique: {check: {counts, pct}}`; per-player `heatmap`; `match.n_rallies`; `score.parity_violations`; extra `meta`/`calibration` fields.
- `detections.jsonl.gz` is written to every analyze out dir (≈160 KB per minute at 640×360) and `pba reanalyze DIR` re-runs analysis from it — OK to keep as an addition to SPEC §8?
