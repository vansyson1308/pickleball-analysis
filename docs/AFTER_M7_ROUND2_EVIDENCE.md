# After M7, round 2 — evidence (builder, 2026-11-30)

Brief: ACCEPTANCE M7 › "After M7, round 2" (DECISIONS D37), SPEC v2.23. Commits: A0 + A `3c28ca7`, B `1861370`.

**Hypothesis ("video first"):** a coach confirms or rejects each fix by watching it in about a minute, and a player can
share a rally; nothing in the engine changes.

## A0 — Answers 80–83 (SPEC v2.23)

- **80 (b):** `report.targets` rows take `verified` (default true; anything but true / false refused, as `strength`).
  `sections.checked` keeps a `verified: false` row out of the fixes, the strengths and the fix list's counts. Its card
  row is `data-status="unverified"` with its value and target, no bullet, "chưa kiểm chứng" where the graph goes; the
  cards' legend says it once. trends.csv gains a `note` column ("chưa kiểm chứng"; QC's test reads a subset of the
  columns), trends.html labels the KPI. config: K20 back after K3 as {target 0.8, better higher, scale 0.2, verified
  false}. Daytona's page (runs/r1run): K20 in the four cards, 45 / 41 / 47 / 50 % (n 138 / 137 / 146 / 143), unverified.
- **81 (b):** `IDENTITY_DOUBT` holds `inferred` (the trust line's data-identity and the "Người" column).
- **82 (a):** the reel as built.
- **83 (b):** `overlay.trail_max_gap_frames` 3, `overlay.trail_max_jump_px` 150. `trail_joins(ball_uv, f, fps,
  max_gap_frames=3, max_jump_px=150.0, stride=1)` joins two rows at most max_gap_frames × stride source frames and
  max_jump_px apart; `clips.trail_limits` hands the config's limits and run.json's `frame_stride` (else
  `video.frame_stride`) to the overlay's `Scene`; `write_clips(..., config=None)` is an optional keyword (API_CONTRACT
  lists three arguments; the CLI and `pba run` pass the checked config). **At stride 1 on runs/r1run: 27,478 clip
  frames, 750,670 trail lines, 0 frames whose joins differ from `45d17d4`'s** (`runs/r2trial/trail_same.py`).
- `pba run`'s keys: `overlay:` and `share:` join the clips' and the share stage's keys and stay out of the tables'
  (`stages.AFTER`); player.py / .js / .css are the report's code (`.css` now counted). `stages.py` is the tables' code,
  so this round's `pba run` on runs/r1run made every stage after the detections again (no new detection).

## A — «Xem lỗi», the guided review (`report/player.py` + .js + .css, 162 / 300 lines)

- Each `li.fix` carries `button.review` ("▶ Xem lỗi · n lần", disabled at 0). `script#moments` (application/json, every
  less-than sign written as the JSON escape u003c) holds per fix, in page order, its player, KPI and moments: each the clip and the one-decimal
  offset its link opens and what the link says (`html.moment_at`, shared with the links). `dialog#review-player`
  (`showModal`) has one `<video>`: moment i plays from max(0, s − 1.5) to s + 1.5, that window twice, then i + 1; it stops
  after the last. `.caption` "i / N · …"; previous / next / `button.slow` (0.5× ↔ 1×, `defaultPlaybackRate` set before a
  new `src`, so kept across clips) / close; keys ←, →, space (pause / play, never pressing a focused button), Esc; a clip
  that finishes loading after the close stays still. Offline (the clips' relative paths, script and style inline),
  hidden in print. The 1.5 s lives once, `player.LEAD_S`, handed to the script as `data-lead-s`.
- Report lines 888 / 900, 3 keys (`keys.py`).
- **Checked by hand** (the browser pane, a local server with byte ranges; runs/r2trial): on QC's fixture page each
  window plays twice (2.5–5.5 s twice, then the next clip, then paused at its end); keys and buttons as above. On
  runs/r1run's page: 1440 × 900 the three fixes end at 512 px (round 1: 476), 390 × 844 the first ends at 587 px (550),
  no page-wide scroll; the moments equal the fixes' links (5 / 5 / 4); a real fix plays from 7.8 s at 1×. diff-reviewer's
  edge case: a window ending in a clip's last 250 ms played once (the last `timeupdate` and `ended` came together); now
  twice (reproduced and fixed in headless Chromium).
- A KPI without evidence moments (a coach's target outside SPEC v2.20's ten) plays its rally clips from 0, as its links
  open them: Question 84.

## B — vertical clips (`report/share.py`, 166 / 250 lines; `share:` top 5, pan_px_per_s 600, smooth_s 0.5)

- `follow_x` as SPEC v2.23. `write_share(out_dir, top=None, config=None)`: the rallies with an overlay clip on disk by
  n_shots (else the clips index's count), then the length rounded to 0.01 s, then the id; each overlay clip read frame
  for frame, cropped to a 9:16 window (608 px of a 1080-px-high clip) and scaled to 1080 × 1920 (H.264 yuv420p, veryfast,
  CRF 20, the clip's audio as AAC); the clip's frames mapped to the source's as `clips.span`; the target the ball's `u`
  (`det` or fitted rows) under a centred median over smooth_s (an odd window), else the players seen; share/index.json
  last; stale clips removed; no partial file on a failure or an interrupt. `pba share DIR [--top N] [--config C]`.
  Beyond API_CONTRACT / SPEC, as `write_clips`: `write_share` takes an optional `config=None` (`pba run` and `pba share
  --config` hand it the checked config; API_CONTRACT lists two arguments, SPEC lists no `--config`).
- `pba run`'s `share` stage runs after the reel, last (after qc: the page and the checks never wait on it or fail with
  it), keyed on `share:` and share.py.
- diff-reviewer found `-shortest` cutting the clip (or failing the stage) when a clip's audio ends early: dropped, with a
  test (audio 1 s shorter, all 91 frames kept).

- **runs/r1run (the gate run's share stage, 122.3 s):** rallies 43, 7, 44, 31, 30 (20, 18, 16, 16, 15 shots; 31 and 44
  tie on shots, 44 longer), 22.61 / 22.07 / 22.96 / 17.17 / 11.95 s, 7.6–13.9 MB, each as many frames as its overlay clip,
  H.264 yuv420p 1080 × 1920 59.94 fps with AAC. The window (recomputed as write_share does, `runs/r2trial/share_check.py`):
  the seen ball inside it on 95 / 100 / 94 / 98 / 92 % of its frames, the players' feet on 47 / 59 / 57 / 60 / 48 % (a
  608-px window of a 1920-px court holds the ball and the players near it, not all four); its largest step 10.0 px a
  frame (the cap, 600 px/s at 59.94 fps), mean speed 279–420 px/s. By eye (a strip of 8 frames of rally 43): the overlay
  (trail, rings, ids, landing marks) inside the window; the broadcast's own scoreboard only where the window reaches the
  top left; the overlay's minimap and "Pha N" panel only at the right edge, cut part-way (Question 85).

## Measure only — the 16 wrong Daytona winners on the frames

`python qc/probes/m3/pub_winner_causes.py runs/r1run …`: right 25 / 41; wrong 16 = last_flight 7, end_call 5, ball_lost
1, no_rally 1, inferred 1, other 1 (QC's numbers). Each looked at on the source video (contact sheets of 8–12 frames, 0.05–0.35 s
apart, cropped around the ball; deleted after reading — frames of a public video). Team letters are the fixture's (the build's map A → A); A = red shirt +
dark shirt, B = grey shirt + white shirt (they change ends).

| point | rally | QC's cause | on the frames | the table |
|---|---|---|---|---|
| 137.0 | 10 | last_flight | A1's drive passes the far white player and ends outside the far right; the near pair tap paddles: **landed in, not returned** (medium: the landing itself not seen; read from the ball's path, the players and the score) | det to 136.37, fit z 0.79 in the air: no bounce |
| 171.7 | 13 | ball_lost | A2's shot (170.02) **out** to the far right, the ball rolling outside the court | its last "contact" (B1 170.85) is no hit; 1 det after |
| 259.1 | 18 | last_flight | B's overhead (~258.2) **into the net**, dropping on B's side; then the dead ball: B1 259.26 bats it, A1 260.38 picks it up | the overhead has no shot row; the dead-ball touches are its last two "contacts" |
| 319.1 | 21 | end_call (double bounce) | A's drop (318.0) **into the net**, sliding to its foot by 318.74; B never touches it; no contact missed | its two "bounces" at y 6.718 and 6.732, 1.2 and 2.7 cm past the net plane (6.706), read on B's side |
| 419.3 | 26 | end_call (net) | play goes on after the called flight: the far dark player (A) hits at ~417.7 after the 417.52 bounce on A's side, B volleys ~418.1, the ball lies on B's side at 419.5: B's volley **into the net** (medium; the table's A contact at 417.23 would then be B's shot or no contact — unclear on these frames) | contacts missed after the 417.52 bounce |
| 462.0 | 28 | last_flight | after its last contact (B2 460.19) B volleys ~460.9 **into the net** by the left post (medium) | that volley has no shot row |
| 478.1 | 29 | last_flight | A1's return flies over the near left sideline into the stands: **out** | det along the flight to 477.76; no bounce (it lands out of view) |
| 565.7 | 34 | last_flight | A1's volley **lands in** on the near court; B digs at it and misses: **not returned** | det to 564.65, fit z 0.60: no bounce |
| 580.7 | 35 | last_flight | A1's volley passes B's white player at head height (may graze him) and drops in on B's side: A's point on the frames, the scoreboard gives B (a kitchen fault by A1 at the net would explain it, not visible): **unclear** | det to 580.15 |
| 612.8 | 37 | end_call (service fault) | the serve is good: A1 returns it (the table's 610.79) over the near left sideline: **out** | the return is in the table; the call is wrong |
| 626.0 | 38 | end_call (double bounce) | A2 hits B1's drop at ~622.5 (**missed contact**); B digs ~623.4 high and the rally goes on past its end (623.56) | bounces 622.22 and 623.56 read as two on A's side |
| 642.9 | — | no_rally | a ~6-s rally (serve ~636.5, net exchanges, to ~642.5) is **not segmented** | no rally 628–645 |
| 804.8 | 46 | last_flight | after its last contact (A1 802.84) four more (803.1, 803.4, 803.7, 803.9), then B's lob over red **lands in deep, not returned** (medium: the landing itself not seen; red turns away, B taps paddles) | the lob's fit reaches its lowest at 804.90 (z −0.003) at x −1.59, y 10.66, about 1.6 m outside the left sideline: no bounce event, and its ground point would call it out |
| 843.2 | 48 | end_call (double bounce) | A's dink (~842.4, **missed contact**) lands just over the net on B's side and dies in front of the white player: **not returned** | its two "bounces" at y 6.836 and 6.813 (11–13 cm on A's side of the net plane) read as two on A's side |
| 869.7 | 52 | inferred | a one-shot point: A's serve (~868.4) **into the net**, back on A's side, the receiver never moves: service fault, B | not segmented; the inferred stand-in at 865.0 (dead time on the frames) gives A |
| 908.5 | 51 | other | after A1's return (905.59) B's third shot (~907, **missed contact**) drops on A's side by the net (~908.0); red does not return it; B taps paddles: **landed in, not returned** | the 907.81 "bounce" is at x −3.41, y 14.23 (off the court); the real one is not in the table |

- **QC's 7 `last_flight` points**, where the ball went after the table's last contact: the table's last contact is the
  rally's last and its flight was not judged in **3** (137.0 landed in, not returned; 478.1 out; 565.7 landed in, not
  returned) — ball.parquet holds none of the three landings (the detector loses the ball in the air, or it lands out of
  view). In **3** the rally's real last contacts are missing, so the table's last flight is not the last (259.1 B's
  overhead into the net, then dead-ball touches read as contacts; 462.0 B's volley into the net; 804.8 four exchanges and
  a winning lob) — no net in ball.parquet (no net event exists), the lob's ground point outside the line. **1** unclear
  (580.7).
- **The 3 wrong double bounces:** a contact was missed in **2** (626.0, A2 at ~622.5; 843.2, A's dink at ~842.4); in
  **1** (319.1) none was: the ball hit the net and its "bounces" at the net's foot were read 1–3 cm on the other side.
- **Across the 16:** a missed contact or a dead-ball touch decides 7 (259.1, 419.3, 462.0, 626.0, 804.8, 843.2, 908.5);
  an unjudged last flight 3; a ball at the net read on the wrong side 1 (319.1); a good serve and an out return read as a
  service fault 1 (612.8); an out the detector lost outside the court 1 (171.7); segmentation 2 (642.9, 869.7); unclear 1
  (580.7). For round 3: Question 86.

## The gate run: `pba run` on runs/r1run, the same inputs

`pba run "…\pirates-daytona\source.mp4" --out runs\r1run --points qc/fixtures/pub/pirates-daytona_points.json --roster
qc/fixtures/pub/pirates-daytona_roster.json --config runs/stage/scorer.yaml` (`runs/r2trial/run_gate.log`): exit 0, the
detections reused, every later stage made again (the tables' code digest includes stages.py), `qc_passed` true.

| stage (s) | analyze | tables | pose | reanalyze | keyframes | clips | reel | report | qc | **share** | total |
|---|---|---|---|---|---|---|---|---|---|---|---|
| after-M7 round 1 (final) | 9,151.6 (reused) | 256.1 | 977.3 | 275.9 | 727.2 | 812.9 | 20.0 | 1.9 | 13.3 | — | 12,236.2 |
| **this round** | 9,151.6 (reused) | 206.7 | 860.7 | 266.0 | 553.8 | 732.9 | 19.4 | **1.6** | 11.8 | **122.3** | 11,926.8 |

This run 2,777 s for 932 s of video (the wall time in `run_gate.log`); the same command again reused all ten stages in
2.2 s (`run_gate_again.log`; run_summary.json now holds that re-run's `this_run_s`, 1.5). The tables are value-identical
to QC's customer run (`runs/stage/pirates-daytona`: players 196,666, ball 31,066, contacts 870, events 570, rallies 52,
shots 301, pose 15,097, technique 2,182 rows; `runs/r1run_logs/vs_stage.py`). The page: trust 52 / 30 / **8** (identity:
rally 52, inferred, no longer sure); fixes A1 K10 .636, B2 K3 4.45 s, B1 K10 .333 (round 1's), each with «Xem lỗi · 5 / 5 /
4 lần», its moments equal to its links; strengths B2 K1, A2 K6, A1 K6 (round 1's); K20 unverified in the four cards; the
film link, the dialog, offline, hidden in print (`runs/r2trial/page_check.py`).

## Guards

- **D-PUB, the reanalyze path** (`runs/r2dpub/guard_run.py`: fresh copies of the three frozen runs with M7 round 4's
  pose and scorer, `pba reanalyze` then `pba keyframes`; `compare.py` against `runs/m7r4/final`): events, contacts,
  players, rallies, ball, shots, technique **byte-identical, 21 / 21**. The pages: trust 60 / 36 / 8 (Orlando), 52 / 30 / **8**
  (Daytona; round 1: 9, rally 52 inferred), 35 / 28 / 5 (women); fixes Orlando B1 K10 .40, B2 K10 .30, B1 K3 3.38 s, Daytona
  A1 K10 .70, B1 K10 .36, B2 K3 3.78 s, women none — round 1's, K20 never one; strengths round 1's.
- **`pub_score` Daytona on the frozen run** (runs/r2dpub/pirates-daytona): end matched **.878**, one rally per point
  **.879**, winner **21 / 41** — unchanged.
- **`test_m4`'s five carried values:** unchanged (Tests).
- **Budgets** (`keys.py`): OK (Tests).
- **The trail at stride 1:** the joins of `45d17d4` on every clip frame of runs/r1run (A0).

## Tests

On the final code (`1861370`):
- QC's `tests/acceptance/test_m7.py`: **39 passed, none skipped**, its Playwright tests included — run with the system
  Python's Playwright pointed at the headless Chromium already on this PC (`runs/r2trial/pw_shell.py`, a local pytest
  plugin; no download, Answer 75). In the venv (no Playwright) 31 passed, 8 skipped.
- Unit: **707 passed** (21 min 11 s; round 1: 693). New or changed: test_report (unverified rows, the moments = the links,
  the player's page parts and escaping, identity without inferred), test_trends (`note`), test_clips (trail limits from
  config and run.json's stride), test_stages (the share stage, `overlay:` / `share:` keys), test_share 8 (commit 2's
  message says 9).
- Acceptance, `-n 6 --dist loadfile` in the venv: **360 passed, 5 failed, 16 skipped** (48 min 53 s). The 5 failures are
  the carried `test_m4` ones with M7 round 4's values (rally count 42 / 43, winner 42 / 43, two-bounce .889, final scores
  [True, False, False] and .333, parity false alarm .167); the skips are test_m7's 8 Playwright tests (run above) and the
  usual 8 (`[OWN]` club footage, M2 auto-mode ids, M3 `train_ball.py`).
- `ruff check .`, `ruff format --check .`: clean. `keys.py`: OK (player 162 / 300; share 166 / 250, 3 keys; overlay 2
  keys; report 888 / 900, 3 keys; clips 441 / 500).

## Not verified here

- QC's Chromium check of the player on 3 fixes and the five vertical clips by eye are QC's; mine: the browser pane and
  headless Chromium (the installed headless shell, `runs/r2trial/pw_shell.py`, a local pytest plugin, not committed).
- The vertical clips' audio by ear; the player on a phone's browser (Safari / iOS) and with a screen reader.
- Question 85 (the window cuts the overlay's minimap and panel) and 86 (round 3's aim) wait for QC.
