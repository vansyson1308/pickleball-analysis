# CURRENT archive — after M7, round 3 (builder log and questions 87–93, verbatim as handed back in `1336850`)

Archived by QC on 2026-12-01 with the after-M7 round-3 verdict (ACCEPTANCE M7 › "After M7, round 3", DECISIONS D39).

## Builder log
_(after M7, round 3 — builder writes here; after-M7 round 2's log and questions 84–86: [`archive/CURRENT_after_m7_round2_2026-11-30.md`](archive/CURRENT_after_m7_round2_2026-11-30.md))_

**After M7, round 3 — version 1.0.0, the app** (A0 `815ddc2`, A `a62a24e`, B `69f94d9`; evidence
[`AFTER_M7_ROUND3_EVIDENCE.md`](AFTER_M7_ROUND3_EVIDENCE.md)). Engine folders unchanged since `b8f52b1` (0 lines).
- A0: Answer 84 (fix links at the rally's start), 85 (share from the plain clip, marks via `overlay.Scene`, "Pha N"
  inside, no minimap; share.py 187 / 320), F-v2-74 (moments' `overlay`, the player plays it, `.title` names the fix).
- A: `run_progress.json` at every stage (atomic, retried, never fatal; `pid`, Q89), keep-awake, version; `pba doctor`
  (112 / 150); `pba app` (700 / 700, 3 keys): 127.0.0.1, Host, token (+ a per-port cookie for the report's clips), 403
  outside the library, the court solved and drawn back (≤ 6 px, Q88), names-only roster.json (Q87), dead runs found.
- B: 1.0.0, `install.ps1` (134 / 200 lines), `requirements.lock` (44 pins, no torch), README (VI), USER_GUIDE_VI,
  CHANGELOG, CI. diff-reviewer: two passes on A and on B, every HIGH / MEDIUM fixed.
- PC: fresh clone → `install.ps1` 0.6 min (uv cache warm), doctor "sẵn sàng" (torch 2.6.0+cu124, GTX 1650, 82 °C,
  libx264, 4 models). The default `%LOCALAPPDATA%` install went into the Claude app's MSIX cache (this session only),
  so the gate's install is `-Dir Documents\Pickleball\PickleballAnalysis`.
- Shortcut start **failed once, cause unknown** (Q92): the owner's double-click opened a console that closed in seconds,
  no app served; from this session the shell hangs on the .lnk. Everything that worked ran inside the Claude app's
  container. The match ran on `pba.exe app`: 36 clicks to the start (paste path, slider, 10 points 1.20 / 2.48 px,
  names), 503.7 s for test.mp4, browser closed and reopened, report / film / 5 share clips play. Stopping the app's
  process left a run going (closing its window not tried).
- torch 2.6.0 vs the measured 2.14.1 on test.mp4: boxes paired ≤ 0.01 px, events equal, metrics ≤ 0.00023 (Q91).
- Guards: D-PUB tables 21 / 21 byte-identical, pages as round 2; pub_score Daytona .878 / .879, 21 / 41; test_m4's five carried values unchanged.
- Tests on `69f94d9`: QC test_m7 + test_app 48 / 48 (none skipped); unit 735; acceptance 368 passed, 5 failed
  (test_m4's carried), 17 skipped (9 Playwright, run above; 8 usual); ruff clean; keys OK.
- Left for QC: `pba app` on port 59199 (url in `Documents\Pickleball\tran\.pba_app.json`); install
  `Documents\Pickleball\PickleballAnalysis`; clone `Documents\Pickleball\r3clone`. Questions 87–93.

## Questions 87–93
87. **Names from the page are not passed as `--roster`.** SPEC v2.24 says a roster from «Trận mới» is "saved as `<id>/roster.json`
   in the format `pba review` writes, passed as `--roster`". A roster entry there carries a box or `foot_uv`, which
   `track/identity` uses as an anchor; names alone have neither, and taking them as a roster would need an engine change.
   1.0.0 saves the names-only `roster.json` (entries with `box`/`foot_uv` null), which the report reads for the names, and
   runs without `--roster` (auto ids A1 … B2; the page states the naming rule: team A the near end at the first rally all
   four play, number 1 each team's own right). That file is not a roster `io/roster.py` accepts ("roster entry needs box
   or foot_uv"): passed to `--roster` by hand (e.g. the review page's `pba reanalyze … --roster roster.json`) it raises.
   Keep this (or under another name, e.g. `names.json`), or should the page also click each player once (an anchor) in
   a later round?
88. **The court's error limit: SPEC's 8 px or the run's 6 px.** `calibrate_from_points` refuses a mean error above
   `calib.manual_max_mean_px` (6.0), so a court between 6 and 8 px that the page accepted would fail at `pba run --points`.
   1.0.0 accepts `mean <= min(8, calib.manual_max_mean_px)` (6 px today), draws the lines back for any error, and saves
   `points.json` only for a court the run takes. Raising `calib.manual_max_mean_px` to 8 re-keys every match's detections
   (calib is a detection section). Accept 6 px for the app, or which?
89. **`run_progress.json` carries `"pid"`.** API_CONTRACT lists `{"version","status","stage","index","of","done","started",
   "elapsed_s","message"}`; 1.0.0 adds `"pid"` (the run's process) so that an app started after the run (a closed app, a
   reboot) tells a run that died from one that works (psutil: a pid now held by a later process is not it), and `started`
   has its UTC offset. Add `pid` to the contract, or move it elsewhere?
90. **Stage keys after 1.0.0.** The tables' code digest covers `stages.py` and `config.py`, both changed for 1.0.0, so a
   match made before 1.0.0 remakes its tables and everything after them on its next run, detections reused (the analyze key
   has no code). On `runs/r1run` that is ~2,775 s for Daytona (pose 861, clips 733, keyframes 554, reanalyze 266, tables
   207, share 122, the rest 33) against 9,152 s of detection. The package's root `__init__.py` (the version) is now out of
   the digest, so a release alone remakes nothing. Moving `run_job`'s orchestration out of the digest (an excluded module)
   would stop later progress or packaging edits from re-keying; worth a later round?
91. **torch for the club: 2.6.0 + CUDA 12.4 (SPEC) or the measured 2.14.1 + CUDA 12.6.** SPEC v2.24 asks for torch CUDA 12.4;
   the newest torch with cu124 wheels is 2.6.0, which install.ps1 installs. Every M7 / D-PUB number so far was measured in
   the builder's .venv on torch 2.14.1+cu126 (the D-PUB guard reuses saved detections, so it cannot see the difference).
   Measured on `data/test.mp4` (8,955 frames) with the same court points under both: every box paired (the same counts,
   corners ≤ 0.01 px, confidences within 0.0001), equal events, contacts and shots; players ≤ 0.01 px / 0.00021 m, 14 of
   958 metrics values differ by ≤ 0.00023 (evidence › torch). One 640 × 360 video. Keep 2.6.0 + cu124, or allow cu126
   (torch 2.14.1, a newer NVIDIA driver) in install.ps1?
92. **The desktop shortcut start failed once, and `pba app` leaves no trace when it does.** The owner's double-click (19:56,
   outside this session) opened a console that closed within seconds; no app served the library, so `pba app` exited or
   crashed before serving. The app writes no log and its console closes, so the cause is lost; everything else in the
   round ran inside the Claude app's container (evidence › On the PC). Should `pba app` (and the shortcut) keep its start
   in a file — e.g. `<library>/app.log`, or the shortcut through `cmd /k` until the first serve — next round, and does QC
   want the double-click retried on a PC outside this session first?
93. **The token also travels in a cookie.** SPEC v2.24 lists the query `t` (pages, files) and `X-PBA-Token` (API). A report
   opened from `/files/…?t=` loads its clips by relative links, which carry no token, so 1.0.0 also sets `pba_t_<port>`
   (HttpOnly, SameSite=Strict, Path=/; by `/` and by a `?t=` file) and accepts it on pages and files, never on the API.
   Accept the cookie, or should the report's clip links carry `?t=` instead (a report change)?
