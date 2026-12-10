# Pickleball Performance Analytics — Product & Technical Spec (v2.0, 2026-11-08)

Owner: Anh Sơn (internal tool). QC: Claude. Builder: Codex (`AGENTS.md`).
Status: `docs/CURRENT.md`. Owner decisions: `docs/DECISIONS.md` (they override this file where they differ).
Acceptance criteria: `docs/ACCEPTANCE.md`. Domain: `docs/domain/*.md`. v1.0 → v2.0 changes are marked **[v2]**.

## 1. Goal and scope

Turn match/training video recorded by the club's **own fixed camera** into reliable, coach-usable data for
**high-performance doubles players**: per-shot table, per-rally table, score, positioning KPIs, technique
keyframes with skeleton, rally clips, and a Vietnamese HTML report + multi-match trends. **[v2]** The purpose is
high-performance sport (DECISIONS D1): the coach uses the output to correct technique and tactics in detail, so
every number must be traceable to the clip it came from.

Priorities (owner, 2026-11-07, confirmed 2026-11-08):
1. Input: one fixed camera ~4 m high behind a baseline, framing only the analysed court (`docs/CAMERA_SETUP.md`). **Primary.**
2. Format: **doubles** first; singles must not crash (2-player mode). Training drills (D4) must work as well as matches.
3. YouTube / broadcast video (moving camera, cuts, replays): **low priority**, must not shape the core design.
4. Internal use only (Ultralytics AGPL models are acceptable; nothing is distributed).
5. **[v2] Semi-automatic by design (D2, D11):** the product proposes, a person confirms or corrects in a review step; every
   manual action must have an automatic proposal. Fully automatic output is the default when nobody reviews.

Non-goals v1: live/real-time coaching, line-judge-grade calls, multi-court, cloud service, mobile app.

## 2. Architecture

```
video ──► reader ──► detectors (court kps, persons, ball/paddle) ──► FrameDetections stream  (saved: detections.jsonl.gz)
                                                        │  (this is the TEST SEAM: simulator produces the same stream)
                                                        ▼
            calib (Camera from court kps, static-camera lock; or calib.json)
                                                        ▼
  tracking: tracklets ──► identity (roster-constrained, per rally) ──► players table   [v2 §5.4]
            BallTracker (2-D track + gaps) ──► ball3d (physics fit per segment)
                                                        ▼
  events: hits · bounces · net crossings ──► rallies ──► shots (+type) ──► rules (two-bounce, NVZ, in/out) ──► score
                                                        ▼
  pose (on demand around hits) ──► technique checks ──► keyframes
                                                        ▼
  metrics (KPIs) ──► MatchData (parquet/json) ──► report.html · clips/ · annotated.mp4 · trends
                                                        ▲
  review step [v2]: roster_proposal.json ──(person confirms)──► roster.json ; review/ ──(person corrects)──► corrections.json
                    `pba reanalyze DIR --roster roster.json --corrections corrections.json` (no inference re-run)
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
**[v2.13, 2026-11-26]** For the KPIs (K6, K11) "at the line" is not transition: **line** = NVZ or at the line (≤ 2.7336 m),
**transition** = 2.7336–5.0 m (inclusive of 5.0), **baseline** = > 5.0 m — of the feet for K6, of the contact point for K11.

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
**[v2]** Identity input (SPEC §5.4):
```python
@dataclass
class RosterEntry:
    player_id: str                       # "A1".."B2", substitutes "A3", …
    frame: int                           # frame where the person was tagged
    box: Box | None = None               # the tagged detection box in that frame (pixels)
    foot_uv: tuple[float, float] | None = None   # alternative to box: clicked foot point
    name: str | None = None
    handedness: Literal["right", "left"] | None = None
@dataclass
class Roster:
    entries: list[RosterEntry]
    first_server_team: Literal["A", "B"] | None = None
# MatchMeta gains:  roster: Roster | None = None
```
Public entry for everything downstream of detection:
```python
def analyze_detections(stream: Iterable[FrameDetections], fps: float, image_size: tuple[int, int],
                       config: Config | dict | None = None, match_meta: MatchMeta | None = None,
                       camera: Camera | None = None, corrections: list[dict] | None = None) -> MatchData
```
`MatchData` holds the tables below as pandas DataFrames plus `camera`, `metrics: dict`, `meta`. `config` may be a partial
dict override of `config/default.yaml`; `camera` = a known calibration (manual `calib.json`), else calibrated from `court_kps`;
`corrections` = the ops of §5.4 v2. `analyze_video(path, out_dir, config)` = reader + detectors + `analyze_detections` + writers.
The run is **deterministic**: the same stream, config, roster and corrections give byte-identical tables.

### 4.2 Output tables (written as Parquet + CSV into `out_dir/`)
`players` — frame, t, player_id (`A1`,`A2`,`B1`,`B2`; substitutes `A3`, `A4`, … / `B3`, … — §5.4), team (`A`/`B`), u, v
  (foot px), x, y (m), speed (m/s, smoothed), conf, interpolated(bool)
`ball` — frame, t, u, v, conf, source (`det`/`interp`/`fit`), x, y, z (m, NaN when no 3-D estimate), segment_id
`events` — event_id, type (`hit`,`bounce`,`net_cross`,`serve`,`rally_end`), frame, t, player_id (hits), x, y, z, conf, attrs(json)
`contacts` **[v2.9, M3 round 5]** — contact_id, frame, t, kind (`paddle`,`hand`,`floor`,`none`,`foreign`), player_id (nearest
  player in reach, or null), u, v, conf, event_id (the `events` row it became, or null), evidence(json) — every candidate of §5.6 v2.9
`shots` — shot_id, rally_id, idx (1 = serve, 2 = return, 3 = third …), player_id, team, frame, t, contact_x, contact_y,
  contact_z, is_volley, shot_type, landing_x, landing_y, landing_zone, speed_out (m/s), apex_z, net_clearance (m),
  outcome (`in_play`,`winner`,`error_net`,`error_out`,`error_double_bounce`,`fault_two_bounce`,`fault_nvz`,`unknown`),
  confidence; **[v2.13]** attack_height (`above` / `below` / null, §5.7 speedup), popup (bool / null for shots that are not soft),
  popup_converted (bool / null), receivers_at_line (bool on shot idx 3, else null)
`rallies` — rally_id, t_start, t_end, server_id, receiver_id, n_shots, winner_team, end_reason, score_before, score_after,
  parity_ok (bool|None), **[v2]** identity_conf (json: {player_id: conf}), review_flags (json list: `low_identity_conf`,
  `uncertain_line_call`, `score_mismatch`, `manual_correction`), clip_path
`pose` — frame, player_id, kp (17×3 flattened), source
`technique` — shot_id, player_id, check, value, unit, verdict (`ok`/`flag`/`uncertain`), keyframe_path; **[v2.16]** `band` (± on `value`, same unit, null where the check gives none)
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
- **Calibration is a confirmed input [v2.2, 2026-11-10] (DECISIONS D2/D11: every manual step has an automatic proposal, and the
  person confirms).** The automatic court model is the proposal; it is not trusted outside the views it was trained on (D-PUB:
  three corner-view videos, zero acceptable court fits, tables still written from a fallback homography). Rules:
  `metrics.calibration.status` = `locked` (automatic pinhole lock) | `manual` (camera from hand-clicked points) | `unlocked`
  (some acceptable fits, no lock — moving camera; tables carry the review flag) | `failed` (no manual camera and no sample with an
  acceptable court fit). On `failed` nothing that needs court coordinates is computed or written (no players, events, shots,
  rallies, roster proposal); detections are saved; the CLI says what to do and exits 3. A ground-homography fallback alone never
  counts as a calibration.
  Manual calibration (`calibrate_from_points`, `pba calibrate`, `pba reanalyze --points/--calib`, review page step "0. Sân") is
  done **once per camera mount** and reused (`pba analyze --calib`); with ≥ 8 points including one off the ground (a net-post
  top) the principal point is refined — needed for edited/cropped video.
  **[v2.3] A manual camera must explain the clicks (AC-1.7).** The D-PUB clips are cropped (principal point ≈ 200 px off-centre);
  7 good clicks gave a centred-principal-point camera with a 24 px mean residual, a "re-click" warning and tables with up to
  0.9 m (near) / 3 m (far) of position error. Rules: the solver frees what the data determine (principal point when the centred
  model does not fit and ≥ 2 off-ground points or ≥ 8 points are given); it never returns a camera whose mean residual exceeds
  `calib.manual_max_mean_px` (default 6 px) — it raises `CalibrationError` naming the worst point, and `pba reanalyze --points`
  exits non-zero without touching the tables; the review page and the CLI report the residual of the camera that will be used. The review page always shows the court lines projected
  from the calibration in use. A check that a reused calibration still matches the video (camera moved) is backlog B-1 and must
  exist before D-OWN acceptance.

### 5.4 Player tracking (doubles)
- Candidate filter: a person is a player candidate only if its foot point (bottom-centre of box) maps inside the court expanded by
  `players.margin_back_m` (3.5) behind baselines and `players.margin_side_m` (1.8) beyond sidelines. Never clip outside points onto
  the court (upstream bug #2). A box cut by the image border gets a foot point only where its depth is constrained (head height /
  3-D camera); otherwise it may continue a track but never start one.
- **[v2] Two modes, one pipeline.** Identity is solved in three steps: (1) *tracklets* — short, pure pieces of one person
  (frame-to-frame Kalman + Hungarian in metres, ended at any ambiguity; duplicates of one person merged here); (2) *identity* —
  tracklets are assigned to player ids **rally by rally** (the game resets every 10–20 s: at each rally start the four players are
  at known places, so an error never propagates past one rally); (3) *rows* — smoothed positions per id. Two modes:
  - **Roster mode (the club's workflow, DECISIONS D2).** A `Roster` (API_CONTRACT) names the players: one `RosterEntry` per player
    = `player_id` + the `frame` and `box` where a person tagged him (+ optional `name`, `handedness`). Semantics: *the person whose
    detection box in `frame` best overlaps `box` (IoU ≥ 0.3; else nearest foot point ≤ 0.5 m on the ground within ±5 frames) is
    `player_id` from that frame on, for the whole session* — across breaks, ball fetches and end changes, by continuity and
    appearance. Ids are used verbatim (no re-lettering by the team convention; team = the letter). Only roster ids appear in the
    output. An entry that matches no detection → `tracking.warnings` "roster entry unmatched" and is ignored. A substitute is a
    later entry with a new id (`A3`, …, D12). Anyone not in the roster is a non-player and never gets an id.
  - **Automatic mode (no roster).** The product builds the roster itself: the four persons with the most playing time, two per
    side at the *reference frame* = the first rally start where all four play (team A = near end there; `X1` = the right-hand court
    from that team's view facing the net). The result is written as `roster_proposal.json` (same schema as `roster.json`, plus a
    thumbnail per entry) so that one click in `pba review` turns it into the roster. Who is a *player* follows the behaviour rule
    below. Anyone else who plays later (substitute) gets the next free number of his team.
  - A person is a *player* while he plays: in the court, or up to 1.2 m behind a baseline / 0.15 m beyond a sideline during rallies
    (judged with foot-point noise); outside rallies only being in the court counts; a stint carries a player through dead balls;
    a person standing on a line is in the court. **[v2.3, 2026-11-11] This band only decides who is a player in the automatic
    proposal.** It is not a filter on the rows of an id.
  - **Rows [v2.3].** An id's rows are emitted wherever his assigned tracklets are inside the *tracking area* = the court plus 2.1 m
    beyond each sideline and 3.0 m behind each baseline (USA Pickleball's recommended total playing surface, 34 × 64 ft), plus short
    gaps ≤ 1 s, interpolated. A returner 2 m behind the baseline and a player chasing a wide ball keep their rows; a tagged player
    beyond the tracking area (bench, water) keeps his identity and has no rows there. Reason: on D-PUB the old rule (rows only inside
    the 1.2 m / 0.15 m band) removed 16–23 % of every player's time and left all four ids in only 60 % / 74 % of the frames in which
    the detector saw four people; with the tracking area 85 % / 92 %, identity labels unchanged (config experiment, QC 2026-11-11).
    Far-court positions from a low camera are noisy (≈ 0.1 m per pixel at the far baseline from 1.7 m): the noise must cost position
    accuracy (`conf`), not the row.
- **At most 2 players per side of the net in any frame** (1 in singles) and ≤ 2 player ids per team in any frame. Identity
  persists across side switches within a game (stacking, poaching) and across end changes between games (continuity +
  appearance + the known end change from the score or the review step).
- **Physical consistency (hard):** an id's consecutive rows never imply a speed above `players.max_speed_mps` (beyond foot-point
  noise); an id is never in two places at once; no later event deletes or reassigns rows already explained by continuous tracking
  of that person. Runtime self-check: `metrics.json › tracking.invariants` with counts of violations (must be 0).
- **[v2] Per-rally identity confidence.** For every rally and id: `confidence ∈ [0,1]` from the assignment margin (second-best
  cost / best cost), appearance agreement and coverage. Rallies with any id below `players.review_conf` (0.7) are listed first in
  `pba review`. Written to `rallies.identity_conf` (json) and `metrics.json › tracking.review_needed`.
- **[v2] Corrections.** `analyze_detections(..., corrections=[...])` applies, after tracking and before events/metrics, an ordered
  list of ops from `corrections.json` (written by `pba review`):
  - `{"op":"tag","player_id":"A1","frame":f,"box":[x1,y1,x2,y2]}` — a roster entry added later (re-anchor from `f`);
  - `{"op":"swap","ids":["A1","A2"],"t0":s,"t1":s}` — exchange two ids of one team inside [t0,t1);
  - `{"op":"unknown","player_id":"A1","t0":s,"t1":s}` — identity unknown: drop the id's rows inside [t0,t1) (KPIs use availability);
  - `{"op":"rally","rally_id":k,"t_start":s,"t_end":s,"winner_team":"A"}` and `{"op":"score","rally_id":k,"score_after":[a,b]}` (M4).
  Ops are exact: rows outside their windows are byte-identical to the uncorrected run (the pipeline is deterministic).
  **Order [v2.1, 2026-11-09]:** the list order is the order the person recorded the ops, not an evaluation order. The pipeline applies
  them by kind: all `tag` ops first (they are roster anchors; one identity pass with all of them, rows before the earliest tag frame
  unchanged), then `swap`/`unknown` in list order on the final rows, then `rally`/`score`. A later tag must never erase an earlier
  swap/unknown (R15b). `pba reanalyze` reports per op how many rows it added / removed / relabelled; a tag that matched no detection
  or changed no row is a `tracking.warnings` entry and is printed.
- Uncertain identity decisions (a re-link after a long gap without appearance on both sides) are kept and reported in
  `metrics.json › tracking.warnings` (`player_id`, `frame_start`, `frame_end`, `reason`).
- Motion model: constant-velocity Kalman in world metres, Hungarian assignment, gating by max speed `players.max_speed_mps` (8.0).
  Appearance: `track.appearance.person_descriptor` (HSV bands) compared on *local* blocks, never a chain mean; optional OSNet
  embedding (`players.reid_model`) when a GPU is present. Output smoothed positions (RTS smoother or Savitzky–Golay) for
  speed/distance; distance = sum of smoothed step lengths.
- **[v2] Complexity budget:** ≤ 25 identity/role keys under `players:` in `config/default.yaml`, every one in metres / seconds /
  sigmas; identity code (tracklets + assignment + ids + corrections) ≤ ~900 lines. The global min-cost path cover / joint Viterbi
  design of 2026-11-07 (`docs/design/M2_identity.md`, layers L2–L4) is **retired**: keep its L1 tracklets, cut-box foot points,
  local appearance blocks and invariants; delete `persons.py`, `roles.py`, `ids.py`, `applr.py`, `motion.py`, `linkprior.py`,
  `roster.py` and their config keys and tests.
- Singles mode: 1 per side.

### 5.5 Ball tracking & 3-D
- 2-D tracker over detections: candidate gating by plausible pixel speed, track scoring, short-gap interpolation (`ball.max_gap_frames`).
  **[v2.4, 2026-11-11] The `ball` table is the match ball and nothing else**: at most one row per frame; a row exists only where the
  match ball is (detected: `det`; bridged over a short gap: `interp`). Not the match ball, measured on D-PUB: a place where the
  detector fires persistently (a fixture: 56 % of all frames in one clip), a box far larger than a ball can be at that distance (a
  240 px graphic), the ball of another court, anything during frames that do not show the calibrated court (advertisement insert).
  Between rallies the table may be empty; an empty stretch is information for the rally stage, a wrong row is not.
  **[v2.5, 2026-11-12] Candidates.** `detections.jsonl.gz` keeps every ball box with confidence ≥ 0.03 (the detector offers the
  ball in 0.67–0.70 of QC's held-out frames at 0.25 and in 0.79–0.84 at 0.03); `ball.conf` is the confidence of a box that can stand
  on its own, fainter boxes only support a path. Counts that mean "the detector saw a ball" (`qc.min_ball_frame_frac`, the identity
  activity windows) keep using confident boxes. "Persistent place" is relative to the session: the same match must give the same
  rows inside a 15-minute and a 75-minute recording. A box is too large for a ball only where no ball could be that large (graphics
  measured at 240 px; the match ball 1.5 m from the lens at 55–80 px).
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
- **[v2.6, 2026-11-12] Contacts before the 3-D fit (M3 round 3).** The match ball's 2-D path breaks where something touched it.
  Every break is explained or left without an event: *hit* — the ball is within reach of a tracked player (his box, paddle box or
  wrist when available) and leaves with a different velocity; the hit carries that player's id; *bounce* — the image velocity
  turns upward away from any player; x, y = the ground projection of the contact pixel (z = 0); a break with neither is not an
  event. Frame of an event = the contact frame (± 1), found from the two paths around it, also when the detector missed the
  contact itself. No `ball` row is interpolated across a contact as a straight line. **Whose ball:** a path that no tracked player
  touches at either end is not the match ball — its rows are removed, whatever its length or confidence (another court's ball).
  Hit x, y, z stay NaN until the 3-D fit (round 4); `shots` is filled then.
- **[v2.7, 2026-11-13] Depth (M3 round 4).** In the image a ball far behind a player looks like a ball at his paddle; QC's
  audit of `4e4f85c` found 8 of 15 false hits on the ball of another court (20 % of the hits of `pirates-women` have a ball box
  less than half the size a ball has at the hitter's depth), and floor bounces at a player's feet typed `hit`. Every ball
  observation has a depth: its apparent size gives it coarsely, the flight between two contacts gives it exactly (§5.5: gravity,
  drag, end points on the ground or at a player). A contact is real only where the ball's depth agrees with the hitter's (hit) or
  with the ground under its pixel (bounce); a flight whose depth puts it outside the court volume is not the match ball. `ball`
  x, y, z and the `shots` row of each hit (contact point, speed_out, apex_z, net_clearance, landing) come from that fit and from
  nothing else.
- **[v2.8, 2026-11-16] What depth may decide (M3 round 4b).** Absence of a metric flight is not evidence against a contact:
  `e278744` withheld every contact without a "supported" flight and lost half of the real hits (QC: 14 of 30 verified hits
  kept; crossings of the net explained 0.33 / 0.43 / 0.16). Depth removes a contact only where it contradicts it — the ball
  measurably behind or in front of the hitter, the contact on the ground (a bounce), the flight outside the court volume (another
  court's ball). Where the fit cannot tell, the 2-D contact stands, its depth-dependent values (contact z, speed, apex,
  clearance) stay null and its `conf` says so. **A hit is a paddle contact:** a ball in the hand — released for a drop serve,
  tossed, caught — is not an event (QC's round-4 audit: 11 of 11 false hits).
- **[v2.9, 2026-11-16] Candidates and their evidence (M3 round 5).** Rounds 3, 4 and 4b traded precision for recall and back
  (hit precision on fresh audits .84/.61 → .71/.70 → .54/.50; crossings explained .80/.70 → .33/.43 → .84/.63) because one
  decision did two jobs: *is there a contact* and *what touched the ball*. They are separated. (1) **Candidates:** every break of
  the match ball's path within reach of a player is a contact candidate — this layer is judged on recall (AC-3.5b) and must not
  drop what it found in an earlier round without a stated reason. (2) **Typing:** each candidate is typed `paddle`, `hand`,
  `floor`, `none` (no change of velocity at the contact pixel) or `foreign` (another court's ball), from evidence stored in
  `events.attrs.evidence` (the ball's height above the hitter's feet and its speed in/out at the hitter's depth, the side of the
  next bounce, the depth checks of v2.7/v2.8, paddle box distance or null); only `paddle` is a `hit`, `floor` is a `bounce`, the
  rest are kept in `contacts.parquet` for review and labels, not in `events`. The stored paddle boxes are no evidence on D-PUB
  (a box within 40 px of the ball at 2 of 67 verified hits) and pose is not stored: a ball in the hand in dead time is therefore
  told apart by what the ball does and by the rally around it — the typing rules are fitted on human labels (AC-3.4/3.5), and
  until those exist only physically unambiguous types are applied (`floor`, `none`, `foreign`).
- **[v2.10, 2026-11-19, D20/D21] Typing by pose and by the rally, not by labels (M3 round 6).** The typing of v2.9 is no longer
  fitted on human labels. Two sources of evidence are added: (1) **pose** — COCO-17 keypoints (§5.8 model) of every player whose
  body is within reach of the ball, computed once per clip by `pba pose RUN --video VIDEO` into `pose.parquet` (a frozen input
  like the detections: the event code reads it, never recomputes it; a run without it behaves as round 5); per candidate the
  evidence adds the ball's distance from each wrist in forearm lengths and its offset beyond the wrist along the forearm (a paddle
  face is 0.25–0.5 m beyond the wrist, a ball in the hand is at it), the wrist speed, and the player whose wrist explains the
  contact; (2) **the rally decoder** — a sequence model over the candidates of the clip (Viterbi or equivalent; states at least
  `dead`, `serve`, `live` by side), whose transitions are the rules of USAP pickleball: a rally starts with a serve (a paddle
  contact behind the baseline after a ball in the hand or a drop), a paddle contact by side s is followed by a floor contact
  on side ¬s or a contact by side ¬s (volley), the two-bounce rule, no two consecutive contacts by one side, the rally ends with
  the ball dead (out, net, second bounce, lost); between rallies everything is `dead` (hand, at rest, rolling, dribbling) and
  emits no `hit` or `bounce`. Emissions are the stored evidence; the decoder's output is the typed `events`, `rallies.parquet`
  (start = serve contact, end = ball dead, `end_reason`) and a confidence per event. M4 adds shot types, faults and score on top.
  Accuracy on D-PUB is measured by QC's verification sampling (QC_PROTOCOL §3d), not by labels.
- **[v2.11, 2026-11-19] Dead time is decided by the serve and the players, not by the ball (M3 round 7).** Round 6 left most
  false events in dead time (dribbles, pickups, feeds, rolling balls: 18 of 30 in QC's sample). The decoder's rally start needs a
  serve formation from `players.parquet`: the hitter behind his baseline and nearly still in the second before the contact, the
  receiver in the diagonal service court; the rally's end is supported by the players' motion (walking, gathering) as well as
  the dead ball. Liveness from the ball uses its image speed in units of the nearest player's pixel height per second (depth-
  free; F-v2-36). The decoder may retype a candidate paddle ↔ floor from pose, ground point and rules, the 2-D type a prior.
- **[v2.12, 2026-11-20] One point, one rally: the match is segmented into points before contacts are typed (M3 round 8).**
  Round 7 halved dead-time events, but every contact-level rule that removed more also removed true play (Question 14). The
  analysis is offline, so it uses hindsight: serves are found first (formation from `players.parquet` + the server's paddle
  contact behind his baseline, or the formation's break when the contact is unseen — **[v2.13]** or the ball's first observed
  flight after the formation, never before the last contact candidate (M5 Answer 44), flagged `start_from_flight`; a clip start, jump cut or insert end may
  also open a point on edited footage). Between two consecutive serves there is exactly one rally; its end is one change point
  that best separates play (rules, ball liveness) from dead time (players' motion after the point, ball at rest or held). The
  decoder types contacts only inside [serve, end]; the server hits the serve and the receiver the return. Nothing between an end
  and the next serve is an event. Drills without serves (D4, `--no-score`): no segmentation, the decoder types the whole clip. Score overlays of edited
  videos are a QC referee only (`qc/probes/m3/pub_score.py`); the product never reads them.

### 5.7 Rallies, shots, rules, score
- Rally start = serve: first hit after a dead-ball period (≥ `rally.min_dead_s`) whose hitter is behind the baseline inside a serving
  area. **[v2]** A drop serve may bounce anywhere before it is hit (USAP 7.D.3–7.D.4): bounces before the serve contact are not
  rally events. Rally end = ball dead (double bounce, out landing, net/no cross, lost > `rally.lost_ball_s`), set end_reason
  accordingly; **[v2]** end reasons also include `replay` (hinder / disagreement / ball caught in the net, USAP 9.C, 9.B.3.b, 13.A.1:
  no point, no server change) and `stoppage` (players stop without a visible fault).
- Shot index within rally; two-bounce checks: shot 2 must be after a bounce on the receiver's end, shot 3 after a bounce on the
  server's end → else `fault_two_bounce` (USAP 10.A).
- NVZ volley check (USAP 11.A): on a volley hit, hitter's feet (pose ankles if available, else foot point) inside the NVZ **from
  contact until his momentum stops** (window `rules.nvz_momentum_s`, 0.7 s) → `fault_nvz` if clearly inside
  (> `rules.nvz_clear_margin_m`), else `uncertain`. The NVZ boundary is the **outer edge** of the line (3.A.2); the court keypoints
  mark the same edge, verify on real frames (M1) and record the offset in `calibration.json`.
- In/out at bounce (USAP 8.B–8.E): distance to the nearest relevant line (serve: NVZ line is out, other lines in) vs ball radius +
  position uncertainty → `in`/`out`/`uncertain`. **[v2]** `uncertain` scores as **in** (8.D: benefit of the doubt), is never a replay,
  and is flagged for review. A ball that hits an opponent before landing is a legal return, never out (10.C). A serve that hits the
  receiver before landing is a fault on the receiver (7.E.3–7.E.5).
- **[v2]** Net crossing: `net_cross` = the ball passes the plane Y = 6.7056 *between the posts*; a ball that bounces and returns over
  the net by itself (13.I.2) is not a hit, and a shot around the post (13.C) has no `net_clearance` (NaN, attr `atp=true`).
  Hit attribution never relies on "nearest player on the correct side" alone: the ball's direction change and the paddle/wrist
  position decide; the side rule is a prior.
- `ScoreEngine` (pure, no CV): side-out doubles (0-0-2 start, server 1/2, side out, side switching), rally scoring option, singles,
  game to N win by 2 (N and win-by configurable: 11/15/21, win-by-1 allowed, USAP 4.B/15.C), end-change triggers,
  `parity_check(team_score, starting_server_side)`, `replay()`. **[v2]** The first server after a side out is the player positioned on
  the **right** for his team's score (5.B.2) — a strong parity check. Rally winner derived from rally end reason and which side
  committed the fault; **[v2]** reconciled with the next serve (same server from the other box = point; partner serves = server 2;
  other team serves = side out) and the discrepancy flagged for review. `first_server_team` is auto-detected from the first serve
  (DECISIONS D7) unless given.
- Shot type classifier (rules first, thresholds in config, ML later): `serve`, `return`, `drive`, `drop`, `dink`, `lob`, `overhead`,
  `volley` flag orthogonal (`is_volley`), `reset`, `speedup`. Definitions from `COACHING_DIGEST.md §1`; numeric defaults are
  **project thresholds, not from the books** (digest §1 note):
  - dink: contact within 1.0 m of own NVZ line (either side of it), landing in opponent NVZ, speed_out < 8 m/s
  - drop: contact > 1.5 m behind own NVZ line, landing in opponent NVZ or within 1.0 m beyond, apex_z < 2.5 m, speed_out < 12 m/s
  - drive: speed_out ≥ 12 m/s and apex_z < 2.2 m
  - lob: apex_z ≥ 3.0 m
  - overhead: contact_z ≥ 2.0 m and descending launch
  - reset **[v2]** (Mark Price §4 only; AoP has no such shot): a soft shot (speed_out < 8 m/s) landing in the opponent NVZ hit from
    the transition/back zone **while under attack** = the incoming shot had speed ≥ 10 m/s or contact_z < 0.5 m
  - speedup: during a dink exchange (previous ≥ 2 shots dinks), speed_out ≥ 10 m/s; **[v2]** attr `attack_height` = incoming ball
    height at contact relative to the net (above/below) — the books judge the decision by height (AoP p.46, 89, 112, 118)
  - pop-up **[v2]** (outcome attr, AoP p.57, 87; MP p.17): a soft shot (speed_out < 10 m/s) whose height when it reaches the opponent
    is attackable — apex over the opponent's side ≥ `shots.popup_height_m` (1.1 m above ground) **wherever it lands**, including
    high dinks inside the NVZ; `popup_converted` = the opponent's next shot was a speedup/overhead/drive that won or forced an error.
  - **[v2]** every third shot carries `receivers_at_line` (both receivers within `kitchen.at_line_max_m` of their NVZ line at contact):
    the books rank drive first when the receivers are still back and drop first when they are at the line (AoP p.102–106).

### 5.8 Pose & technique
- **[2026-11-19, D21]** From M3 round 6 the pose runs once per clip for the contact evidence (`pba pose`, §5.6 v2.10); M6
  reuses `pose.parquet` and only adds what it needs beyond it.
- Pose model: Ultralytics COCO-17 pose (internal use) run top-down on player crops only in windows around hits
  (`pose.window_s` before/after) and at opponent-contact frames. Map persons ↔ player_id via box IoU.
- Checks (§3 of COACHING_DIGEST): ready_position (paddle/wrist height, knee angle), set_at_opponent_contact (speed + paddle up),
  early_prep (prep_lead_ms, groundstrokes only), contact_in_front (forehand: level with the front hip; backhand: ahead of it, AoP p.29),
  knee_vs_waist_bend, stationary_at_contact, backpedal, serve_legality (FAULT/UNCERTAIN/OK; FAULT only for clear placement / foot
  violations, 7.C rules carry "clearly" so the serve gets the benefit of the doubt), **[v2]** `stroke_side` (forehand/backhand from
  wrist vs body and `RosterEntry.handedness`, D8).
- **[v2] Camera-honest limits (D1 vs one camera at ~4 m behind the baseline):** near-side players (3–8 m from the camera, ≥ 350 px
  tall at 1080p) get all checks; far-side players (14–18 m, ~120–160 px) get only ready_position, set_at_contact, backpedal and
  stroke_side; every other far-side check returns `uncertain`. Knee/waist angles are reported with a ± band from keypoint confidence.
  A side camera at the net post (CAMERA_SETUP, optional second camera) lifts these limits; until then the report says so.
- **[v2.16, 2026-11-27] QC readings (M6 Answers 56–58, DECISIONS D29):**
  - **7.C.2 from one camera (Answer 56).** A point moved a distance d away from the camera at a fixed height reads d · tan θ
    higher on the vertical plane through the server's foot point (θ: the depression of the ray to the server's wrist). A
    legal paddle (head no higher than the wrist) pointing at the net therefore rises up to L · tan θ there (L: the wrist to
    the paddle's top, `technique.serve_paddle_len_m`). The paddle criterion is a FAULT only when the paddle's top rises above
    the wrist by more than L · tan θ plus the "clearly" margin; within that envelope the criterion is unseen: UNCERTAIN unless
    7.C.3 decides. From a steep camera (tan θ ≳ 1) 7.C.2 is never decidable; from the low public cameras it is.
  - **Physical range (QC's keyframe review, F-v2-65).** A reading outside what a body can show is `uncertain`, never `ok` or
    `flag`: contact_in_front beyond ± 1.6 m of the foot point (arm, paddle and lean); a knee below 80° or past the model's
    190°. Values outside the range are kept in `value` for the review.
  - **Per-player body (F-v2-65).** Body proportions the geometry needs (the shoulders' half-width in `facing_ratio`, the legs'
    keypoint ratios) come from the player's own frames where the legs are straight and the torso faces the net, not from a
    constant; a player without such frames gets `uncertain` knees.
  - **Config and code (Answer 57).** Thresholds that decide a verdict a coach reads are config (`technique:`, cap 13 keys: the eight of M6 round 1 and these five):
    the look-back for the incoming bounce, the recovery after the player's own contact, the drop-serve window, the knee band's
    two terms, and L. Estimation internals (smoothing windows, sample shares, model-validity bounds, the physical range) stay
    named module constants with their unit and source, as `detect/pose.py`'s MATCH_IOU.
  - **The band (Answer 57).** `technique.band` carries the ± of a knee reading (and of any value with one); the keyframe
    caption shows value ± band.
  - **K20 and the set check (Answer 58).** One quantity, one measurement: K20 is the share of opponent contacts with the
    player's foot speed below `metrics.set_max_speed_mps`, read from the set check's `value` (the measured foot point and
    ankles) where the technique has it, else from the tracker (a run without pose); the block gives `n_track` for the
    latter. The set check is that speed and the paddle up, so its `ok` count never exceeds K20's numerator and the
    difference is the paddle alone. The report names them "chân đứng yên" (K20) and "đứng yên, vợt sẵn sàng" (check).
- **[v2.17, 2026-11-27] QC readings (M6 Answers 59–61, DECISIONS D30):** a serve FAULT needs the server's paddle seen at
  the contact, for 7.C.3 as for 7.C.2; foot speeds beyond `qc.max_player_speed_mps` are outside the physical range; a
  value's band must cover its real error (a band from keypoint confidence alone does not), and a verdict needs the value
  clear of the threshold by its band; a caption shows "—" for a value outside the physical range (the table keeps it).
- **[v2.18, 2026-11-28] Depth read from height (M6 Answers 62–64, DECISIONS D31).** From one camera a body's depth is read as
  image height. At the depression θ of the ray to the point (tan θ = camera height above the point / ground distance), a height
  ambiguity δ reads as a depth error of δ / tan θ: the knee moving forward and the hips sitting back read alike, and the wrist's
  assumed height moves contact_in_front. A reading that needs depth from height is decided only where
  `tan θ ≥ technique.depth_tan_min` (0.4: 0.1 m of height ≤ 0.25 m of depth) at that point (the knee at 0.5 m for the knee
  checks, the wrist at the fitted contact height for contact_in_front); below it the verdict is `uncertain`, the value and band
  kept. A straight leg is not ambiguous (neither a bend nor the hips back shortens it), so a knee `flag` on a straight leg keeps
  its verdict at any θ. Applies to knee_vs_waist_bend's `ok`, ready_position's knee part when it would make the verdict `ok`,
  and contact_in_front both ways. On D-PUB's cameras tan θ at a near player's knee is 0.12–0.57 (median 0.18): these checks are
  mostly `uncertain` there, which is the camera-honest answer (a side or higher camera lifts it). QC's scenes carry the same
  truth (`qc/sim/technique_gt.DEPTH_TAN_MIN`). The `technique:` cap becomes 14 keys.
- Keyframes: for each shot of the near-side players (far side best-effort): JPEG crop at contact with skeleton, joint angles, and a
  short caption in Vietnamese; saved under `keyframes/<shot_id>.jpg` and referenced from `technique`. **[v2]** Every keyframe links
  to its rally clip (§5.10).

### 5.9 Metrics (KPIs) — see §7.
### 5.10 Report, clips, review & trends
- **[v2] Clips first.** `clips/<rally_id>.mp4` (re-encoded H.264, ±1 s padding; v2.20) for every rally, plus `clips/index.json`
  (rally_id, t_start, t_end, server, winner, shots, flags). Every number in the report that comes from rallies links to the clips
  behind it (e.g. "A1 third-shot errors: 4" → the 4 clips). Coaches coach with video (DECISIONS D6).
- `report.html`: self-contained (inline CSS/JS/images as base64 or relative `keyframes/`, `clips/`), works offline, Vietnamese labels.
  Sections in this order: **"3 điều cần sửa"** (the three largest deviations from the player's own rolling mean or from the MVP
  targets, each with evidence clips); match summary & score progression; per-player cards (MVP KPIs vs the player's rolling mean);
  team positioning (kitchen arrival, line first, split, partner distance); shot mix & outcomes incl. third shot by receivers'
  position; serve/return depth maps; error map by zone × type; pop-ups and speed-ups by height; heatmaps; rally list with timestamps
  and clip links; technique keyframes & flags; **data quality** (identity confidence per rally, manual corrections applied,
  uncertain calls) so the coach knows what to trust.
- **[v2] `pba review DIR`**: an offline page `review/index.html` (local files only) that shows (1) the roster frame with the proposed
  boxes → the person assigns A1/A2/B1/B2 (+ name, handedness) or confirms; (2) rallies sorted by identity confidence with one
  thumbnail strip each → swap / unknown / tag-with-box ops; (3) rally boundaries and winners → rally/score ops. Saving downloads
  `roster.json` / `corrections.json`; `pba reanalyze DIR --roster … --corrections …` applies them from the saved detections (no
  inference). Target: ≤ 2 minutes of manual work for a clean match (D11).
- **[v2.19, 2026-11-28] The report's contract (M7 round 2, DECISIONS D32; QC's `tests/acceptance/test_m7.py`).**
  - `write_report(out_dir, config=None)`; `<html lang="vi">`; each section a `<section id>` with one `<h2>`, in this order:
    `can-sua` "3 điều cần sửa", `tom-tat` "Tóm tắt trận đấu", `cau-thu` "Thẻ cầu thủ", `doi-hinh` "Vị trí đội hình",
    `cu-danh` "Cú đánh và kết quả", `giao-tra` "Giao bóng và trả giao bóng", `loi` "Bản đồ lỗi", `bong-bong-tang-toc`
    "Bóng bổng và tăng tốc", `ban-do-nhiet` "Bản đồ nhiệt", `pha-bong` "Danh sách pha bóng", `ky-thuat` "Kỹ thuật",
    `chat-luong` "Chất lượng dữ liệu". Offline: no external `src` / `href` / `url()` / `@import`, scripts inline; no
    horizontal scroll at 390 px or 1440 px.
  - **"3 điều cần sửa" (single match; a player's rolling mean replaces the target when `pba trends` gives ≥ 3 earlier matches,
    M7 round 3).** Config `report.targets`: per player KPI key, `{target, better: higher|lower, scale}`; `report.min_n`.
    For every player block and target KPI (config order) with a value (`value`, else `mean`) and n (`den`, else `n`)
    ≥ `min_n`: d = (target − v) / scale if higher is better, else (v − target) / scale; candidates d > 0; the three largest d,
    ties by the KPI's config order, then the player id. Each is an `<li class="fix" data-player data-kpi data-value
    data-target data-n data-d>` with the KPI's Vietnamese name, value, target, n, and links to the clips of the first
    `report.max_clips` (5) of that player's `rally_ids[kpi]` (SPEC v2.13), as `clips/<id>.mp4` when the index has them.
    The default targets are the builder's, each with its book citation (COACHING_DIGEST §2–3) in a config comment; QC
    reviews them and the coach (AC-7.5) owns them. Fewer than three candidates: show those and say why.
  - `pha-bong` and `chat-luong` hold one `<tr data-rally-id>` per rally; `chat-luong` shows each rally's flags and identity
    confidence, the manual corrections applied, and the share of `uncertain` technique verdicts.
  - **The score is an estimate (QC finding F-v2-68).** The decoded score disagrees with the broadcast's own scoreboard on most
    sampled D-PUB rallies (7 of 10 overlays QC checked; Daytona winner per point 21/41), and `score_mismatch` flags most
    rallies (45/60, 45/52, 30/35), so it cannot mark the trusted ones. The overlay's panel reads "Tỉ số (ước tính)", the
    report's score progression carries `id="score-note"` saying "ước tính" (rallies whose score the owner corrected with
    `score` ops read as corrected).
  - `rallies.clip_path` (SPEC §4.2) stays null: `clips/index.json` is the link (Answer 69).
- **[v2.19] Technique readings (M7 Answers 66–68).** A foot point read from a person box cut by the frame's edge is not
  measured (a check that needs it is `uncertain`); a ready_position knee reading deeper than `ready_knee_min_deg` is unseen
  below `depth_tan_min` like an `ok` one (hips back read as a bend; a too-straight reading stands); contact_in_front's
  tan θ is read on the wrist's own ray at the fitted contact height (the slope that turns a height error into depth).
- **[v2.20, 2026-11-28] Evidence, lines and layout (M7 round 2 verdict, DECISIONS D33, Answers 70–75; QC's round-3 tests in
  `tests/acceptance/test_m7.py`).**
  - **Clips (Answer 72).** The plain clip is re-encoded (H.264, yuv420p, +faststart, audio AAC), never stream-copied: the
    frames round((t_start − 1) · fps) and the round((t_end − t_start + 2) · fps) frames from it, clamped to the video.
  - **Evidence (Answer 74).** Each player block of metrics.json gets `evidence`: KPI key → a list of moments
    `{"rally_id", "t", "value"}` (t the video time in seconds; `value` for the distributions, else omitted). For the ten
    default-target KPIs: rates list the failing measurements in time order — K1_serve_in_rate his serves not in play (t the
    serve), K1_server_back_at_return_rate the returns at which he was not back (t the return), K8_speedup_win_rate his
    speedups that lost (t the speedup), K10_popup_rate his pop-ups (t the shot), K12_unforced_error_rate his unforced errors
    (t the shot), K20_set_at_contact_rate the opponents' contacts at which he was not set (t that contact);
    distributions list every measurement worst first (larger is worse) — K1_serve_depth_m (t the serve),
    K2_return_depth_m (t the return), K3_kitchen_arrival_s (never-arrived first, value null; t the contact K3 times from),
    K6_transition_dwell_s (one per rally; t the start of his longest stretch in transition, else the rally's start).
    Every moment's rally is in `rally_ids[kpi]`. Other KPIs may leave `evidence` out.
  - **"3 điều cần sửa" links the evidence.** An item links its KPI's first `report.max_clips` (5) evidence moments, in
    order, each as `clips/<rally_id>.mp4#t=<s>` (s = t − the clip's start, the index's t_start − padding_s, ≥ 0, one
    decimal) and names the moment (rally and time). The candidates and their order are unchanged (v2.19).
  - **A line reading within its error is not decided (Answer 70).** `popup` is True at or over `shots.popup_height_m` +
    `shots.popup_margin_m` (0.2 m) over the opponent's side, False under `popup_height_m` − `popup_margin_m` or never over
    his side, null between (`popup_converted` null with it); K10 counts the decided ones. The server is back at the return
    unless his feet stand more than `metrics.server_back_margin_m` (0.5 m) inside his baseline (QC saw Orlando B2 on his
    baseline, read 0.00–0.15 m inside, counted not back on 4 of 12 serves).
  - **K20's tracker fallback (Answer 73).** The tracker's speed is read only for a contact with no set row (a run without
    pose, a contact outside the technique's targets); a set row with no value, or one over `qc.max_player_speed_mps`,
    leaves the contact unseen, outside K20.
  - **The cut band (Answer 71).** `technique.edge_cut_frac` (0.013 of the height) replaces the constant BOTTOM_CUT; the
    side edges are not cut edges (a side-clipped box keeps its feet in frame, QC's low scene); the knee's window and the
    build read every frame whose ankles pass `pose.kp_conf`, as built.
  - **Trends (AC-7.3) and the rolling mean.** `write_trends(match_dirs, out_dir, config=None) -> Path` (`pba trends DIR ...
    --out DIR`) writes `trends.csv` — one row per match × player × `report.targets` KPI, matches in the order given,
    columns `match` (the dir's name), `player` (the roster name: the dir's `roster.json`, else `roster_proposal.json`;
    else the player id), `player_id`, `kpi`, `value` (`value`, else `mean`), `n` (`den`, else `n`) — and `trends.html`
    (offline, `lang="vi"`, each player's KPIs across the matches). `write_report(out_dir, config=None, history=None)`
    (`pba report DIR --history DIR ...`): for a player with a roster name and a target KPI that ≥ 3 of the history's dirs
    give under the same name with n ≥ `min_n`, the mean of those values replaces the target in v2.19's rule
    (`data-target` the mean, `data-basis="trend"`); otherwise the config's target. Ids without names are positions, not
    people: no history for them. In v2.19's rule d is rounded to 6 decimals before the d > 0 test.
  - **Layout.** No value is hidden in an inner horizontal scroll or clipped: at 1440 px in any section; at 390 px in
    `can-sua` and the player cards (each KPI's value, target and n visible without scrolling sideways; other tables may
    scroll inside at 390 px).
- **[v2.21, 2026-11-29] The coach's page, v1 (M7 round 4, the last of M7; DECISIONS D34; Answers 76–77; QC's tests in
  `tests/acceptance/test_m7.py`; look: `qc/design/report_v1_reference.html`).** What "good" means here, from what coaches
  ask of such pages and from display design: a coach preparing the next session reads the page in minutes, not an hour
  (Goudsmit et al. 2022, *Sensors*, PMC9737713: ≤ 20 min to prepare, overload and multi-screen browsing were the complaints,
  each measure judged against the athlete's own history); a few points at a time (two to three errors per feedback block
  in video-feedback studies); every number beside its comparison, grays plus one accent, overview first and detail on
  demand (Few, *Information Dashboard Design*; the bullet graph spec); coaches trust analysis they can check on video
  and want it simple (Callinan et al. 2023, rugby); supportive feedback beside corrective keeps motivation.
  - **Order (ids and titles of v2.19, plus one):** `can-sua` "3 điều cần sửa", **`diem-manh` "Điều đang làm tốt"**, then
    `tom-tat` … `chat-luong` as before. Before the first section, one line `#trust`: the rallies read clearly of all, the
    score an estimate, values under `min_n` shown "—".
  - **First screen.** The first fix is fully visible at 390 × 844 px and all three at 1440 × 900 px without scrolling.
    Each fix (`li.fix`, v2.19 / v2.20 attributes) shows: the player (name when the roster has one), the KPI in plain
    words, the value large, the target, the gap in the KPI's own unit ("dài hơn 1,1 s", "thiếu 41 điểm %", never
    "bậc"), n, an `svg.bullet`, and the moments as chips. The method note under the fixes is a closed `details.method`.
  - **Điều đang làm tốt.** `li.strength` with `data-player`, `data-kpi`, `data-value`, `data-target`, `data-n`, `data-d`:
    v2.19's d over the same blocks and targets (n ≥ `min_n`), candidates d < 0 (rounded to 6 decimals), the three most
    negative, ties by the KPI's config order then the player id. No video links needed.
  - **Player cards.** One `.card[data-player]` per player; one `tr[data-kpi]` per `report.targets` KPI in config order,
    `data-status` ok (meets the target) / gap (d > 0) / na (no value or n < `min_n`), a mark for it, the value, the target
    and n, an `svg.bullet` (value bar, target tick, two gray bands) on ok and gap rows, and the KPI's one-line definition
    as a `title`. No rally-link lists in the cards (the fixes and `pha-bong` carry the video).
  - **Detail on demand.** `doi-hinh`, `cu-danh`, `giao-tra`, `loi`, `bong-bong-tang-toc`, `ban-do-nhiet`, `pha-bong`,
    `ky-thuat`, `chat-luong` each wrap their body in a closed `<details>` whose `<summary>` holds the section's `<h2>` and
    a one-line hint; printing opens them all (`beforeprint`) and `@media print` lays the page out for A4.
  - **Colour and type.** Grays, one accent for "gap" (and green for "ok"), the two team colours; every visible text at
    WCAG 2.1 AA contrast (≥ 4.5 : 1, ≥ 3 : 1 for large text); system fonts with Vietnamese glyphs (offline).
  - **Trends page.** A value with n < `min_n` is drawn hollow and left out of the line; the target is a dashed line.
  - **K3 (Answer 76 → b).** K3's `rally_ids` and `evidence` are its arrivals (the KPI's n); the never-arrived rallies are
    `rally_ids["K3_kitchen_arrival_s_never"]` and `evidence["K3_kitchen_arrival_s_never"]` (t the contact K3 times from,
    value the seconds left in the rally after it, longest first). v2.20's "every moment's rally is in `rally_ids[kpi]`"
    holds for both keys.
  - **K6 (Answer 77 → b).** A row counts as transition only beyond `metrics.transition_margin_m` (0.5 m) of both edges of
    the transition zone: from 2.73 + 0.5 m to 5.0 − 0.5 m from the net (Answer 70's principle; K11's zones unchanged).
- **[v2.22, 2026-11-29] The customer run (after M7; DECISIONS D35, D36; QC's first full run of one D-PUB video from its raw
  file, `qc/audits/stage_run_daytona.json`).** What a customer gets for one video, in one command.
  - **D35's config.** `report.targets` drops K20 (out of the defaults until D-OWN measures it); K12's row carries
    `strength: false`. A target row with `strength: false` is never a strength (the fixes unchanged).
  - **Trust line (Answer 79 c).** `#trust` carries `data-total`, `data-clear` (rallies with none of `identity_doubt`,
    `inferred`, `calibration_unlocked`, `uncertain_line_call`) and `data-identity` (neither `identity_doubt` nor
    `low_identity_conf`) and says both numbers in words.
  - **One command.** `pba run VIDEO --out DIR [--config C] [--roster R] [--points P | --calib C] [--device D]`: analyze
    (detections) → `pose --technique` → reanalyze → keyframes → clips → the reel → report → qc, each stage timed into
    `DIR/run_summary.json` (`{"stages": {name: seconds}, "total_s", "video_s", "status"}`). When the court calibration
    does not lock, it stops after the detections with exit code 3 and one Vietnamese message naming the next command
    (`pba review DIR` → "Sân" → `pba run VIDEO --out DIR --points …`); run again, it reuses `detections.jsonl.gz` and every
    stage already done for the same inputs (no detection twice).
  - **The reel ("Xem cả trận đã phân tích").** `write_reel(out_dir) -> Path` writes `DIR/xem_ca_tran.mp4`: the rallies'
    overlay clips in rally order, joined without re-encoding, +faststart; and `DIR/xem_ca_tran.json` `{"chapters":
    [{"rally_id", "t"}]}`, t = the rally's start in the reel (the sum of the clips before it, from their own durations).
    The report shows `a#xem-ca-tran` (href `xem_ca_tran.mp4`, with the reel's length) before the first section, and each
    `pha-bong` row links `xem_ca_tran.mp4#t=<chapter t, one decimal>`.
  - **Overlay.** The score panel shows only a corrected score ("Tỉ số (đã sửa)"); an estimate stays in the report, not on
    the video (QC's run: the estimate disagrees with the broadcast's scoreboard in the same frame; winners right on 25 of
    41 points). The ball's trail joins only rows ≤ 3 frames apart and ≤ 150 px apart; a gap starts a new segment (QC saw
    straight lines drawn across the court through a track gap).
- **[v2.23, 2026-11-30] Video first (after M7, round 2; DECISIONS D37; QC research `qc/research/top_tier_2026-11.md` §4 items 1
  and 4).** The coach checks a fix by watching it, the player shares a rally; Answers 80–83.
  - **Unverified rows (Answer 80 b).** A `report.targets` row may carry `verified: false` (default true; any other value is
    refused, as `strength`). Such a row is never a fix and never a strength; its card row shows the value with
    `data-status="unverified"`, no `svg.bullet` and the words "chưa kiểm chứng"; `trends.csv` / `trends.html` keep it with
    the same label. Default config: K20 returns as `{target: 0.8, better: higher, scale: 0.2, verified: false}` (F-v2-72,
    D35: the coach sees the number and that it is not yet checked).
  - **Identity sure (Answer 81 b).** `data-identity` (and the "Người" column of "Chất lượng dữ liệu") also needs no `inferred`.
  - **The reel's audio (Answer 82 a).** The reel copies the clips' video, each clip read from its own time 0, and re-encodes
    the audio (AAC 128 kb/s) — no shift, overlap or hole (replaces v2.22's "joined without re-encoding").
  - **The trail (Answer 83 b).** `overlay.trail_max_gap_frames` (3) and `overlay.trail_max_jump_px` (150) in config, counted in
    processed frames: two rows join when at most `trail_max_gap_frames × video.frame_stride` source frames and
    `trail_max_jump_px` apart (`trail_joins(ball_uv, f, fps, max_gap_frames=3, max_jump_px=150.0, stride=1)`); a tracker
    `interp` row no physics fit replaced stays out (as built in `45d17d4`).
  - **"Xem lỗi" — guided review (`report/player.py`, ≤ 300 lines with its script).** Each `li.fix` gets `button.review`
    ("Xem lỗi", with its count of moments). The page carries `<script type="application/json" id="moments">`:
    `{"fixes": [{"player", "kpi", "moments": [{"rally_id", "clip", "s", "caption"}]}]}`, one entry per fix in page order,
    each moment the same clip and offset as the fix's link (`clip#t=s`, s to one decimal), caption = what the link says.
    The button opens `#review-player` (a `<dialog>`, `open` while shown) with one `<video>`: moment i plays from
    max(0, s − 1.5) to s + 1.5, that window twice, then moment i + 1; after the last it stops. Inside: `.caption`
    ("i / N · <caption>"), buttons previous / next / `button.slow` (0.5× ↔ 1×, kept across moments) / close; keys ←, →,
    space (pause / play), Esc (close). Offline (relative clip paths, no network), keyboard-reachable, hidden in print.
    Decision it changes: the coach confirms or rejects each fix in about a minute before the session.
  - **Vertical clips (`report/share.py`, ≤ 250 lines; `pba share DIR [--top N]`; `pba run` runs it after the reel, cached
    as the other stages).** `write_share(out_dir, top=None) -> list[Path]` writes `share/<rally_id>_9x16.mp4` (H.264
    yuv420p, 1080 × 1920, the clip's audio as AAC when it has one) for the `share.top` (5) rallies with an overlay clip and the most shots,
    ties by t_end − t_start rounded to 0.01 s (longer first), then the lower rally id; and `share/index.json`
    `{"clips": [{"rally_id", "file", "n_shots", "duration_s"}]}` in that order. Each is its overlay clip cropped to a 9:16
    window (crop width = clip height × 9 / 16, even) that follows the play: the target per clip frame is the ball's `u`
    (rows `det` or fitted, not `interp`; source pixels scaled to the clip) smoothed by a centred median over
    `share.smooth_s` (0.5 s), else the mean `u` of the players seen, else none; `follow_x(target_u, frame_w, crop_w,
    max_step)` gives the window's left edge (aim clamp(u − crop_w / 2, 0, frame_w − crop_w); each frame at most `max_step`
    toward the aim; a NaN target keeps the last finite one; before the first finite target the edge starts at its aim;
    no finite target: centred), max_step = `share.pan_px_per_s` (600, in 1920-wide pixels, scaled to the clip) / fps.
    Nothing is burned in beyond the overlay itself (no score, no claim). Decision it changes: none for the coach — it is
    what a player shares.
- **[v2.24, 2026-11-30] Version 1.0.0 — the app (after M7, round 3; DECISIONS D38).** A coach installs it once and
  analyses a match without a terminal; the engine is unchanged (its next round waits for the club's own footage, D-OWN).
  - **Answer 84 (b).** A fix whose KPI has no evidence moments links each rally's clip at the rally's start
    (`#t=` t_start − the clip's start, one decimal) and its moments equal those links.
  - **Answer 85 (b).** A share clip is drawn from the plain clip: the same window (`follow_x`), the overlay's marks
    (trail, rings, ids, landing marks) drawn by `overlay.Scene` without its minimap, and a "Pha N" panel inside the
    window (bottom left, never under the window's edge); nothing else burned in. The rallies are chosen among those with
    a plain clip (v2.23's order). `report/share.py` ≤ 320 lines.
  - **F-v2-74 (QC).** "Xem lỗi" plays a moment's overlay clip when the index has one (same span, same offset; the
    moment carries `"overlay"`, the clip path or null), so the coach sees who the player is; the dialog's `.title` names
    the fix ("A1 · <the fix's title as on its card>", the roster's name when there is one). Links stay on the plain clips.
  - **Progress.** `pba run` writes `run_progress.json` (atomic replace) at every stage start and end:
    `{"version", "status": "running" | "done" | "failed" | "needs_court", "stage", "index", "of", "done": [stages],
    "started": ISO time, "elapsed_s", "message"}`; exit 3 writes `needs_court`. While it runs on Windows it keeps the PC
    from sleeping (`SetThreadExecutionState`, released at the end, also on a failure); a no-op elsewhere.
  - **`pba doctor [--library DIR] [--json PATH]`** (`pickleball_analysis/doctor.py`, ≤ 150 lines) checks the machine and prints Vietnamese lines: Python, the package
    version, torch and the GPU (name, memory; a CPU-only machine is a warning, not an error), `nvidia-smi`'s temperature
    (≥ 85 °C a warning: a club PC needs cooling, D37), ffmpeg / ffprobe and an H.264 encoder, every model in
    `models/MANIFEST.json` (`{"models/…": sha256}`: every model a run loads, `models/pretrained/yolo26s.pt` included) present with its SHA-256, free disk at the library (< 20 GB a warning). The JSON:
    `{"version", "python", "torch", "cuda", "gpu", "gpu_temp_c", "ffmpeg", "ffprobe", "h264", "models": [{"path",
    "sha256", "ok"}], "disk_free_gb", "errors": [], "warnings": []}`; exit 0 exactly when `errors` is empty.
  - **`pba app [--library DIR] [--port N] [--no-browser]`** — a local web app (stdlib HTTP server in
    `pickleball_analysis/app/`, ≤ 700 lines with its page, script and style; `app:` keys `library`, `port`, `open_browser`).
    It serves only 127.0.0.1, refuses a request whose Host is not `127.0.0.1:<port>` or `localhost:<port>` and every
    request without the session's random token (query `t` on a page or file, header `X-PBA-Token` on the API) with 403,
    and never serves a path outside the library (403). The default library is `Documents/Pickleball/tran` in the user's
    home. Pages, in Vietnamese:
    1. **Thư viện trận** — one row per folder of the library with `run_summary.json` or `run_progress.json`: date,
       video, status, and buttons "Mở báo cáo" (`report.html`), "Xem cả trận" (`xem_ca_tran.mp4`), "Clip chia sẻ"
       (`share/`), "Mở thư mục" (the OS file browser), "Tiếp tục" on `needs_court` or `failed`.
    2. **Trận mới** — (1) the video: the OS file dialog on the PC, or a pasted path; (2) the court: one frame of the video
       (chosen by a slider), the coach clicks the named court points with the review page's court clicker
       (`report/court.js`), the app solves them (`calibrate_from_points`) and draws the court lines back on the frame with
       the mean / max error; "Dùng sân này" needs ≥ `court.min_kps` points and a mean error ≤ 8 px; (3) the players'
       names (optional, A1 … B2 — names can also be set after the run); (4) "Phân tích": `pba run VIDEO --out
       <library>/<id> --points <library>/<id>/points.json [--roster …]` in its own process (it goes on if the browser is
       closed; the id is `YYYY-MM-DD_<video stem>` with `-2`, `-3` … when taken).
    3. **Đang chạy** — the stage list from `run_progress.json` (done / running / waiting), the elapsed time, the
       estimate from the last finished run on this PC (`run_summary.json`, seconds per video second), and on `done` the
       buttons of the library row.
    API (JSON): `GET /api/matches` → `{"matches": [{"id", "video", "status", "started", "elapsed_s", "report",
    "film", "share": [paths]}]}` (paths relative to the library, null when absent); `GET /api/frame?video=&t=` →
    JPEG; `POST /api/court {"id", "video", "t", "image_size", "points"}` → saves `<id>/points.json` (the `pba run
    --points` format: `image_size`, `frame`, `points`) and returns `{"ok", "mean_px", "max_px", "n", "warnings"}`
    from `calibrate_from_points` (`ok` = n ≥ `court.min_kps` and mean ≤ 8 px; 400 with a Vietnamese `message` when it
    cannot solve); `POST /api/run {"id", "video", "roster"?}` → starts the run (a roster `{"A1": name, …}` saved as `<id>/roster.json`
    in the format `pba review` writes, passed as `--roster`), 409 if that id runs already; "Tiếp tục" posts it again;
    `POST /api/open {"id"}` → the match's folder in the OS file browser;
    `POST /api/pick-video` → the OS dialog's path or null; `GET /files/<path in the library>?t=` serves a match's
    files (HTML, videos with byte ranges, 206, so they seek). `make_app(library, port=0, token=None, runner=None) ->
    (server, url)` builds it without serving (url = `http://127.0.0.1:<port>/?t=<token>`); `runner(argv) ->
    process` defaults to `subprocess.Popen` of `[sys.executable, "-m", "pickleball_analysis.cli", *argv]`.
  - **Packaging.** Version `1.0.0` (`pyproject.toml`, `pickleball_analysis.__version__`, `pba --version` prints
    `pba 1.0.0`, `run_summary.json` and `run_progress.json` record it). `install.ps1` (Windows 10 / 11 x64, ≤ 200 lines,
    re-runnable as an update): `uv` from winget, else Astral's installer after asking; Python 3.10 in `.venv` of the
    install folder; torch CUDA 12.4 when `nvidia-smi` answers, else CPU; the models of the manifest it lacks, checked by SHA-256; the package from `requirements.lock` (pinned,
    torch excluded) and the checkout (not editable); ffmpeg from winget when missing; a desktop shortcut "Pickleball
    Analysis" → `pba app`; ends with `pba doctor`. `README.md` for the club (Vietnamese: install, film the court
    — `docs/CAMERA_SETUP.md`, analyse, read the page, share, update, uninstall), `docs/USER_GUIDE_VI.md`,
    `CHANGELOG.md` (1.0.0), the licences stated (the `ultralytics` library and its models are AGPL-3.0: internal use; distribution is the owner's
    decision). `.github/workflows/ci.yml` on pull requests to `main`: ruff, unit tests, `tests/acceptance/test_m7.py`
    and `test_app.py` (CPU torch, ffmpeg, Playwright's Chromium). `pba gui` stays as legacy, out of the README.
- **[v2.25, 2026-12-01] The report on the owner's design (after M7, round 4; DECISIONS D39).** The reference is the owner's
  prototype `qc/design/report_v2_prototype.pdf` (19 pages, 960 × 540 pt, WeasyPrint, Open Sans): the page looks like it on
  screen and prints like it. The content, its numbers, its evidence links, the player and every v2.19–v2.24 hook (ids,
  `li.fix` and its data, `#trust`, `.card[data-player]`, `tr[data-kpi][data-status]`, `svg.bullet`, `script#moments`,
  `a#xem-ca-tran`) stay; only the look and the order change. It replaces two of QC's v2.21 rules that the prototype
  contradicts: the fixes on the first screen and the detail sections in closed `<details>`.
  - **Order.** A cover (`header.cover`), then `tom-tat`, `can-sua`, `diem-manh`, `cau-thu` (with "Cách đo", the
    definitions, as its last part), `doi-hinh`, `cu-danh`, `giao-tra`, `loi`, `bong-bong-tang-toc`, `ban-do-nhiet`,
    `pha-bong`, `ky-thuat` (with "Khung hình kỹ thuật"), `chat-luong` — the prototype's pages; `#trust` is the first block
    of `tom-tat`, as page 2. Every section is visible
    on load (no closed `<details>`); "Cách chọn 3 điều này" is a card under the fixes, as page 3.
  - **Cover** (page 1): `h1` "Báo cáo rematch Pick" ("rematch" and "Báo cáo" in the title blue, "Pick" in the green),
    the subtitle "Báo cáo trận đấu pickleball" with a green rule, `.meta` "Video: <file> · Thời lượng: <m:ss> · đánh đôi ·
    Đội A: <names> — Đội B: <names>", `a#xem-ca-tran` ("Xem cả trận", when the film exists), an isometric court with a paddle and a ball drawn in inline SVG
    (`report/cover.svg`, the project's own drawing, no imagery of any video), and `nav.toc`: one link per section in
    order. On screen the cover is a band of at most 420 px at 1440 px wide; printed it is page 1.
  - **Design tokens** (`:root` custom properties, from the prototype's own fills): text `#172747`, muted `#526583`,
    page `#fbfdff`, card `#f4f7fe` with border `#dce6fa`, section titles `#1b3cbc` (the cover's `#1d42d0`), card titles
    `#2648b6`, table header `#e8effc` with text `#264798`, rows alternate `#f4f6fd`, track `#e1e9f7`; team A `#2346d8`
    (bars a gradient to `#5a7ff2`), team B `#007b9f` for marks and bars (gradient to `#3eb0d0`) and `#006d8c` for its
    text (AA on every tint); miss `#b42318`; good `#008001` (strength values, the title bar, "Pick"), good dot `#1c8443`,
    good tint `#edf6ed`; unknown `#c3ccdb`; fix cards top border `#3d67eb`, strength cards `#008001`; the page's foot a
    4 px gradient `#2349df` → `#008001`. Text keeps WCAG AA (≥ 4.5 : 1) everywhere.
  - **Type.** Open Sans 400 / 600 / 700 / 800 (OFL; Latin, Latin-Ext and Vietnamese subsets as WOFF2, inlined as base64:
    the page stays one offline file); Noto Sans Mono for code; fallback "Segoe UI", system-ui. Section titles 800,
    tight tracking, with a 5 px green bar on their left and a muted subtitle beside them (the prototype's "lên vạch bếp
    trước đối thủ, …"); eyebrows ("A1 · ĐỘI A") 700 upper case.
  - **Components, as the prototype.** Cards (radius 12 px, the card fill and border); the fix card (eyebrow, title,
    value 800 in the card title blue, target / gap in miss red / n, the bullet bar — black bar, red target mark, track —
    chips "pha N · m:ss", the caption "Video: …", and the "Xem lỗi" button, hidden in print); strength cards (good tint,
    value in green); the player cards 2 × 2 (status dot, label, bullet, value, target over n); horizontal bar charts by
    player / team in the team gradients with the value at the right (pages 2, 6, 10, 14, 17); the rally strip "Diễn
    biến" (`.strip`, one cell per rally in order, `data-winner` A / B / none, coloured A / B / unknown, `title` "Pha N"),
    the legend under it; tables (header fill, alternate rows, tabular numbers); court diagrams and heat maps in the card
    fill with the court lines in the text colour.
  - **Print** (`@media print`, Chromium's "Lưu dưới dạng PDF"): `@page { size: 960pt 540pt; margin: … }`, each section
    from a new page, long tables continuing on the next page under their repeated header, the running header "Báo cáo
    rematch Pick" left and the page number (two digits) right with its rule, the gradient foot on every page, links and
    buttons not printed, colours printed (`print-color-adjust: exact`). Page 1 is the cover.
  - **Files and budgets.** `report/report.css` (≤ 600 lines; `trends.html` uses it too), `report/cover.svg`,
    `report/fonts/` (the WOFF2 subsets and `OFL.txt`); `report/html.py` + `sections*.py` ≤ 1,000 lines; no new config key.
  - **The app** takes the same tokens and Open Sans (served from the package, not inlined) and its court step becomes one
    frame picker (the slider and "Dùng khung này"), the clicker and its loupe, the solved lines and "Dùng sân này" — no
    file box, no frame list or number, no review-page wording (F-v2-75); the path box is `input#video-path` with
    `button#video-open`; the library row: "Clip chia sẻ:" then the links "1" … "5".
    `app/` ≤ 800 lines.
  - **Answers 87–93.** 87: the page's names are saved as `<id>/names.json` (`{"A1": name, …}`), read by the report as a
    roster's names, never passed as `--roster`. 88: "Dùng sân này" needs mean ≤ `calib.manual_max_mean_px`. 89:
    `run_progress.json` carries `pid`. 90: `pba run`'s orchestration lives outside the tables' code digest. 92: `pba app`
    writes `<library>/app.log` (start, the url without its token, stop, every traceback; rotated at 1 MB); an error before
    serving keeps the console open ("Nhấn Enter để đóng"); a start that finds the app running prints it and waits 3 s. 93:
    the token cookie `pba_t_<port>` (HttpOnly, SameSite=Strict, Path=/) is accepted on pages and files, never on the API.
  - **Release 1.1.0** (`pyproject.toml`, `__version__`, `pba --version`, the top of `CHANGELOG.md`), by a pull request `v2` → `main`.
- **[v2.26, 2026-12-03] The print as the prototype; no token in an address (after M7, round 5; DECISIONS D40).** Release 1.1.1.
  - **Type (F-v2-76).** Printed, the report has the prototype's sizes (read from `qc/design/report_v2_prototype.pdf`,
    e.g. pymupdf's `get_text("dict")` or pypdf's text visitor): cover title 66 pt, its subtitle 18.8, section titles 24,
    the running header 8.2, table text 9.4, the player cards' rows 8.6 (regular); every other text as the prototype's
    page that holds it. Screen sizes stay as they are.
  - **Pages.** `diem-manh` prints on the fixes' page (no break before it) and "Cách chọn 3 điều này" follows the
    strengths, as page 3; the four player cards print on one page (rows on one line each: the label column as wide as the
    prototype's); "Cách đo" starts its page with a section-style title (the green bar); a table or card grid that
    continues on the next page repeats its section's title there (and the table its header), as pages 13, 16, 18–19.
    With 1.0.0's targets the Daytona report prints in 19 pages, as the prototype.
  - **Answer 96.** The app checks Host and the token first; a page or file asked with a valid `?t=` answers 303 to the
    same address without `t`, setting the cookie (v2.25); a wrong `t` is 403. The library's links and the page's own
    script never put `t` in an address; the page gets the token for its API calls without the address (e.g. in the
    page it serves to a request with the cookie); the API keeps `X-PBA-Token`, never the cookie.
- `annotated.mp4`: original video with boxes, IDs, ball trail, court overlay, minimap, current score (after clips; lowest priority).
- `pba trends <match_dirs…>`: aggregates metrics across matches per player into `trends.html` + `trends.csv`.

### 5.11 A customer's video in, the deliverable out (M8; DECISIONS D41; plan `qc/research/m8_upload_mobile_2026-12.md`)
- **[v2.27, 2026-12-04] Ingest, the job, the PDF; Answers 97–98 (M8 round 1).**
  - **`pba ingest SRC --out DIR`** (`pickleball_analysis/ingest.py`: `ingest(src, out_dir, config=None) -> dict`) writes
    `DIR/source.mp4` and `DIR/ingest.json` (returned), exit 0, or 3 when the verdict is `fail`. Probe with ffprobe:
    the **shown** size (a rotation tag of ±90° swaps width and height), the **nominal rate** — the standard rate (24000/1001,
    24, 25, 30000/1001, 30, 48, 50, 60000/1001, 60, 100, 120000/1001, 120, 240) nearest 1 / the median interval of the
    video packets' timestamps — `vfr` (more than 1 % of intervals off 1 / nominal by more than a quarter of it), `hdr`
    (transfer `smpte2084` or `arib-std-b67`, or more than 8 bits). The output rate is the nominal rate if ≤ 60, else the
    nominal divided by the smallest whole number that brings it to ≤ 60.
  - **Copy or re-encode.** A source that is H.264 `yuv420p`, not HDR, not VFR, untagged, long side ≤ 1920 and nominal
    ≤ 60 is **copied** (`reencoded: false`): the same video packets, remuxed with `+faststart`, audio copied (AAC) or
    re-encoded to AAC. Anything else is re-encoded once (`reencoded: true`): the rotation applied (no tag left), HDR
    tone-mapped to SDR (e.g. zscale + tonemap), long side scaled to 1920 (even sizes, aspect kept), constant rate at the
    output rate (frames duplicated or dropped on the timestamps), H.264 `yuv420p` tagged BT.709 (primaries, transfer,
    matrix), x264 `-preset veryfast -crf 18` or the GPU's encoder at equal quality, AAC, `+faststart`.
  - **`ingest.json`:** `version` 1; `src` {name, bytes, codec, width, height (shown), rotation, fps (nominal), vfr, hdr,
    duration_s}; `out` {path "source.mp4", codec, width, height, fps, frames (video packets), duration_s, reencoded};
    `checks` in this order, each {id, level ok | warn | fail | skip, value, limit, message — Vietnamese, what is wrong
    and how to film it, empty when ok / skip}; `verdict` the worst level (skip ignored); `seconds`. The checks
    (limits under `ingest:` in the config, ≤ 12 keys):
    `duration` fail < 3 s or > 4 h; `resolution` (the shown short side) fail < 360, warn < 720; `fps` (output) fail <
    24, warn < 30; `bitrate` (bits per pixel per frame of the source's video) warn < 0.03; `light` (mean luma of the
    samples, 0–255) warn < 60 or > 200; `court` on 8 frames of the output at (i + ½) / 8 of its length, `court_best.pt`
    with `calib.kp_conf`: a frame finds the court with ≥ 6 keypoints, ok ≥ 6 / 8, warn 3–5, fail ≤ 2 (the message names
    the court and `docs/CAMERA_SETUP.md`'s rule: behind the baseline, high, the whole court in view); `stable` the
    largest median shift of the keypoints common to a found frame and the first found frame, in % of the image's
    diagonal, ok ≤ 1, warn ≤ 3, fail above, skip with fewer than two found frames. A source that fails `duration` is not
    transcoded.
  - **`pba job DIR`** (`pickleball_analysis/job.py`: `run_job(job_dir, runner=None) -> dict`, exit 0 done, 2
    needs_court, 3 failed). `DIR/job.json`: {video, mode "auto" | "match" (`rally` comes with M8 round 6), names?
    {A1…B2}, court_points? (the `points.json` document the app writes), config?}. Steps: ingest into `DIR` (skipped
    when `DIR/ingest.json` exists with a verdict other than fail and `source.mp4` is there); court: `court_points` →
    `DIR/points.json`, else the court model and the M1 solver on the samples — accepted when its mean reprojection error
    is ≤ `calib.manual_max_mean_px`, written as `DIR/calib.json`; else state `needs_court` with `court_frame`
    (`DIR/court_frame.jpg`, the sample with the most keypoints) and the job stops (a later call with `court_points`
    resumes); `runner(["run", DIR/source.mp4, "--out", DIR/run, "--points" DIR/points.json | "--calib" DIR/calib.json,
    ("--config", …)])` (default: `pba run` in a child process), the names as `DIR/run/names.json` (the app's file);
    print `DIR/run/report.pdf`; `DIR/outputs.json` {report_html, report_pdf, film, clips (the index), share (list)}:
    paths relative to DIR, null when absent. `DIR/status.json` is rewritten atomically at every step: {state queued |
    ingesting | calibrating | needs_court | running | printing | done | failed, stage (the run's stage while running),
    progress 0–1 non-decreasing, message (Vietnamese), error null | {code input_rejected | run_failed | print_failed |
    internal, message (Vietnamese)}, court_frame?, updated (ISO time with offset)}; `run_job` returns it. A done job
    does nothing more; a failed one resumes at its failed step (the run's own cache does the rest).
  - **`pba print DIR`** (`pickleball_analysis/report/printpdf.py`: `print_report(run_dir, out=None) -> Path`): headless
    Chromium (Playwright; on Windows the installed Edge is acceptable) opens `report.html`, print media, CSS page size,
    backgrounds → `report.pdf`; SPEC v2.26's print rules hold on it. `pba run` itself is unchanged.
  - **Answer 97:** page 3's grid paints in its rows' order (`order` = the grid row), so the strengths' title follows the
    fix cards in the PDF's text, copy and screen readers.
  - **Answer 98:** the cookie carries `Max-Age=2592000`; a page or file refused for its token answers 403 with a short
    Vietnamese HTML page (no token): "Phiên làm việc đã hết. Mở lại Pickleball Analysis từ biểu tượng trên màn hình
    Desktop (hoặc địa chỉ trong cửa sổ của ứng dụng)."; the API keeps its JSON 403; the console line stays.
- **[v2.28, 2026-12-05] Ingest corrections (Answers 99–106) and the speed instrument (M8 round 2, DECISIONS D44).**
  - **Rate (99, 100):** the nominal rate is the standard rate nearest 1 / the mean of the intervals within 5 % of their
    median or 1.5 ticks of the time base; `vfr` when more than 1 % of the intervals are off 1 / nominal by more than the
    larger of 10 % of it and 1.5 ticks. **Interlace:** `src.interlaced` (a `field_order` other than progressive /
    unknown); an interlaced source is re-encoded with `bwdif` (one frame per frame) before the rate filter.
  - **Copy (106):** copied when the source is H.264, HEVC, AV1 or VP9, `yuv420p` 8-bit, not HDR, progressive, not VFR,
    untagged, long side ≤ 1920, nominal ≤ 60, **and the run's reader (OpenCV) decodes its first frame**; `out.codec` is
    then the source's. Everything else is re-encoded to H.264 as in v2.27.
  - **`stable` (103) reads the picture:** on the samples where the court is found (`court.kp_conf`, `court.min_kps`),
    grey, scaled to 640 px wide, OpenCV `phaseCorrelate` with a Hanning window for every pair; a pair is the same view
    when the response is ≥ 0.1 and the shift ≤ the warn limit (3 % of the diagonal). Reference: the sample with the most
    same-view partners (earliest on a tie); `value`: the largest shift among the reference's same-view samples (% of the
    diagonal, 2 decimals); `others`: the found samples not in the reference's view. **fail** when `others` ≥ 2, **warn**
    when `others` = 1 or `value` > the ok limit (1 %), **ok** otherwise, **skip** below two found samples. The message
    says which: the camera moved / was handheld, or the video is cut or edited.
  - **The job (105):** `court_points` are solved before the run (the solve `pba run --points` does); a refusal is
    `needs_court` with `court_frame.jpg` and the reason.
  - **The `ingest:` keys (102):** the checks' limits and the output's settings, ≤ 12.
  - **`pba bench VIDEO --out FILE [--start S] [--seconds N] [--config C]`** (`pickleball_analysis/bench.py`:
    `bench(video, start=None, seconds=60.0, config=None) -> dict`, outside every stage digest): the product's detectors
    at the configured settings on one segment (default: 60 s from the video's middle), timed. `bench.json`: `version`;
    `machine` {os, python, cpu, gpu (name or null), driver, vram_gb, torch, ultralytics, ffmpeg}; `video` {name, width,
    height, fps}; `segment` {start_s, seconds, frames}; `decode_fps` (the reader alone); `models` [{name: persons |
    objects | appearance, weights, imgsz, batch, half, every, ms_per_frame}] (a model the configuration does not run is
    absent: persons from the objects model leaves `objects` alone); `product_fps` (the product's read-and-detect path
    on the segment); `gpu` {clock_mhz, temp_c, use_pct, power_w} means over the run (`nvidia-smi`), null without one;
    `seconds`. **`--streams K`** (default 1; D46): K decoders of the same segment feed one model process that batches
    across them (Ultralytics' multi-stream pattern); `streams` = K and `aggregate_fps` = all streams' frames / wall
    seconds (with K = 1 it equals `product_fps`). It prints a short table too.
  - **Detection settings (round 2's ladder):** `persons.every` (k ≥ 1: the persons model on every k-th frame, boxes
    between from the tracker or by interpolation of the same track, so the detections file keeps a row set per frame),
    `persons.imgsz`, `persons.source` (`coco` | `object_model`), `detect.batch` (frames per model call), half precision
    where the GPU passes the agreement test (ACCEPTANCE M8 round 2), and `detect.engine` (`pytorch` | `tensorrt`: a TensorRT engine per model, FP16, built once per machine and cached beside the weights, rebuilt when the weights or the TensorRT version change; `pba bench` reports which ran). The objects model stays at ≥ 1280 px on every frame
    (§5.2). Clips encode with `h264_nvenc` where available, else libx264.
- **[v2.29, 2026-12-06] Quality first (M8 round 3, DECISIONS D47; Answers 107–111).**
  - **`detect.profile: quality | fast`** (default `quality`), each a named set of detector settings in the config
    (`profiles:`): `quality` = the fastest settings whose re-detected D-PUB runs hold every guard bound against 1.1.1
    (ACCEPTANCE M8 round 3), `fast` = M8 round 2's (persons every 3rd frame, FP16 engines). A key set explicitly in a
    user config overrides the profile's. `run.json`, `run_summary.json` and `bench.json` record the profile.
  - **Engines (Answer 109):** TensorRT engines are built on the machine from checkpoints that passed
    `verify_checkpoint`, kept in a per-user cache outside the repository and `models/` (`%LOCALAPPDATA%\pba\engines`,
    `~/.cache/pba/engines`) with their record; never shipped, copied or downloaded; a mismatch rebuilds.
  - **The review (Answer 111):** written once per run, after reanalyze (and at the court stop).
  - **`bench.json` (Answer 108)** also holds `appearance_ms_per_frame`, `device` and `profile`.
- **[v2.30, 2026-12-11] Release 2.0 (DECISIONS D48–D50; `docs/prompts/R2_MISSION.md`; API_CONTRACT "R2").**
  - **The harness (`pba eval`).** Tier 0: the pure-logic unit tests. Tier 1: for each clip of QC's set
    (`qc/eval/dpub.json`) the events → rallies → score stages of `pba run` from the frozen detections and players,
    unperturbed, under the control (every sigma 0: the tables must equal the unperturbed ones), the jitter seeds and the
    real variants. **Flip:** a rally of the unperturbed run whose end moves by more than `flip.end_tol_s`, that splits,
    merges or disappears, or whose winner changes; an added rally counts as one. **Flip rate** of a variant = flips ÷
    the unperturbed run's rallies; a clip's robustness is its largest. The perturbation adds noise to the cached
    inputs; it never recomputes them (F-v2-79). The set, not the package, names clips, scoring and scorers.
  - **`rally.decoder: rules | soft`.** `rules` is 1.1.1's: its tables stay byte-identical. `soft` decides contacts,
    set-ups and rally ends by costs on continuous evidence in one decoding, trained leave-one-clip-out with detection
    noise; each contact and each rally end keeps its posterior and a `why`. It is the default only after its go
    (ACCEPTANCE R2-1).
  - **The game state.** `game_state.json` is a pure function of a run's tables (API_CONTRACT "game state v1") and the
    only thing the page needs besides the film: positions by frame with a mark — **observed** (detected), **predicted**
    (the ball on its fitted flight, unseen), **interpolated** (a gap filled) —, events with posterior and reason, shots,
    rallies. Nothing in it is absent from the tables.
  - **The page draws.** The report plays one film (`source.mp4`) and draws the overlay from the state, in step with the
    film; a rally is a time range. The legend names the three marks; "Chỉ sự kiện tin cậy" (on at load) hides events
    whose posterior is below `report.trust_p` (0.8); an event without a posterior stays. A rally opens in the replay:
    the court to scale in 2-D, and in 3-D where WebGL exists (three.js, a local file, loaded on opening). `file://`
    and the app; no network. At 360–430 px: no sideways scroll, buttons ≥ 44 px.
  - **The job renders nothing.** `done` = tables, state, report, PDF. The rendered clips, the film, the share clips
    and the offline package are `pba package DIR`, after `done` (`status.json › package`). The time a customer waits is
    the time to `done`.
  - **The private link (AC-8.6).** A finished job has a link with a token of ≥ 128 bits showing that job only, for
    `app.link_hours` (72). The student's "Tôi đã tải xong" or the window's end deletes the job's folder; `app.log` keeps
    the time, the job's id and the reason. No accounts.
  - **The queue.** `queued` jobs start in order, at most `app.workers` at once (1; `auto` from the last bench); detection
    one job at a time per GPU unless the bench's `--streams` figure allows more; a failed job frees its place; a restart
    resumes.
  - **The registry.** `models/registry.json` records each weight's file, hash, role, input, precision, licence and
    source; `pba doctor` prints it and proposes `detect.profile` from the machine and its last bench (`quality` unless
    a bench on this machine shows `fast` inside the guards). `THIRD_PARTY.md` lists every model, library and font.

## 6. Configuration
`config/default.yaml` — every threshold above with the key names used here. CLI `--config` overrides. Tests use defaults.

## 7. KPI definitions (metrics.json)
Per player (P), per team (T), per match (M). All rates also expose numerator & denominator.

**[v2] MVP first (DECISIONS D6; book evidence in COACHING_DIGEST §2).** Build and show these eight before the rest, in this order:
1. Kitchen line: K3 + K4 + K20 (time to the line, line first, set at opponent contact) — AoP p.93, 62, 74, 126.
2. Errors: K11 by type × zone (baseline / transition / line) × shot type, K12 simplified (see below) — AoP p.95–96.
3. Third shot: K5 split by `receivers_at_line` and by outcome — AoP p.88, 102–106.
4. Pop-ups: K10 redefined by height (incl. high dinks) + `popup_converted` rate — AoP p.57, 87; MP p.17.
5. Speed-ups: K8 split by `attack_height` (above / below net) + win rate; overhead opportunities not taken — AoP p.46, 89, 112, 118.
6. Serve & return: K1, K2 + serve in-rate + server behind the baseline at the return contact — AoP p.31, 86–88, 93.
7. Partners: K18, K19 at opponent contact — AoP p.126–127, 75.
8. Transition zone: K6 (% of opponent contacts in transition) — AoP p.56, 62, 94.
K24 (points on serve / return, progression) is cheap context and comes with M4. Then the rest of the list.
**[v2.13, 2026-11-26] QC readings (M5 Answers 46, round-2 fixtures in `tests/acceptance/test_metrics.py`):**
- Every block (`match`, each team, each player) has a sibling `rally_ids`: KPI key → the ids of the denominator's rallies
  (clip links, AC-5.2); K3 also `K3_kitchen_arrival_s_never`.
- K1 / K2 count serves / returns whose shot outcome is in play (the rules' call, which owns the service court) and that have a
  landing point; depth = distance from the landing point to the receiving half's baseline. New rates on the server:
  `K1_serve_in_rate` (serves in play / serves) and `K1_server_back_at_return_rate` (feet behind his baseline at the return contact).
- K3: an untracked player is not counted; a player who never reaches the line is `n_never`, outside `n`. Shot 3 counts for K3 / K5
  only when the serving team hits it.
- K4: rallies where both teams' pairs are tracked. K18: in-rally frames with both partners tracked.
- K5: `pct` over the third shots of a known type (drop / drive / lob / other); `unknown` is in `counts`, not in `pct`; win rate over
  rallies with a winner; `by_receivers_at_line` = `{"true": mix, "false": mix}` from the shots' `receivers_at_line`.
- K6: dwell = seconds in transition (§3 v2.13) per rally, a distribution over the player's rallies (zeros included);
  `pct_at_opp_contact` = share of the opponents' contacts (serves included) at which the player stands in transition.
- K8: `K8_speedup_by_height` = `{"counts": {"above", "below"}}` from `attack_height`.
- K10: pop-ups / soft shots (speed_out < 10 m/s) from the shots' `popup`; `K10_popup_converted_rate` = converted / pop-ups.
- K11: `K11_error_by_zone` (`line` / `transition` / `baseline`, the contact point, §3 v2.13) and `K11_error_by_shot_type`, both
  `{"counts": …}`.
- K12: unforced = an error on a ball whose incoming shot was a dink, a drop or a return; rate over the player's shots after the
  serve (idx ≥ 2).
**[v2.14, 2026-11-26] QC readings (M5 Answers 49–50):**
- `popup` is set on soft shots from the third shot on (idx ≥ 3); serve and return are null (the two-bounce rule makes neither
  attackable in the air). K10's denominator follows.
- `receivers_at_line` uses §3 v2.13's **line zone** (both receivers' feet ≤ 2.7336 m from the net, NVZ included).
- `K1_serve_in_rate` is over serves with a known outcome; the block also gives `n_unknown`.
- `K8_speedup_win_rate` is per speed-up shot (its team won the rally), as K5's mix is per shot.
- A shot's landing point (K1, K2 depth; v2.14) is its 3-D fit's landing, else the first bounce event on the receiving side
  after the contact and before the next contact (a floor point through the homography), flagged `landing_from_bounce`.
- `start_from_flight` (the unseen serve's start) follows the ball's linked detections back to the formation; a ball held
  before the serve may be inside that span (M5 Answer 49): rally windows may open up to `rally.lost_ball_s` early.
**[v2.15, 2026-11-27] QC readings (M5 Answers 52–54, DECISIONS D28):**
- **The ray bound (Answer 52).** An airborne ball's image ray meets the floor plane at one point; since the ball is above the
  floor and in front of the camera, its ground position lies on the segment from the camera's foot to that point. This is a
  **bound, never a position**: it may decide one thing only, an `out` end after a rally's last hit, when the bound of the ball
  after that hit lies wholly outside the lines beyond the margin of the floor point's σ (the ball cannot land in) and no
  contact candidate lies between the hit and that detection (a missed volley keeps the ball in play). It never
  gives a landing point, a depth, a speed or a shot type, and it never adds or removes an event. AGENTS.md's rule "never
  project an airborne ball through the ground homography" stands for every position; this bound is its one exception.
- **Context rules read earlier shots' `typed_2d` types (Answer 53).** A rule that reads the shots before a shot (the speed-up
  rule) may read their types whether fitted or `typed_2d`; a fitted shot's own evidence (its flight, speed, apex) is read as
  before, and the next shot's energy bound reads fitted evidence only.
- **An inferred point's formation (Answer 54).** "A point needs a serve" (M4 Answer 34) is read as: a formation of either team
  after the rally's end and before the next serve's own formation (one team's setups less than `rally.min_dead_s` apart are
  one); the engine's server number can drift, so the team is not required to be the one it names.
Redefined **[v2]**: K12 unforced = error on a ball whose incoming shot was a dink / drop / non-attacking return (no speed condition);
K14 = a 3-band categorical (too low / good / pop-up) instead of a distribution; K21 = distance of the **pair midpoint** from the centre
of their half at opponent contact plus the pair's spacing (per-player centre distance penalises correct shadowing, AoP p.126);
K9 reset follows the §5.7 v2 definition (under attack) — low priority. K15–K17 (distance, speeds) are computed but shown only in the
CSV/trends, not on the report's first page (no coaching basis in the books).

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
                  [--roster roster.json] [--corrections corrections.json] [--calib calib.json] [--no-score]   # [v2]
pba reanalyze DIR [--roster …] [--corrections …] [--points points.json | --calib calib.json]   # no inference   # [v2.2]
pba review DIR                  # [v2] offline review page: roster confirm/assign, identity fixes, rally/score fixes
pba clips DIR                   # [v2] cut clips/<rally_id>.mp4 + clips/index.json (also run by analyze unless --no-video)
pba report DIR                  # (re)build report.html from DIR tables
pba trends DIR [DIR ...] --out DIR
pba run VIDEO --out DIR [--points P | --calib C] [--roster R] …   # [v2.22] every stage in one command, run_summary.json
pba share DIR [--top N]         # [v2.23] share/<rally_id>_9x16.mp4 for the rallies with the most shots
pba app [--library DIR] [--port N] [--no-browser]   # [v2.24] the local app: library, new match, progress
pba doctor [--library DIR] [--json PATH]          # [v2.24] machine check; exit 0 when no errors
pba --version                                    # [v2.24] pba X.Y.Z, the release at the top of CHANGELOG.md
pba qc DIR                      # runs sanity checks, writes qc.json (see docs/ACCEPTANCE.md §QC)
pba label VIDEO --out labels.json   # labelling tool for QC ground truth: identity (sparse), rally boundaries, hits, bounces, ball centres
pba calibrate VIDEO --points points.json --out calib.json   # manual point calibration (M1)
pba gui                         # optional desktop GUI (existing customtkinter app)
```
`roster.json` schema **[v2]**: `{"schema_version":"1.0","video":"…","entries":[{"player_id":"A1","frame":312,"box":[x1,y1,x2,y2],
"name":"Minh","handedness":"right"}, …],"first_server_team":null}` — the same file is written by analyze as `roster_proposal.json`
(with `"proposed": true` and `thumb` paths) and by `pba review` after confirmation.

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
