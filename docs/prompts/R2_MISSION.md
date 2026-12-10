# R2 — the mission for release 2.0.0 (QC, 2026-12-11; DECISIONS D50)

One long run by the builder, in work packages (WP). Each package has one exit that a command reads, lands on `v2` by
itself and is pushed before the next begins. Nothing waits for QC between packages. What a package cannot reach
inside its time box is parked, and the release ships what passed.

**The product at 2.0.0:** a video goes in; the report plays one film and draws its own overlay from one small file
(`game_state.json`); a rally can be replayed on the court in 2-D and 3-D; the page works on a phone; a student gets a
private link whose files are deleted after the download; several jobs queue; every model's licence is on record; the
event decoder no longer breaks when a detection moves by a pixel — or says plainly that it still does.

## Read (in this order, nothing else)
`AGENTS.md` → this file → `docs/ACCEPTANCE.md` › "R2" → `docs/API_CONTRACT.md` › "R2" → `docs/SPEC.md` › v2.30 →
`qc/eval/dpub.json` → `tests/acceptance/test_r2.py` → `docs/CURRENT.md` (findings F-v2-79 … 82) →
`qc/research/review_breakthrough_plan_2026-12.md`, `qc/research/learn_pitch_intent_2026-12.md` (why).

## Rules of the run
1. **Order:** WP0 → WP1 → WP2 → WP3 → WP4 → WP5 → WP6 → WP7 → WP8 → WP9 → WP10. WPX only after WP10's candidate exists.
   WP2–WP9 do not depend on WP1's result.
2. **After every package:** `pba eval --tier 0`; the package's tests; `ruff check . && ruff format --check .` with
   **CI's ruff (0.17.4)**; commit as `r2-wpN: …` with the measured numbers in the body; push; ≤ 8 lines in
   `docs/CURRENT.md › Builder log` (what, the numbers, what was parked). Then go on.
3. **Time boxes** are in the table. A package that misses its exit at the end of its box: move the attempt to a branch
   `r2-wpN-wip`, bring `v2` back to its last green commit, log it in two lines, go on. Never stay.
4. **Never worse, at every push:** tier 0 green; every acceptance test that passed at the package's start passes; with
   `rally.decoder: rules` the D-PUB tables of `pba reanalyze` are byte-identical to the frozen ones (21 / 21).
5. **A decision that is the owner's:** write it in `CURRENT › Questions` with the options, take the default this file
   names (or the more conservative one), go on.
6. **Not in this run:** a new detection run (except WP10's one release job; pauses for the laptop's heat are fine),
   tuning anything to D-PUB's score beyond WP1's rules, new detectors in the product (WPX measures only), editing QC's
   paths (`docs/ACCEPTANCE.md`, `docs/API_CONTRACT.md`, `docs/DECISIONS.md`, `tests/acceptance/**`, `qc/**`), tags.
7. **Environment:** the tests run in CI on Linux with the newest pandas (3.x) and ruff 0.17.4; the owner's PC has older
   ones. Pin `ruff==0.17.4` in the `dev` extra and write code that passes on both (F-v2-80).
8. No line budget on new files (`eval*.py`, `state*.py`, `events/soft*.py`, `report/state*`, `report/replay*`,
   `registry*.py`, `queue*.py`); the budgets of old files are in `qc/probes/m3/keys.py` (raised for R2).
9. Clean up temporary files and caches you made outside `runs/`; `runs/eval_cache/` may stay (say its size).
10. `.gitignore` ignores `*.json` and `models/*`: add an exception for each file this run must commit
    (`models/registry.json`, `pickleball_analysis/events/scorer_soft.json`, …) and check `git status` shows it.

## The packages

| WP | What | Exit (read by) | Box |
|---|---|---|---|
| 0 | The harness made right | `test_r2.py` WP0 tests; re-baselined table | 2 h |
| 1 | Events that do not flip (`rally.decoder: soft`) | `pba eval --tier 1 --full`: go / partial / no-go | 3 attempts, 8 h |
| 2 | `game_state.json` | `test_r2.py` WP2 tests | 2 h |
| 3 | The page plays the state; the job stops rendering | `test_r2.py` page test; CPU-seconds on the Daytona job | 5 h |
| 4 | The rally replay, 2-D and 3-D | `test_r2.py` replay test | 3 h |
| 5 | The report on a phone | `test_r2.py` phone and first-view tests | 2 h |
| 6 | The private link, the download window, deletion (AC-8.6) | the builder's tests + ACCEPTANCE R2-6 | 4 h |
| 7 | One rally in, a rally report out (AC-8.8) | the builder's tests + ACCEPTANCE R2-7 | 3 h |
| 8 | The model registry, the device preset | `test_r2.py` registry test; `pba doctor` | 2 h |
| 9 | The queue | the builder's tests + ACCEPTANCE R2-9 | 4 h |
| 10 | Release 2.0.0 | the whole suite, CI, one job on W, `docs/R2_RESULTS.md` | 3 h |
| X | Ball bake-off, measure only (stretch) | a table in `docs/R2_RESULTS.md` | 4 h |

### WP0 — the harness made right (F-v2-79 … 82)
- **Zero noise is the identity** (F-v2-79). With every sigma 0 the perturbed inputs equal the cached ones exactly
  (QC's way in the scratch check: add to the cached `x, y` the difference between the smoothed noisy and the smoothed
  clean positions; do not re-smooth the cached ones). Tier 1 runs the set's `control` (sigma 0) for every clip and
  **refuses to report** when its tables differ from the unperturbed ones.
- **pandas 3 / ruff** (F-v2-80): `to_numpy()` may be read-only — copy before writing; format with ruff 0.17.4.
- **The robustness figure is the flip rate** (F-v2-81): per variant, flips ÷ the unperturbed run's rallies (a flip: the
  end moved by more than `flip.end_tol_s`, the rally split, merged, dropped or added, or its winner changed); per clip
  the largest over the variants. Keep the |Δ| figures beside it.
- **The set is QC's file** (F-v2-82): `pba eval --set qc/eval/dpub.json` (the default). No clip name, scoring or scorer
  path in the package. `eval.json` records, per clip, the scorer file and its SHA-256, the decoder, the config's hash,
  and the commit.
- **Speed:** `runs/eval_cache/` keyed by the hashes of the inputs, the config and the source files of the cached
  stages (a stale cache must be impossible); the inner loop (decode → outcome, all variants) under 3 minutes on W;
  `--full` recomputes everything and is what a package's numbers come from.
- **Exit:** `test_r2_eval_*` pass; the unperturbed Daytona figures still equal the set's `reference`; the new table
  (flip rate per clip and variant, with the control at 0) in the Builder log. This table is WP1's "before".

### WP1 — events that do not flip
The hypothesis (D48, E1): the decoder flips because hard decisions sit on continuous evidence — the binary `kind_*`
inputs of the contact model, the boolean set-up and relaxed gates of `events/point.py`, the hard re-cut of
`point_anchors()`. Replace them by costs on continuous features and let one global decoding decide.
- Build it beside the old one: `rally.decoder: soft` (files `events/soft*.py`); `rules` stays byte-identical.
- Train leave-one-clip-out as before (`tools/scorer_loco/README.md`), with detection noise in training (the set's
  jitter, other seeds than 1–3); the models' paths are the ones `qc/eval/dpub.json` names under `soft`.
- Every contact and every rally end keeps a short `why` (the term that decided it) and its posterior.
- **At most three attempts.** One named change per attempt, measured with `--full`, a row per attempt in the log.
- **Go** (soft becomes the default): on every clip the flip rate ≤ 0.10, and unperturbed with the leave-one-out models:
  Daytona end matched ≥ 34 / 41, one rally per point ≥ 28 / 33, winner ≥ 25 / 41, server ≥ 14 / 22; women winner
  ≥ 15 / 36; Orlando crossings ≥ .907 and serve from behind ≥ .835; no simulator acceptance test lost.
- **Partial** (soft ships as an option, `rules` stays the default): the flip rate at most half of WP0's on every clip,
  the same accuracy floors.
- **No-go:** anything else. Park on `r2-wp1-wip`, keep the key with `rules` only, write which figure moved and why.
- A better winner per point is welcome and is not the gate: the venue's footage will decide accuracy (Stage 1).

### WP2 — `game_state.json` (API_CONTRACT "game state v1")
`pickleball_analysis/state.py`: `build_game_state(md)`, `write_game_state(md, out_dir)`, `load_game_state(path)`;
`pba state RUN` rewrites it from a run's tables; `pba run` and the job write it; `outputs.json` names it. A pure
function of the tables: no table changes for it. Exit: `test_r2_state_*`; its size on the Daytona run in the log.

### WP3 — the page plays the state
- The report plays **one** film (`source.mp4`, the ingest's) and draws players, ball, trail, contacts and the score
  from the state, in step with the film (`requestVideoFrameCallback` where it exists). Marks: observed / predicted /
  interpolated, with `#mark-legend`; `button#trusted-only` hides events below `trust_p`. Works from `file://` (the
  offline package) and from the app. No network. Hooks for QC: `window.pba` (API_CONTRACT).
- A rally is a time range of the film (`clips/index.json`: `file` and `overlay` may be null). "Xem lỗi", the rally
  strip and the chapters seek the one film.
- The job reaches `done` with tables, state, report, PDF — **no rendered film, clips or share clips**. Rendering is
  `pba package DIR` (the offline package: rendered clips, the film, share clips), started by the app after `done`;
  `status.json` gains `package: {state, progress}`. `run_job()` still ends at `done`; QC's `test_m8.py` job tests pass.
- **Exit:** `test_r2_page_plays_the_state`; on W, the Daytona job from its stored detections to `done`: CPU-seconds
  after detection ≤ 1,300 (round 2: 5,195), per stage, in the log; the overlay beside the old rendered one on three of
  QC's frames (screenshots kept under `runs/`, not committed).

### WP4 — the rally replay
`window.pba.openReplay(rally_id)` opens `#replay`: the court to scale, the four players, the ball's flights from the
state, contacts as they happen; play, pause, scrub, speed ½ / 1 / 2. A 2-D canvas always; a 3-D view (three.js, MIT,
a local file with its licence text, loaded only when the replay opens) with three cameras (behind each baseline, from
above) where WebGL exists. Exit: `test_r2_rally_replay`; `world(frame)` equals the state.

### WP5 — the report on a phone (AC-8.5)
At 360 / 390 / 430 px: no sideways scroll, every button ≥ 44 px, the film inline and full-screen with the page's
overlay, the first view light (the state, the film, the fonts and the replay's library load after it). Exit:
`test_r2_report_on_a_phone`, `test_r2_first_view_is_light`; `test_m7.py` and `test_app.py` unchanged.

### WP6 — the private link (AC-8.6)
In `pba app`: a finished job gets a link with an unguessable token (≥ 128 bits) that shows only that job (the report,
the PDF, the package); a window `app.link_hours` (default 72); "Tôi đã tải xong" or the window's end deletes the job's
folder — video, tables, state, report, package — and leaves one line in `app.log` (time, job id, reason; no names).
A wrong or expired token gets the Vietnamese 403 page. The library's owner sees the window's end on each job.
No accounts (ACCEPTANCE AC-8.6). Default when in doubt: delete. Exit: the builder's tests for each of these sentences.

### WP7 — one rally (AC-8.8)
A clip of one rally (no serve set-up needed, `mode: auto` decides) gives a rally report: shots, hitters, the overlay,
technique, the replay; no score, no "3 điều cần sửa" below `report.min_n`. Exit: a simulated single rally and one
D-PUB rally cut from stored detections; the page says "một pha bóng" and claims nothing it did not measure.

### WP8 — the model registry, the device preset
`models/registry.json` (`test_r2_model_registry`): file, sha256 (= `MANIFEST.json`), role, input, precision, licence,
source. `pba doctor` lists them with their licences, and proposes `detect.profile` from the card it finds and the last
`pba bench` (quality unless a bench on this machine shows `fast` inside the guards). `THIRD_PARTY.md`: every model,
library and font shipped, with its licence.

### WP9 — the queue
The app takes jobs while one runs: `queued` jobs start in order; at most `app.workers` at once (default 1; `auto`
reads the last bench); detection is one at a time per GPU (a file lock) unless the bench's `--streams` figure says the
card carries more; a job that fails does not hold the others; a restart resumes. Exit: with the fake runner, five
jobs: all done, never more than `workers` running, first in first out, one made to fail, one restart in the middle.

### WP10 — release 2.0.0
`pyproject.toml`, `__version__`, `CHANGELOG.md` (what changed for a coach, then for an operator), `README.md`, the
Vietnamese guide, `THIRD_PARTY.md`. The whole suite on W and in CI (dispatch the workflow on `v2`; open the pull
request `v2 → main` and **do not merge**). One Daytona job with the release build, default settings, end to end:
seconds and CPU-seconds per stage, peak memory. `docs/R2_RESULTS.md` (≤ 2 pages): the eval table before / after, the
job's table, what shipped, what was parked and why, what needs the venue's footage. No tags.

### WPX — ball bake-off, measure only (stretch; never in the product)
Under `tools/bakeoff/` (not imported by the package; weights never committed; every checkpoint through
`safety.verify_checkpoint`): on QC's labelled D-PUB ball windows (`qc/fixtures/pub/*_ball_gt.json`,
`qc/probes/m3/pub_ball.py`'s measure), today's detector against (a) the same detector on court tiles at native
resolution and (b) WASB from its official repository, as published (tennis / badminton weights, no training). A table:
correct / wrong / missing per clip, frames per second on W. Its weights' terms are unstated: R&D only (D49).
