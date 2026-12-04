# Build brief v2 — from the current repo to the coach's dashboard (Codex, branch `v2`)

Owner: Anh Sơn. QC: Claude. Decisions: `docs/DECISIONS.md`. Spec: `docs/SPEC.md` v2. Gates: `docs/ACCEPTANCE.md` v2.
This brief replaces `docs/prompts/M2.md`, `M2_identity.md` and the per-milestone prompts M3–M7 where they differ; the old prompts stay as
background on sub-steps. Read `AGENTS.md` first.

## 0. What exists and what it is worth
| Area | State | Keep / change |
|---|---|---|
| M0 foundation: CLI `pba`, headless core, `safety.verify_checkpoint`, `FrameDetections` seam, `detections.jsonl.gz` + `pba reanalyze`, writers, `pba qc` | PASS, merged | keep |
| M1 calibration: court-keypoint calibration, static lock, `pba calibrate --points`, `calib.json` | PASS, merged | keep; add the NVZ-line edge offset record (SPEC §5.7 v2) |
| M4 `events/score.py` ScoreEngine | merged, 82/82 tests | keep; extend per RULES_DIGEST v2 (replay, right-side first server, game_to/win_by) |
| M2 identity, layers L1–L4 (`track/`) | **not accepted after 17 rounds**; real-footage coverage fell from 0.95 (round 3) to 0.82/0.75 | **keep only**: `tracklets.py` (pure tracklets), `candidates.py` (candidate filter, cut-box foot points), `appearance.py` (descriptor, local blocks), `kalman.py`, `interp.py`, the output/smoothing part of `players.py`, the invariant tests idea (`tests/unit/test_m2_invariants.py`). **Delete**: `persons.py`, `roles.py`, `ids.py`, `applr.py`, `motion.py`, `linkprior.py`, `roster.py`, their unit tests and every `players:` key they own. |
| `tests/unit/scenegen.py` (your predecessor's scene generator, 1 100 lines) | builder-owned | optional tool for your own sweeps; it is **not** a gate and QC does not read it. Delete it if it costs you more than it gives. |
| `qc/` (simulator, probes, archive) | QC-owned | do not edit; `qc/probes/m2/probe_scaling.py` is AC-2.6 |
| `docs/archive/` | history of rounds 1–17 | do not read unless CURRENT points you there |

## 1. Order of work (each line = one hand-back; one hypothesis per hand-back inside a milestone)
1. **Phase 0 — clean base** (first hand-back, small): delete the retired identity layers and keys; add `types.Roster`, `types.RosterEntry`,
   `MatchMeta.roster`, `analyze_detections(..., corrections=)`; all M0/M1 tests green; M2 tests skip or fail honestly. `players:` ≤ 25 keys.
2. **M2a identity core** (roster mode + auto proposal) — AC-2.1a/b, 2.2, 2.3, 2.6.
3. **M2b review + reanalyze + label** — `pba review` (roster confirm/assign, identity ops), `pba reanalyze --roster --corrections`,
   `pba label` identity mode (sparse identity labels for QC's D-OWN-GT) — AC-2.5, R15.
3c. **M2c calibration in the loop** (added 2026-11-10 after D-PUB) — AC-1.6: `calibration.status`, no court tables on `failed`,
   `pba reanalyze --points/--calib`, review page step "0. Sân" with the projected court lines. One hypothesis: *calibration is a
   confirmed input*. Seeds: `qc/fixtures/pub/*_points.json`.
4. **M3 ball** — in rounds, one hypothesis each (ACCEPTANCE M3; gates `tests/acceptance/test_m3_ball.py`, `test_m3.py`,
   `test_env.py`, `qc/probes/m3/pub_ball.py`, `pub_events.py`, `pub_crossings.py`, budget `qc/probes/m3/keys.py`):
   **rounds 1–3 (accepted, `1b70f6c`, `1c347c5`, `4e4f85c`)** the 2-D track is the match ball, sees the whole flight, and its
   breaks are contacts → **round 4 (`e278744`, returned)** the 3-D fit: AC-3.2 / AC-3.3 met, another court's ball gone, but
   half of the real contacts withheld → **round 4b (`db8da2a`: A accepted, B returned)** recall with depth: recall back in
   Orlando, lost in Daytona, precision down to .54 / .50 (dead-time handling typed hit) → **round 5 (`676a2b8` + `d760dea`, accepted
   as the candidate layer)** candidates, typing, evidence, `pba label --mode contact` + `pba eval-events` → **round 6
   (D20/D21, no manual labels; pose + verify accepted, decoder gates fail)** pose as a frozen input, the rally decoder,
   `pba label --mode verify` → **round 7 (dead time halved, gates fail)** serve formation and players in the decoder, paddle →
   bounce retype → **round 8 (in play right, gates fail)** one point, one rally (SPEC v2.12; referee `pub_score.py`) →
   **round 9 (D22 gates short)** one rally per point, a candidate for every contact → **round 10 (M3 CLOSED, D23)** a learned
   contact scorer judged leave-one-clip-out; shortfalls → M4 AC-4.6, the rally's edges → M4 AC-4.5 → **M4 round 1 (steps
   accepted, gates short)** learned transitions (recorded, not used), the point's outcome and the score → **M4 round 2
   (accepted, D24)** the simulator as a second domain of the scorer (A), the score from the serve sequence and kitchen faults
   from ankles (B) → **M4 round 3 (accepted; M4 CLOSED, D25)** shot types (A), the kitchen rule with ankles (B); five
   D-SYN shortfalls carried as AC-4.7 → **M5 round 1 (accepted)** far serves, the first KPIs → **M5 round 2 (accepted)**
   AC-4.7 in part, the MVP eight → **M5 round 3 (accepted; M5 CLOSED, D28)** AC-4.7 (A, traced, carried), KPIs on real
   footage and the last KPIs (B) → **M6 round 1 (accepted, D29)** technique on the simulator with K22 / K23 (A), out ends
   from the ray bound (B) → **M6 round 2 (accepted, D30)** the technique on real footage → **M6 round 3 (accepted; M6
   CLOSED, D31)** → **M7 round 1 (accepted, D32)** SPEC v2.18's depth bound (A0) and clips with overlays (A) → M7 round 2
   (D32; A0 and the report's contract accepted, D33) → M7 round 3 (accepted, D34) the fixes link their faults at the moment,
   line margins, the layout (A0), trends and the rolling mean (A) → M7 round 4 (accepted, D35) K3 / K6 rules, the coach's
   page v1; **M7 CLOSED (D35)** → QC's customer run (D36) → after-M7 round 1 (accepted, D37) `pba run`, the film,
   overlay fixes, D35's config → after-M7 round 2 (accepted, D38) Answers 80–83, "Xem lỗi" guided review, vertical
   share clips, the wrong winners confirmed on frames → after-M7 round 3 (accepted, D39): version 1.0.0 — `pba app`,
   `pba doctor`, installer, README, CI, PR #1 merged → after-M7 round 4 (accepted, D40): the report on the owner's design
   (`qc/design/report_v2_prototype.pdf`), PR #2 → 1.1.0 → **after-M7 round 5 (current, D40): the print as the prototype,
   no token in addresses → 1.1.1**; then the work waits for the club's own videos → one club match (D-OWN) and the coach's AC-7.5
   form → engine rounds on D-OWN: the rally's end (missed contacts, dead-ball touches), then the last flight (F-v2-73) →
   `scripts/train_ball.py` only if the ledger says so (F-v2-25, women's green court). Frames that do not show the court
   (inserts) are handled in M4.
5. **M4 rallies/shots/rules/score + M7-lite** — rallies, shot types v2, rules v2, score reconciliation, `clips/` **with overlay
   variants (ball trail, landing marks, ids, score, minimap — D15)**, rally list page, review ops for rallies/score — AC-4.x, AC-7.0.
6. **M5 MVP KPIs** (the eight of SPEC §7 v2, each linked to its rally ids) → hand-back → remaining KPIs — AC-5.x.
7. **M6 pose/technique** with the camera-honest limits of SPEC §5.8 v2 — AC-6.x.
8. **M7 full report, trends, annotated video, Vietnamese README** — AC-7.x, AC-G.2.
9. **M8 a customer's video in, the report on a phone (D41)** — R1 ingest + capture checks, `pba job`, the PDF on the machine
   (AC-8.1–8.3) → R2 the report on a phone (AC-8.4) → R3 upload from a phone at the club: LAN, QR code, resumable chunks,
   court taps on the phone (AC-8.5) → R4 the court without clicks (AC-8.6) → R5 one rally (AC-8.7) → R6 speed ≤ 1.5 × the
   video (AC-8.8). Hosting outside the club waits for the owner's H1–H4 (plan `qc/research/m8_upload_mobile_2026-12.md` §4);
   accuracy claims against PB Vision wait for AC-8.9. Never break `pba run` or the D-PUB guards for M8 work.
**Real footage for v1 = D-PUB (DECISIONS D16–D18, 2026-11-10):** the product is built, demonstrated and accepted on the public
clips in `PBA_OWN_DIR/pub/` (low corner views, manual calibration, edited video). Every later hand-back reports their numbers.
Club footage comes later and re-tunes the product; do not wait for it and do not design only for a 4 m behind-baseline camera.

## 2. M2 identity — what to build (SPEC §5.4 v2 is the contract; this section is guidance, not a formula to copy)
Goal in one sentence: *given tracklets and a roster, assign each in-play tracklet to a roster id so that the assignment is consistent
with motion, appearance and the court geometry, rally by rally; never invent a player; expose confidence; accept corrections.*

- **Anchors.** Each `RosterEntry` matches one detection (IoU ≥ 0.3 in `frame`, else foot ≤ 0.5 m within ±5 frames) → the tracklet
  containing it is that id from that frame. Build the id's **gallery** (local appearance blocks over its anchored tracklet) and its
  last known state (position, velocity, time).
- **Segments.** Work in time segments: rallies when known (M4), otherwise ball-activity windows from the saved detections (ball boxes
  present ≥ 2 s), otherwise fixed 10 s windows. Within a segment, assignment is solved jointly over the tracklets that overlap the segment.
- **Assignment.** Cost of (tracklet → id) = motion continuity from the id's last state over the gap (gated by `players.max_speed_mps`;
  a gap longer than `players.blind_gap_s` makes motion uninformative, not impossible) + appearance distance to the gallery (local blocks,
  bands present in both) + a side-of-net prior (the id's team end; cheap to cross only at an end change known from the score or review).
  Constraints: one tracklet → at most one id; an id has at most one tracklet at any frame; ≤ 2 ids per side and per team per frame.
  Solve as a small assignment / min-cost problem **per segment** (Hungarian over tracklets × ids with a "nobody" column is enough);
  tracklets left with "nobody" are non-players. Nothing decides *who is a player* by heuristics in roster mode.
- **Rows [v2.3].** An id's rows follow his assigned tracklets anywhere in the tracking area (court + 2.1 m sides + 3.0 m ends, SPEC §5.4);
  the 1.2 m / 0.15 m band only serves the automatic proposal. Smoothed as today; short gaps ≤ 1 s interpolated.
  Invariants I1–I3 are checked at the end and counted in `metrics.json › tracking.invariants`.
- **Confidence.** Per rally and id: margin between the chosen assignment and the best alternative, appearance agreement, coverage →
  `rallies.identity_conf`; below `players.review_conf` → `review_flags: low_identity_conf`.
- **Auto mode.** No roster: link tracklets into persons by continuity only (no global solve), score each person's playing time under
  the play-area rule, pick the four with the most time (two per side at the reference frame), name them by the team convention, write
  `roster_proposal.json` with thumbnails, then run the roster-mode assignment with that roster. Substitutes get the next free number.
- **Corrections.** Apply after assignment, before smoothing/events: `tag` (a new anchor), `swap`, `unknown`, then M4's `rally`/`score`.
  The uncorrected and corrected runs must agree byte-for-byte outside the windows (R15).
- Parameters: ≤ 25 keys, all physical. Start from what `tracklets.py`/`candidates.py` already use; delete the rest.
- First measure, then build: run `own1` from the saved detections with a hand-made `roster.json` (QC gives you one in
  `qc/fixtures/own/own1_roster.json`) and report all-4 coverage per half (`qc/probes/m2/own_loss.py` still works for the loss ledger).
  The round-5 code reached 0.942 / 0.972 on these detections; with a roster you should not be below that.

## 3. Review page (`pba review DIR`) — minimum that counts
Static `review/index.html` + `review/*.jpg` thumbnails written by the CLI; opens from disk in Chrome/Edge; no server.
0. Court panel ("Sân", AC-1.6): one frame at source resolution with a magnifier; the person clicks named court points in a guided
   order (court diagram shows the next point; ≥ 6, a net-post top recommended); the court-line model is drawn over the frame from
   the points placed so far (a ground homography in JS is enough for the preview — the pinhole solve stays in Python); per-point
   residual; "Lưu points.json". Opens first when calibration is failed/unlocked; otherwise shows the projected lines as a check.
1. Roster panel: the proposal frame with numbered boxes; dropdowns A1/A2/B1/B2/A3…/not a player per box; name + handedness fields;
   "Save roster.json" (download).
2. Identity panel: rallies sorted by lowest `identity_conf`; per rally a strip of 6 thumbnails with boxes + ids; buttons: swap A1↔A2 /
   B1↔B2 for this rally, mark id unknown for this rally, tag (click a box in a thumbnail → id) ; "Save corrections.json".
3. (M4) Rally panel: boundaries, server, winner, score — edit and save as ops.
Keep it plain HTML/JS (no build step). Vietnamese labels. The same page is also written for QC's inspection on every run.

## 4. `pba label` (for QC's human labels, not a product feature)
Keyboard-driven frame stepper (OpenCV window is fine here, it is a tool, not the core): modes `identity` (every N s inside rallies:
click the 4 players, keys 1–4 / 5–6 for substitutes), `rally` (mark start/end/winner/server), `hit` (frame + player key), `bounce`
(frame), `ball` (click centre). Output `labels.json` (schema in `docs/LABELS.md`, write it). QC and the owner label; you only build the tool.

## 5. Hand-back checklist (also in AGENTS.md)
ruff + full pytest; smoke set after identity changes; D-PUB + own1 numbers (`PBA_OWN_DIR`); `docs/CURRENT.md › Builder log` with hypothesis,
before/after numbers, AC list, gaps, questions; ≤ 2 pages; merge to `v2`, push, stop.

## 8. Overlay reference (D15)
`docs/design/overlay_reference_pbv.jpg` is one frame of a third-party demo (PickleBallVisualizer on a PPA broadcast; the owner's copy is
`videos/new standard.mp4`, 21 s, 720p30 — **burned-in overlays, no data; never feed it to the pipeline**). What to take from it for the
overlay clips: court lines drawn from the calibration (shows calibration errors at a glance), a coloured ring under each player's foot point
in the player's fixed colour, the ball trail as a fading curve with a dot at the current position, a short "HIT" marker at contact frames,
and a minimap in a corner with the same colours. Ours adds: the player id (A1…) on the ring, landing marks, the live score, and the rally
clock. Keep it readable at 1280×720 — the coach watches clips on a phone.

## 7. Public footage (D14) — a small side task inside the M2b hand-back
The owner wants development footage now. Deliver, inside M2b: (1) a candidate list of 5–10 public pickleball videos filmed from a fixed
camera behind a baseline (all four corners visible, ≥ 1080p, ≥ 10 min of play, ideally doubles at a decent level), each with URL,
duration, resolution, visible camera placement, licence (prefer Creative Commons / explicit permission; otherwise say "standard licence")
— written to `docs/DATA_PUB_CANDIDATES.md`; (2) a script `scripts/fetch_pub.py` that downloads an **owner-approved** list (yt-dlp, **exactly 1080p** MP4
— `height<=1080`, never 2160p: the owner's disk and GPU are small — no re-encode) into `PBA_OWN_DIR/pub/<id>/source.mp4` with a `LICENCE.txt` per video, and runs `pba analyze` on each.
Do not download anything before the owner approves the list in `docs/CURRENT.md › Questions`. Since 2026-11-10 (D16) D-PUB is the v1 referee.
**State 2026-11-10:** the three downloaded clips are corner views from ~1.8 m with edits (QC approved them from thumbnails
— show real frames at 10 % / 50 % / 90 % before any future approval). By the owner's decision D16 they are now the v1 referee:
keep all three (`pirates-women` is the hard case), calibrate manually (`qc/fixtures/pub/` seeds), download nothing else for now.
Internal development only; never commit a frame, thumbnail or clip of them.

## 6. What *not* to do (lessons of rounds 1–17, so you do not repeat them)
- Do not build a global, whole-session optimisation of identity; the game resets every rally — use it.
- Do not derive constants from a simulator and call them calibrated; measure on footage or keep them physical and few.
- Do not add a special rule for one scene; find the layer where the loss happens (ledger) and fix that layer.
- Do not let a mechanism that moves no number stay in the code.
- Do not grow the test set to make the current build fail; QC owns the gates and they are frozen per milestone.
- Do not read 150 KB of history to start a session; CURRENT.md is enough.
