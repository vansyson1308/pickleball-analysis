# Public API contract (QC-owned; acceptance tests import exactly these)

Builder must implement these names/signatures. Internals are free. Additions allowed; renames/removals not.

```python
# pickleball_analysis/__init__.py re-exports
from pickleball_analysis import analyze_detections, analyze_video, load_config

# types
from pickleball_analysis.types import Box, FrameDetections, MatchData, MatchMeta, Roster, RosterEntry
#   Box(x1, y1, x2, y2, conf)                       — pixels
#   FrameDetections(frame, t, court_kps, persons, balls, paddles, pose=None, appearance=None)   (SPEC §4.1)
#     appearance: list aligned with persons of np.ndarray | None (added 2026-11-07, M2 round 3)
#   RosterEntry(player_id: str, frame: int, box: Box | None = None, foot_uv: tuple[float, float] | None = None,
#               name: str | None = None, handedness: "right"|"left"|None = None)              (added 2026-11-08, v2, SPEC §5.4)
#   Roster(entries: list[RosterEntry], first_server_team: "A"|"B"|None = None)
#   MatchMeta(mode="doubles"|"singles", first_server_team="A"|"B"|None, scoring="sideout"|"rally", game_to=11,
#             team_names: dict[str,str] | None = None, roster: Roster | None = None)         (roster added 2026-11-08, v2)
#   MatchData: attributes players, ball, events, contacts, shots, rallies, pose, technique (pandas.DataFrame, columns per SPEC §4.2;
#              contacts added 2026-11-16, M3 round 5, SPEC §5.6 v2.9),
#              camera (Camera | None), metrics (dict, SPEC §7 layout), meta (MatchMeta)

analyze_detections(stream, fps: float, image_size: tuple[int, int], config=None, match_meta=None, camera=None,
                   corrections: list[dict] | None = None) -> MatchData
#   camera: a calibrated Camera (e.g. from calibrate_from_points); when given, court_kps are not needed (added 2026-11-07)
#   corrections: ordered ops {"op": "tag"|"swap"|"unknown"|"rally"|"score", ...} per SPEC §5.4 v2 (added 2026-11-08, v2);
#   deterministic: same inputs → identical tables (acceptance R15 compares rows outside the corrected windows)
from pickleball_analysis.track.appearance import person_descriptor   # added 2026-11-07 (M2 round 3)
person_descriptor(image_bgr: np.ndarray, box: Box) -> np.ndarray | None   # appearance vector of one person box
analyze_video(path, out_dir, config=None, match_meta=None, device="auto", start_s=None, end_s=None) -> MatchData
load_config(path: str | None = None) -> Config        # Config supports attribute + dict access: cfg["players"]["max_speed_mps"]

# safety
from pickleball_analysis.safety import verify_checkpoint, UnsafeModelError
verify_checkpoint(path) -> None                        # raises UnsafeModelError; must NOT unpickle

# geometry
from pickleball_analysis.geometry import COURT_KEYPOINTS_WORLD   # np.ndarray (14, 3) per SPEC §3
from pickleball_analysis.geometry import net_height_at(x: float) -> float

# calibration
from pickleball_analysis.calib import calibrate, Camera
calibrate(kps_seq: list[np.ndarray (14,3)], image_size: tuple[int,int]) -> Camera
Camera.K (3x3), Camera.R (3x3), Camera.t (3,), Camera.focal (float, px)
Camera.project(xyz: np.ndarray (N,3)) -> np.ndarray (N,2)
Camera.image_to_ground(uv: np.ndarray (N,2)) -> np.ndarray (N,2)  # intersection with z=0
Camera.reprojection_error(kps (14,3)) -> float                   # mean px over kps with conf >= threshold
calibrate_from_points(points: list[dict], image_size) -> Camera   # dicts {"name","u","v"} or {"X","Y","Z","u","v"}
#   names: the 14 SPEC §3 kps + net_top_left/right/center, post_top_left/right (world XYZ in geometry.py)
Camera.reprojection_error_points(points: list[dict]) -> float     # mean px residual over the given points
save_camera(camera, path, points=None) -> None ; load_camera(path) -> Camera   # calib.json format (SPEC §5.3)

# score (pure rules, no CV)
from pickleball_analysis.events.score import ScoreEngine
eng = ScoreEngine(mode="doubles", scoring="sideout", game_to=11, win_by=2, first_server_team="A")
eng.state() -> dict  # {"serving_team": "A", "server_number": 2, "score": {"A": 0, "B": 0},
                      #  "call": "0-0-2", "server_side": "right"|"left", "game_over": False, "winner": None}
eng.rally(winner_team: str) -> dict   # applies one rally outcome, returns new state()
eng.replay() -> dict                  # no change
eng.expected_side(team: str, player: "starting"|"partner") -> "right"|"left"   # position parity (RULES_DIGEST §4)
# singles: call is "S-R" two numbers; rally scoring: call "S-R" two numbers, one server per side out.

# metrics
from pickleball_analysis.metrics import compute_metrics
compute_metrics(match: MatchData, config=None) -> dict   # SPEC §7 layout
#   each player block: "evidence": {kpi: [{"rally_id": int, "t": float, "value": float|None}]}   (SPEC v2.20, M7 round 3)
#   SPEC v2.21 (M7 round 4): K3's evidence = its arrivals; "K3_kitchen_arrival_s_never" holds the never-arrived (value: seconds left)

# shot columns (M7 round 3, added 2026-11-28, SPEC v2.13 / v2.20; the function the build already has)
from pickleball_analysis.events.shot_types import shot_columns
shot_columns(shots: DataFrame, players: DataFrame, fl_by_frame: dict, config) -> DataFrame
#   columns attack_height, popup, popup_converted, receivers_at_line (object: True / False / None / str), shots' index;
#   fl_by_frame: contact frame -> {"apex": float|None, "opp": float|None (the flight's height over the opponent's side)}

# technique (M6)
from pickleball_analysis.technique import angle_deg, knee_angle_deg, serve_legality
angle_deg(a, b, c) -> float            # angle at b, degrees
knee_angle_deg(kp17: np.ndarray (17,3), side: "left"|"right") -> float
serve_legality(kp17, paddle_box: Box | None, contact_uv) -> "FAULT"|"UNCERTAIN"|"OK"

# report (M7 round 2, added 2026-11-28, SPEC §5.10 v2.19, AC-7.1)
from pickleball_analysis.report import write_report
write_report(out_dir, config: dict | None = None, history: list | None = None) -> Path   # out_dir/report.html from the run's tables, metrics.json and clips/index.json
#   history (M7 round 3, SPEC v2.20): earlier match dirs; their players' means replace the targets of "3 điều cần sửa"
from pickleball_analysis.report import write_trends   # M7 round 3, AC-7.3, SPEC v2.20
from pickleball_analysis.report.reel import write_reel   # after M7 (SPEC v2.22): DIR/xem_ca_tran.mp4 + xem_ca_tran.json
write_reel(out_dir) -> Path
from pickleball_analysis.report.share import write_share, follow_x   # after M7 round 2 (SPEC v2.23)
write_share(out_dir, top: int | None = None) -> list[Path]   # out_dir/share/<rally_id>_9x16.mp4 (H.264 1080x1920) + share/index.json
follow_x(target_u, frame_w: int, crop_w: int, max_step: float) -> np.ndarray   # the 9:16 window's left edge per frame (SPEC v2.23)
# report.html (SPEC v2.23): <script type="application/json" id="moments"> {"fixes": [{"player", "kpi",
#   "moments": [{"rally_id", "clip", "s", "caption"}]}]}; li.fix > button.review opens dialog#review-player
from pickleball_analysis.report.overlay import trail_joins   # SPEC v2.23 (Answer 83 b)
trail_joins(ball_uv: dict, f: int, fps: float, max_gap_frames: int = 3, max_jump_px: float = 150.0, stride: int = 1) -> list[tuple]
# The app (SPEC v2.24, DECISIONS D38); the version (Answer 95): one release in pyproject.toml, __version__, `pba --version`
# ("pba X.Y.Z") and the top heading of CHANGELOG.md (QC's test reads CHANGELOG); 1.0.0 was the first, 1.1.0 the second
from pickleball_analysis.app import make_app
make_app(library: Path, port: int = 0, token: str | None = None, runner=None) -> tuple[ThreadingHTTPServer, str]
#   url "http://127.0.0.1:<port>/?t=<token>"; runner(argv: list[str]) -> process with .poll()
#   API: GET /api/matches, GET /api/frame?video=&t=, POST /api/court, POST /api/run, POST /api/open, POST /api/pick-video,
#        GET /files/<path>?t=  (SPEC v2.24); header X-PBA-Token on /api/*
# pba doctor --json PATH: {"version","python","torch","cuda","gpu","gpu_temp_c","ffmpeg","ffprobe","h264",
#   "models":[{"path","sha256","ok"}],"disk_free_gb","errors":[],"warnings":[]}; exit 0 iff errors == []
# run_progress.json: {"version","status","stage","index","of","done","started","elapsed_s","message","pid"}  (pid: v2.25, Answer 89)
# <library>/<id>/names.json: {"A1": name, ...} (v2.25, Answer 87); <library>/app.log (v2.25, Answer 92)
# report.html (v2.25): header.cover (h1, .meta, nav.toc) first; .strip > [data-winner] one per rally; report/report.css, report/cover.svg, report/fonts/
# report.html script#moments: each moment {"rally_id","clip","s","caption","overlay"}  (v2.24 adds "overlay")
write_trends(match_dirs: list, out_dir, config: dict | None = None) -> Path   # out_dir/trends.html (+ trends.csv)

# clips (M7 round 1, added 2026-11-28, SPEC §5.10, AC-7.0)
from pickleball_analysis.report import write_clips
write_clips(out_dir, video_path, overlay: bool = True) -> Path   # writes out_dir/clips/ and returns clips/index.json
# clips/index.json: {"video": str, "fps": float, "padding_s": 1.0,
#   "clips": [{"rally_id": int, "t_start": float, "t_end": float, "server": str|None, "winner": "A"|"B"|None,
#              "shots": int, "flags": [str], "file": "clips/<rally_id>.mp4", "overlay": "clips/<rally_id>_ov.mp4"|None}]}
# one entry per rally of rallies.parquet, in its order; t_start / t_end are the rally's (the file adds the padding)
# M8 round 1 (SPEC v2.27, DECISIONS D41): a customer's video in, the deliverable out
from pickleball_analysis.ingest import ingest
ingest(src, out_dir, config=None) -> dict   # out_dir/source.mp4 + out_dir/ingest.json (= the dict); `pba ingest SRC --out DIR`, exit 0 / 3 (verdict fail)
# ingest.json: {"version": 1, "src": {"name","bytes","codec","width","height","rotation","fps","vfr","hdr","duration_s"},
#   "out": {"path": "source.mp4","codec","width","height","fps","frames","duration_s","reencoded"},
#   "checks": [{"id","level","value","limit","message"}] ids in order duration, resolution, fps, bitrate, light, court, stable;
#   level ok | warn | fail | skip; "verdict": ok | warn | fail; "seconds"}
from pickleball_analysis.job import run_job
run_job(job_dir, runner=None) -> dict   # the final status; `pba job DIR`, exit 0 done / 2 needs_court / 3 failed
# DIR/job.json: {"video", "mode": "auto"|"match", "names"?: {"A1",...}, "court_points"?: points.json document, "config"?}
# runner(argv: list[str]) -> int, argv = ["run", DIR/source.mp4, "--out", DIR/run, "--points" DIR/points.json | "--calib" DIR/calib.json, ...]
# DIR/status.json: {"state": queued|ingesting|calibrating|needs_court|running|printing|done|failed, "stage", "progress" 0..1,
#   "message", "error": null | {"code": input_rejected|run_failed|print_failed|internal, "message"}, "court_frame"?, "updated"}
# DIR/outputs.json: {"report_html": "run/report.html", "report_pdf": "run/report.pdf", "film", "clips", "share": [...]}  (relative to DIR; null when absent)
from pickleball_analysis.report.printpdf import print_report
print_report(run_dir, out=None) -> Path   # run_dir/report.pdf by headless Chromium; `pba print DIR`
# The app (Answer 98): cookie pba_t_<port> adds Max-Age=2592000; a refused page or file -> 403 text/html (Vietnamese, no token); the API's 403 stays JSON
# M8 round 2 (SPEC v2.28, DECISIONS D44)
# ingest.json: src gains "interlaced"; a copied AV1 / HEVC / VP9 source keeps its codec in out.codec
from pickleball_analysis.bench import bench
bench(video, start=None, seconds=60.0, config=None, streams=1) -> dict   # `pba bench VIDEO --out FILE [--start S] [--seconds N] [--streams K] [--config C]`
# bench.json: {"version", "machine": {"os","python","cpu","gpu","driver","vram_gb","torch","ultralytics","ffmpeg"},
#   "video": {"name","width","height","fps"}, "segment": {"start_s","seconds","frames"}, "decode_fps",
#   "models": [{"name","weights","imgsz","batch","half","every","ms_per_frame"}], "product_fps", "streams", "aggregate_fps",
#   "gpu": {"clock_mhz","temp_c","use_pct","power_w"} | null, "seconds",
#   "appearance_ms_per_frame", "device", "profile"}   # M8 round 3 (SPEC v2.29, Answer 108)
# config: detect.profile: quality | fast (default quality; SPEC v2.29)

# R2 — release 2.0.0 (SPEC v2.30, DECISIONS D50; `docs/prompts/R2_MISSION.md`; QC's tests `tests/acceptance/test_r2.py`)
# The harness (S0-1, accepted 2026-12-11; R2 WP0)
from pickleball_analysis.eval import run_events_stages, perturb_frames, perturb_players, load_eval_set
run_events_stages(frames, players, camera, image_size, fps, meta, cfg) -> (rallies, events, shots, seconds_per_stage)   # `pba run`'s own path, no event pose
perturb_frames(frames, seed, sigma_ball_px=1.0, sigma_person_px=3.0, sigma_conf=0.005) -> list[FrameDetections]
perturb_players(players, camera, image_size, cfg, seed, sigma_person_px=3.0, sigma_conf=0.005) -> DataFrame
#   every sigma 0 -> the inputs, exactly (F-v2-79)
load_eval_set(path) -> dict   # QC's file, default qc/eval/dpub.json: clips (id, scorer per decoder, config, meta), robustness (control, jitter, real), flip, reference, gates
# `pba eval --tier 0 | 1 | all [--set FILE] [--full] [--out eval.json] [--clips ...] [--workers N]`
#   tier 0: the pure-logic unit tests (< 30 s on W). tier 1: per clip the unperturbed run, the control (sigma 0; tables
#   must equal the unperturbed ones or eval exits 3), the jitter seeds, the real variants. --full: no cache.
# eval.json: {"schema_version": 2, "commit", "set", "decoder", "wall_seconds", "stage_cpu_seconds", "cache": {"hits","misses"},
#   "clips": {id: {"scorer": {"file","sha256"}, "config_hash", "unperturbed": {"metrics","seconds","stage_seconds"},
#     "control_identical": true, "perturbations": {name: {"metrics","n_flips","flip_rate"}},
#     "robustness": {"flip_rate", "worst_variant", "max_abs_delta_end_matched", "max_abs_delta_one_per_point", ...},
#     "flips": [{"variant","rally","cause","t_end_before","t_end_after","end_reason_before","end_reason_after","winner_before","winner_after","why"}]}},
#   "flip_causes": [{"cause","count"}], "gate": "go" | "partial" | "no_go" | null}
# config: rally.decoder: rules | soft   (rules = 1.1.1's decoder, byte-identical tables; soft: events/soft*.py, R2 WP1)

# Game state v1 (R2 WP2): one document per run, a pure function of the tables; what the page plays
from pickleball_analysis.state import build_game_state, write_game_state, load_game_state
build_game_state(md: MatchData) -> dict            # needs md.info["fps"], ["image_size"], ["n_frames"], ["duration_s"]
write_game_state(md, out_dir) -> Path              # out_dir/game_state.json, UTF-8, no NaN / Infinity (null); `pba state RUN` from a run's tables
load_game_state(path_or_run_dir) -> dict
# {"schema": "pba.game_state", "version": 1, "fps", "n_frames", "duration_s", "image_size": [w, h],
#  "court": {"width_m": 6.096, "length_m": 13.4112, "net_y_m": 6.7056, "nvz_y_m": [4.572, 8.8392]},
#  "trust_p": report.trust_p (default 0.8),
#  "players": [{"id", "team", "name": str | null}]                      sorted by id
#  "tracks": {id: {"frame": [...], "u": [...], "v": [...], "x": [...], "y": [...], "mark": [...]}}   the players table's rows, by frame
#  "ball": {"frame", "u", "v", "x", "y", "z", "mark"}                   the ball table's rows; x, y, z null without a 3-D estimate
#  "events": [{"id", "type", "frame", "t", "player_id" | null, "x", "y", "z", "p": 0..1 | null, "why": str, "rally_id" | null}]   the events table's order
#  "shots": [{"id", "rally_id", "idx", "player_id", "frame", "t", "type", "speed_mps", "apex_m", "net_clearance_m", "landing": [x, y] | null, "p"}]
#  "rallies": [{"id", "t_start", "t_end", "server_id", "receiver_id", "winner_team", "end_reason", "why": str, "score_before", "score_after", "n_shots"}]}
# mark: "o" observed (players: a detection; ball: source det), "i" interpolated (players.interpolated; ball: interp),
#       "p" predicted (ball: source fit — on the fitted flight, not seen). Rounding: metres 0.01, pixels 0.1, seconds 0.001, p 0.01.
# why: the term that decided it (a rally's end: never empty). p null: the table has no posterior (a rally's end).
# outputs.json gains "game_state": "run/game_state.json", "source": "source.mp4", "package": null | "package.zip";
#   "film", "clips", "share" are null until `pba package DIR` (status.json: "package": {"state": none|running|done|failed, "progress"})
# clips/index.json (v2.30): "video" is the one film; a clip's "file" / "overlay" are null when the rally is a time range of it

# The page (R2 WP3–WP5): report.html plays the film and draws the state; from file:// and from the app; no network
# window.pba = {ready: Promise, marks(frame) -> [{kind: "player" | "ball", id: str | null, u, v, mark}]   source pixels of that frame
#               world(frame) -> {players: {id: [x, y]}, ball: [x, y, z] | null}                             metres
#               events(t0, t1) -> [event]   honours the switch; setTrusted(bool); openReplay(rally_id)}
# DOM: #mark-legend with [data-mark="o" | "p" | "i"] (Vietnamese labels); button#trusted-only[aria-pressed] (true at load:
#   events with p < trust_p hidden, p null kept); #replay with a <canvas> (2-D always; 3-D with WebGL, three.js a local file loaded on open)

# The registry (R2 WP8): models/registry.json {"version": 1, "models": [{"file": "models/…" (MANIFEST.json's keys), "sha256",
#   "role": court | objects | persons | pose | ball, "input": [w, h] | [imgsz], "precision": fp32 | fp16, "licence", "source"}]}
# The app (R2 WP6, WP9): config app.link_hours (72), app.workers (1 | auto); a job's private link, its window, deletion; the queue
```
