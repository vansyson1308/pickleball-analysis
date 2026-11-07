# Pickleball Performance Analytics — Product & Technical Spec (v1.0)

Owner: Anh Sơn (internal tool). QC: Claude (Cowork session). Builder: Claude Code.
Status of milestones: `docs/STATUS.md`. Acceptance criteria: `docs/ACCEPTANCE.md`. Domain: `docs/domain/*.md`.

## 1. Goal and scope

Turn match/training video recorded by the club's **own fixed camera(s)** into reliable, coach-usable data for
**high-performance doubles players**: per-shot table, per-rally table, score, positioning KPIs, technique
keyframes with skeleton, and a Vietnamese HTML report + multi-match trends.

Priorities (decided by owner, 2026-11-07):
1. Input: fixed, elevated camera behind a baseline at the club court (PB-Vision-style). **Primary.**
2. Format: **doubles** first; singles must not crash (2-player mode) but is second priority.
3. YouTube / broadcast video (moving camera, cuts, replays): **low priority**, later milestone, must not shape the core design.
4. Internal use only (Ultralytics AGPL models are acceptable; nothing is distributed).

Non-goals v1: live/real-time coaching, line-judge-grade calls, multi-court, cloud service, mobile app.

## 2. Architecture

```
video ──► reader ──► detectors (court kps, persons, ball/paddle) ──► FrameDetections stream
                                                        │  (this is the TEST SEAM: simulator produces the same stream)
                                                        ▼
            calib (Camera from court kps, static-camera lock)
                                                        ▼
  tracking: PlayerTracker (4 IDs) · BallTracker (2-D track + gaps) ──► ball3d (physics fit per segment)
                                                        ▼
  events: hits · bounces · net crossings ──► rallies ──► shots (+type) ──► rules (two-bounce, NVZ, in/out) ──► score
                                                        ▼
  pose (on demand around hits) ──► technique checks ──► keyframes
                                                        ▼
  metrics (KPIs) ──► MatchData (parquet/json) ──► report.html · annotated.mp4 · trends
```

Rules:
- **Headless core.** `pickleball_analysis/` core must not import tkinter/customtkinter. GUI (existing `gui/`) becomes an optional thin client.
- One CLI: `pba` (entry point). Subcommands in §8.
- All internal units SI (m, s, m/s). Display layer may show km/h and ft.
- Every stage is a pure-ish function over tables so it can be tested from synthetic data.
- Config: `config/default.yaml` (all thresholds named in this spec live there; code must not hard-code them).

## 3. Coordinate systems

World frame (metres), right-handed, **camera end = near end**:
- Origin at the near-left outer corner of the court as seen from the main camera.
- X across the court (0 → 6.096, left → right as seen from camera), Y along the court (0 = near baseline outer edge → 13.4112 = far baseline outer edge), Z up (0 = ground).
- Net plane Y = 6.7056. NVZ lines at Y = 4.572 (near) and Y = 8.8392 (far). Centerline X = 3.048.
- Image frame: pixels (u right, v down), origin top-left.

14 court keypoints (order fixed by the existing pose model, `constants.COURT_KEYPOINT_NAMES`). The existing model's names use
"top" = far end and "bottom" = near end. World coordinates (X, Y, Z):

| idx | name | X | Y | Z |
|---|---|---|---|---|
| 0 | outer_tl (far-left) | 0 | 13.4112 | 0 |
| 1 | outer_tr (far-right) | 6.096 | 13.4112 | 0 |
| 2 | outer_br (near-right) | 6.096 | 0 | 0 |
| 3 | outer_bl (near-left) | 0 | 0 | 0 |
| 4 | nvz_left_top | 0 | 8.8392 | 0 |
| 5 | nvz_right_top | 6.096 | 8.8392 | 0 |
| 6 | nvz_left_bottom | 0 | 4.572 | 0 |
| 7 | nvz_right_bottom | 6.096 | 4.572 | 0 |
| 8 | center_top | 3.048 | 13.4112 | 0 |
| 9 | center_top_nvz | 3.048 | 8.8392 | 0 |
| 10 | center_bottom_nvz | 3.048 | 4.572 | 0 |
| 11 | center_bottom | 3.048 | 0 | 0 |
| 12 | net_left (ground, sideline) | 0 | 6.7056 | 0 |
| 13 | net_right (ground, sideline) | 6.096 | 6.7056 | 0 |

Verify on real frames during M1 that kps 12/13 are the ground points under the net at the sidelines (preview suggests yes). If the
model's left/right are mirrored relative to the camera, calib must detect it (homography with negative determinant / reprojection test) and fix the mapping.

Zones (distance from net, |Y − 6.7056|): NVZ ≤ 2.1336; **transition** 2.1336–5.0; **back** > 5.0. "At the line" = feet within
`kitchen.at_line_max_m` (default 0.6) behind the NVZ line and not inside NVZ.

## 4. Data contracts

### 4.1 Test seam: `FrameDetections`
```python
@dataclass
class Box:  # pixel coords
    x1: float; y1: float; x2: float; y2: float; conf: float
@dataclass
class FrameDetections:
    frame: int                 # 0-based frame index in source video
    t: float                   # seconds = frame / fps
    court_kps: np.ndarray | None   # (14, 3) u, v, conf  — may be None on frames where court model not run
    persons: list[Box]
    balls: list[Box]
    paddles: list[Box]
    pose: dict[int, np.ndarray] | None = None  # optional: person index -> (17,3) COCO keypoints
    appearance: list[np.ndarray | None] | None = None  # optional, aligned with persons: re-ID descriptor per box
```
`appearance[i]` is what `pickleball_analysis.track.appearance.person_descriptor(image_bgr, box)` returns for `persons[i]`
(HSV colour histograms of torso / legs crops, compared with the Hellinger distance); `None` where the box overlaps another
person too much to be trusted, or when the caller has no image.
Public entry for everything downstream of detection:
```python
def analyze_detections(stream: Iterable[FrameDetections], fps: float, image_size: tuple[int, int],
                       config: Config | dict | None = None, match_meta: MatchMeta | None = None,
                       camera: Camera | None = None) -> MatchData
```
`MatchData` holds the tables below as pandas DataFrames plus `camera`, `metrics: dict`, `meta`. `config` may be a partial
dict override of `config/default.yaml`; `camera` = a known calibration (manual `calib.json`), else calibrated from `court_kps`.
`analyze_video(path, out_dir, config)` = reader + detectors + `analyze_detections` + writers.

### 4.2 Output tables (written as Parquet + CSV into `out_dir/`)
`players` — frame, t, player_id (`A1`,`A2`,`B1`,`B2`; substitutes `A3`, `A4`, … / `B3`, … — §5.4), team (`A`/`B`), u, v
  (foot px), x, y (m), speed (m/s, smoothed), conf, interpolated(bool)
`ball` — frame, t, u, v, conf, source (`det`/`interp`/`fit`), x, y, z (m, NaN when no 3-D estimate), segment_id
`events` — event_id, type (`hit`,`bounce`,`net_cross`,`serve`,`rally_end`), frame, t, player_id (hits), x, y, z, conf, attrs(json)
`shots` — shot_id, rally_id, idx (1 = serve, 2 = return, 3 = third …), player_id, team, frame, t, contact_x, contact_y,
  contact_z, is_volley, shot_type, landing_x, landing_y, landing_zone, speed_out (m/s), apex_z, net_clearance (m),
  outcome (`in_play`,`winner`,`error_net`,`error_out`,`error_double_bounce`,`fault_two_bounce`,`fault_nvz`,`unknown`),
  confidence
`rallies` — rally_id, t_start, t_end, server_id, receiver_id, n_shots, winner_team, end_reason, score_before, score_after,
  parity_ok (bool|None)
`pose` — frame, player_id, kp (17×3 flattened), source
`technique` — shot_id, player_id, check, value, unit, verdict (`ok`/`flag`/`uncertain`), keyframe_path
`metrics.json` — schema in §7, validated by `schemas/metrics.schema.json`.

Event semantics:
- `hit`: frame of paddle–ball contact, attributed to one player_id.
- `bounce`: ball–ground contact; x, y from ground projection at that frame (valid because z = 0).
- Ball x, y, z between events come from the physics fit, **never** from projecting the airborne ball through the ground homography
  (this is upstream bug #1).

## 5. Components

### 5.1 Model loading & safety
- `models/*.pt` are pickles. Before any load, `safety.verify_checkpoint(path)` statically scans pickle GLOBAL/STACK_GLOBAL refs and
  refuses anything outside an allowlist (torch.*, torch.nn.modules.*, ultralytics.nn.*, collections.OrderedDict, builtins.set, …).
  Refusal raises `UnsafeModelError`. Downloaded pretrained weights (COCO person/pose) go through the same gate.
- Device: `auto` → cuda:0 if available else cpu; FP16 only on cuda.

### 5.2 Detectors
- Court: existing `court_best.pt` (YOLO26m-pose, 14 kps). For a fixed camera run it on a sample of frames (default every 2 s for the
  first 20 s, then every 30 s as drift check) — not every frame.
- Persons: COCO-pretrained person detector (default `yolo26s.pt` or best available Ultralytics COCO detect weights; configurable).
  Upstream object model recall is 0.59 — keep it only for ball and paddle.
- Ball & paddle: existing `ball,person,paddle.pt` at imgsz ≥ 1280 (configurable), plus optional tiling for 4K. A dedicated
  temporal ball model (TrackNet-style) is M3b, blocked on labelled data.

### 5.3 Calibration (`calib`)
- `calibrate(kps_px (N,14,3), image_size) -> Camera` — robust over N frames (median of per-frame estimates / joint optimisation).
- Camera = intrinsics K (fx = fy, principal point at image centre unless refined; optional k1 radial), extrinsics R, t.
  Focal from the planar homography (Zhang single-view closed form), then `solvePnP` + LM refine over all confident kps.
- API: `project(xyz) -> uv`, `ground_to_image(xy)`, `image_to_ground(uv) -> xy`, `ray(uv)`, `reprojection_error`.
- Static-camera lock: if mean kp motion < threshold, lock; drift check re-calibrates when reprojection error of fresh kps > threshold.

### 5.4 Player tracking (doubles)
- Candidate filter: a person is a player candidate only if its foot point (bottom-centre of box) maps inside the court expanded by
  `players.margin_back_m` (3.5) behind baselines and `players.margin_side_m` (1.8) beyond sidelines. Never clip outside points onto
  the court (upstream bug #2). A box cut by the image border gets a foot point only where its depth is constrained (head height /
  3-D camera); otherwise it may continue a track but never start one.
- **Persons and players.** Every tracked person has a continuous identity for as long as he is followed (across occlusions, breaks
  and end changes, by motion and appearance). A person is a *player* while he plays: judged from his own behaviour — time in the
  court, movement in the court and just behind/beside it during rallies — never because a slot happens to be free. *Just behind/beside* = up to 1.2 m behind a baseline or 0.15 m beyond a sideline, judged with the foot-point noise (QC 2026-11-07); outside rallies only being in the court counts, and a stint carries a player through dead balls. A person standing on a line is in the court. Coaches,
  ball-pickers, spectators, the referee, people on adjacent courts are persons, not players, and never get a player_id while they
  do not play. A warm-up hitter who drills in the court is a player while he drills.
- **At most 2 players per side of the net in any frame** (1 in singles). Team = side at the reference frame (first rally start with
  all four present, else the first such frame); identity persists across side switches within a game (stacking, poaching,
  switches) and across end changes between games (re-ID by appearance + continuity).
- **Player ids.** The match's main players get `A1`/`A2`/`B1`/`B2`: the four persons with the most total playing time (two of
  them on each side whenever all four play). Teams are fixed at the reference frame = the first rally start where these four
  all play (team A = near end there;
  `X1` = the right-hand court from that team's view facing the net). Anyone else who plays at some time — a warm-up hitter
  before the match, a substitute, a player rotating in — gets the next free number of the team on whose side he plays
  (`A3`, `A4`, …, in order of first play; after an end change the near side is team B's). Without any appearance evidence a
  re-entry after a long blind gap may get a new id; it is then reported in `tracking.warnings` ("possible returning player"). A player who leaves and comes back (drink break, ball fetch, rotation)
  keeps his id. Two people never share an id; one person never has two. At most 2 player ids per team in any frame.
- **Physical consistency (hard):** an id's consecutive rows never imply a speed above `players.max_speed_mps` (beyond foot-point
  noise); an id is never in two places at once; no later event deletes or reassigns rows already explained by continuous tracking
  of that person.
- Uncertain identity decisions (a re-link after a long gap without appearance on both sides) are kept and reported in
  `metrics.json › tracking.warnings` (`player_id`, `frame_start`, `frame_end`, `reason`).
- Motion model: constant-velocity Kalman in world metres, Hungarian assignment, gating by max speed `players.max_speed_mps` (8.0).
- Output smoothed positions (RTS smoother or Savitzky–Golay) for speed/distance; distance = sum of smoothed step lengths.
- Singles mode: 1 per side.
- Implementation design: `docs/prompts/M2_identity.md`.

### 5.5 Ball tracking & 3-D
- 2-D tracker over detections: candidate gating by plausible pixel speed, track scoring, short-gap interpolation (`ball.max_gap_frames`).
- Segment the 2-D track at hits and bounces. For each segment fit a ballistic model with quadratic drag
  (g = 9.81, drag coefficient `ball.drag_k` in 1/m) to the 2-D observations via the Camera, with constraints:
  bounce endpoints z = 0 (position from ground projection), hit endpoints near the hitter (contact height prior 0.2–2.6 m).
- Outputs per segment: 3-D samples, launch speed, apex z, net-crossing height (z at Y = 6.7056 minus net height at that X) = net_clearance,
  landing point.
- Ball speed is reported only from the 3-D fit.

### 5.6 Events
- Bounce: from the 2-D track (vertical image-velocity discontinuity + speed loss) confirmed by physics (fit residual drops when splitting).
- Hit: ball direction change along the court Y axis (or sharp change of 3-D velocity) within `hits.max_player_dist_m` of a player
  (paddle box / wrist if available). Attribute to the nearest player on the correct side of the net.
- Net cross: sign change of (Y − 6.7056).

### 5.7 Rallies, shots, rules, score
- Rally start = serve: first hit after a dead-ball period (≥ `rally.min_dead_s`) whose hitter is behind the baseline inside a serving
  area. Rally end = ball dead (double bounce, out landing, net/no cross, lost > `rally.lost_ball_s`), set end_reason accordingly.
- Shot index within rally; serve legality and two-bounce checks: shot 2 must be after a bounce on receiver side, shot 3 after a bounce on
  server side → else `fault_two_bounce`.
- NVZ volley check: on a volley hit, hitter's feet (pose ankles if available, else foot point) inside NVZ → `fault_nvz` if clearly inside
  (> `rules.nvz_clear_margin_m`), else `uncertain`.
- In/out at bounce: distance to nearest relevant line vs ball radius + position uncertainty → `in`/`out`/`uncertain`.
- `ScoreEngine` (pure, no CV): side-out doubles (0-0-2 start, server 1/2, side out, side switching), rally scoring option, singles,
  game to N win by 2, end-change triggers, `parity_check(team_score, starting_server_side)`. Rally winner derived from rally end reason
  and which side committed the fault.
- Shot type classifier (rules first, thresholds in config, ML later): `serve`, `return`, `drive`, `drop`, `dink`, `lob`, `overhead`,
  `volley` flag orthogonal (`is_volley`), `reset`, `speedup`. Definitions from `COACHING_DIGEST.md §1`, numeric defaults:
  - dink: contact within 1.0 m of own NVZ line (either side of it), landing in opponent NVZ, speed_out < 8 m/s
  - drop: contact > 1.5 m behind own NVZ line, landing in opponent NVZ or within 1.0 m beyond, apex_z < 2.5 m, speed_out < 12 m/s
  - drive: speed_out ≥ 12 m/s and apex_z < 2.2 m
  - lob: apex_z ≥ 3.0 m
  - overhead: contact_z ≥ 2.0 m and descending launch
  - reset: soft (speed_out < 8 m/s) shot landing in NVZ while the incoming shot was fast (≥ 10 m/s) or contact_z < 0.5 m in transition/back
  - speedup: during a dink exchange (previous ≥ 2 shots dinks), speed_out ≥ 10 m/s
  - pop-up (outcome attr): soft shot with net_clearance ≥ 0.6 m landing outside NVZ

### 5.8 Pose & technique
- Pose model: Ultralytics COCO-17 pose (internal use) run top-down on player crops only in windows around hits
  (`pose.window_s` before/after) and at opponent-contact frames. Map persons ↔ player_id via box IoU.
- Checks (§3 of COACHING_DIGEST): ready_position (paddle/wrist height, knee angle), set_at_opponent_contact (speed), early_prep
  (prep_lead_ms), contact_in_front, knee_vs_waist_bend, stationary_at_contact, backpedal, serve_legality (FAULT/UNCERTAIN/OK).
- Keyframes: for each shot of the near-side players (far side best-effort): JPEG crop at contact with skeleton, joint angles, and a
  short caption in Vietnamese; saved under `keyframes/<shot_id>.jpg` and referenced from `technique`.

### 5.9 Metrics (KPIs) — see §7.
### 5.10 Report & trends
- `report.html`: self-contained (inline CSS/JS/images as base64 or relative `keyframes/`), works offline, Vietnamese labels.
  Sections: match summary & score progression; per-player cards; team positioning (kitchen arrival, split, partner distance);
  shot mix & outcomes; serve/return depth maps; error map; heatmaps; rally list with timestamps; technique keyframes & flags.
- `annotated.mp4`: original video with boxes, IDs, ball trail, court overlay, minimap, current score.
- `pba trends <match_dirs…>`: aggregates metrics across matches per player into `trends.html` + `trends.csv`.

## 6. Configuration
`config/default.yaml` — every threshold above with the key names used here. CLI `--config` overrides. Tests use defaults.

## 7. KPI definitions (metrics.json)
Per player (P), per team (T), per match (M). All rates also expose numerator & denominator.

Key layout (fixed — acceptance tests read these paths):
```json
{
  "schema_version": "1.0",
  "meta": {"video": "...", "fps": 30.0, "duration_s": 0.0, "mode": "doubles", "teams": {"A": ["A1","A2"], "B": ["B1","B2"]}},  // + substitutes, e.g. "A": ["A1","A2","A3"]
  "calibration": {"focal_px": 0.0, "reproj_err_px": 0.0, "locked": true},
  "match":   {"K7_dinks_per_rally": {"mean": 0.0, "n": 0}, "...": {}},
  "teams":   {"A": {"K4_line_first_rate": {"value": 0.0, "num": 0, "den": 0}, "...": {}}, "B": {}},
  "players": {"A1": {"K3_kitchen_arrival_s": {"mean": 0.0, "median": 0.0, "n": 0}, "...": {}}, "A2": {}, "B1": {}, "B2": {}},
  "score":   {"final": [11, 7], "games": [], "progression": []}
}
```
- Key = `K<n>_<name>` exactly as listed below.
- Distribution stats: `{"mean", "median", "n"}` (+ named extras, e.g. `pct_within_1_5m`).
- Rates: `{"value", "num", "den"}` with value = num/den (null when den = 0).
- Counts: `{"count": int}`; categorical mixes: `{"counts": {type: n}, "pct": {type: x}}`.
- Missing data → null values, never omitted keys.
- `players` has one entry per player_id that appears in the players table (substitutes included); `meta.teams` lists them in id
  order. Team KPIs are computed over all of a team's players.

Rally structure
- K1 serve_depth_m (P): distance from landing point to the far baseline for serves that land in; mean, median, % within 1.5 m.
- K2 return_depth_m (P): same for returns.
- K3 kitchen_arrival_s (P): receiving player: time from own team's return contact to first frame "at the line"; serving players:
  from own team's third-shot contact. NaN if never arrives before rally end.
- K4 line_first_rate (T): % rallies where both players of the team are at the line before both opponents.
- K5 third_shot_mix (T): counts & % drop/drive/lob for shot idx 3, and win rate of rallies by third-shot type.
- K6 transition_dwell_s (P): time in transition zone during rallies; and % of opponent contacts at which P is in transition.
- K7 dinks_per_rally (M,T); K8 speedup_count & speedup_win_rate (P); K9 reset_success_rate (P): resets followed by the rally continuing
  ≥ 2 more shots without the opponent winning on the next shot; K10 popup_rate (P): pop-ups / soft shots.
Errors
- K11 error counts by type (net, out, two-bounce, nvz) (P); K12 unforced_error_rate (P): errors on shots whose incoming
  speed < 10 m/s and hitter set (speed < 1 m/s) at contact; K13 winners (P); K14 net_clearance_m distribution (P) for soft shots and drives.
Movement & team
- K15 distance_m, K16 max_speed_mps, K17 avg_speed_in_rally_mps (P); K18 partner_distance_m (T) mean & % time 2–4 m;
  K19 split_rate (T): % opponent contacts where |ΔY between partners| > 2.5 m; K20 set_at_contact_rate (P): % opponent contacts with
  P speed < 0.5 m/s; K21 center_recovery_m (P): mean distance from centre of own half at opponent contact; heatmaps (P).
Technique
- K22 per check: % ok/flag/uncertain (P); K23 prep_lead_ms median (P).
Score
- K24 points won on serve / on return (T); side-outs; score progression list; parity violations.

## 8. CLI
```
pba analyze VIDEO --out DIR [--config cfg.yaml] [--device auto|cpu|0] [--singles] [--start S --end S] [--no-video]
pba reanalyze DIR               # re-run analysis from DIR/detections.jsonl.gz (no inference)
pba report DIR                  # (re)build report.html from DIR tables
pba trends DIR [DIR ...] --out DIR
pba qc DIR                      # runs sanity checks, writes qc.json (see docs/ACCEPTANCE.md §QC)
pba label VIDEO --out labels.json   # minimal labelling tool (hits/bounces/rally boundaries/ball points) — M3
pba gui                         # optional desktop GUI (existing customtkinter app)
```

## 9. Camera setup (club court)
See `docs/CAMERA_SETUP.md`.

## 10. Known upstream defects to fix (M0)
1. Airborne ball projected through ground homography → absurd speeds (494.7 ft/s in upstream preview).
2. Person points outside court clipped onto court → spectators/referees counted as players.
3. Only 2 players (top-most/bottom-most) → doubles broken; speeds/distances jump between people.
4. `rally_count = max(1, …)` → never exceeds 1.
5. `supervision` not in requirements → tracking silently off; with supervision ≥ 0.26 `sv.ByteTrack` removed → crash. Track IDs mapped by
   list index (wrong order).
6. Distance accumulates per-frame jitter (no smoothing).
7. Far/near not tied to identity; end changes not handled.
8. Default device "0" crashes on CPU-only machines.
9. "Interpolation" is extrapolation (gap × 0.5).
