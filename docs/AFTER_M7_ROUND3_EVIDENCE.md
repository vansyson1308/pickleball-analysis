# After M7, round 3 — evidence (builder, 2026-11-30)

Brief: ACCEPTANCE M7 › "After M7, round 3 — version 1.0.0" (DECISIONS D38), SPEC v2.24. Commits: A0 `815ddc2`, A
`a62a24e`, B `69f94d9` (pushed; this doc and CURRENT in the docs commit).

**Hypothesis:** a coach installs the product once and analyses a match without a terminal (pick the video, click the
court on one frame, start, come back to the page, the film and the clips). No engine change: `git diff --stat b8f52b1..`
on detect/, track/, events/, physics/, metrics/, technique/, calib/ is empty (0 lines).

## A0 — Answers 84–85, F-v2-74 (`815ddc2`)

- **84 (b):** a fix whose KPI has no evidence moments links each rally at its start (`html.rally_start`: `#t=` t_start −
  the clip's start, one decimal, through `moment_at`); its moments are those links.
- **85 (b):** `overlay.draw` split into `draw_marks` (landing marks, trail, ball ring, player rings and ids) and the panel
  and minimap; `share.py` (187 / 320 lines) draws the marks on the plain clip's frames through `overlay.Scene` (the run's
  camera, the trail limits), crops the 9:16 window (`follow_x`), resizes to 1080 × 1920 and pastes the rally's "Pha N"
  panel inside the window at the bottom left; no minimap. Rallies ranked among those with a plain clip. The split is
  pixel-identical for the overlay clips (0 of 1,800 frames differ, the reviewer's check); runs/r1run's share clips remade
  in 108 s, "Pha 43" bottom left, no minimap.
- **F-v2-74:** each moment carries `"overlay"` (the clip's `_ov.mp4` or null); «Xem lỗi» plays `m.overlay || m.clip` (same
  span, same offset); the dialog's `.title` is the card's player label as shown (innerText, the roster name when there is
  one) and its `.what` text — on QC's named fixture page "MINH · Chưa đứng vững khi đối thủ chạm bóng". Links stay plain.

## A — the app, the machine check, the run's progress (`a62a24e`)

- **`pba run`:** `run_progress.json` (`stages.Progress`, tmp + `os.replace`, retried 10 × 0.2 s, never fatal) at every
  stage's start and end; "failed" with the error on any way out once the config loads (not for a refused folder of
  another video, `ForeignOutput`; written for the same video re-saved); `needs_court` on exit 3; `"pid"` and `started`
  with its offset (Question 89). Windows stays awake (`awake.keep_awake`, `SetThreadExecutionState`, released on every
  way out; a no-op elsewhere). `run_summary.json` and the progress record `"version"`. The tables' code digest changes
  once for 1.0.0 (stages.py, config.py); the root `__init__.py` (the version) is now out of it (Question 90).
- **`pba doctor`** (112 / 150 lines): SPEC's JSON keys, `models/MANIFEST.json` (4 models: court_best, ball,person,paddle,
  pretrained yolo26s and yolo26s-pose; the pretrained SHA-256 equal the config's pins), no GPU / ≥ 85 °C / < 20 GB free
  are warnings, exit 0 iff no error. On this PC: see "On the PC".
- **`pba app`** (app/ 700 / 700 lines with page, script and style; 3 keys `library`, `port`, `open_browser`):
  - 127.0.0.1 only; Host must be `127.0.0.1:<port>` / `localhost:<port>`; the token on every request: query `t` (pages,
    files), header `X-PBA-Token` (API), and a cookie `pba_t_<port>` (HttpOnly, SameSite=Strict, set by `/` and by a file
    opened with `?t=`) so a report's relative clip links play — a third carrier SPEC does not list; the API takes only
    the header. A path outside the library, or with a drive, a share or `:`, is 403 (checked before resolving); a
    missing library file 404; `/files` streams with byte ranges (206 / 416).
  - Thư viện trận (rows from run_summary / run_progress; «Mở báo cáo», «Xem cả trận», «Clip chia sẻ», «Mở thư mục»,
    «Tiếp tục» on failed — a run again — and on needs_court — the court step of the same match, detections reused).
    Trận mới (OS dialog or a pasted path; a frame by slider; report/court.js; `calibrate_from_points` drawn back with
    mean / max; «Dùng sân này» when n ≥ `court.min_kps` and mean ≤ min(8 px, `calib.manual_max_mean_px`) = 6 px today,
    Question 88; `points.json` saved only then; names → names-only `roster.json`, not `--roster`, Question 87; the page
    states the A/B, 1/2 rule). Đang chạy (stages, elapsed from `started`, the estimate from the latest finished run).
  - A match folder is never reused for another video (409 on court and run), nor while it runs; a run whose process ended
    shows failed (its own process, else the progress's pid — a pid now held by a later process is not it); `--points`
    only when `points.json` exists; ids cut to 80 characters. The run starts in its own process group with a console of
    its own and no window (`CREATE_NO_WINDOW`: its ffmpeg children open no windows), so stopping the app leaves it
    (tested by stopping the app's process, "On the PC"; closing its console window not tried). The cookie as a third
    token carrier is Question 93.
  - Unit tests: test_app_server (12), test_stages (+6: progress, failures before a stage, a refused folder, a refused
    write, keep-awake), test_awake (3), test_doctor (4).
- diff-reviewer: two passes. Fixed from the first: the re-key note, the id reused across videos, `DETACHED_PROCESS`
  console windows, a progress write able to kill a run, failures outside a stage, frozen elapsed time, long names, the
  dead 8 px rule; from the second: a failed re-solve overwriting a good `points.json`, a same-video key change failing
  silently, `psutil` undeclared, needs_court sending the coach to a new folder, a config typo marking a done match failed.

## B — packaging (`69f94d9`)

- Version 1.0.0 (pyproject, `__version__`, `pba --version` → `pba 1.0.0`). `config._home()`: `$PBA_HOME`, else the
  checkout, else the folder around the `.venv` that runs the package (detect/models.py and checks.py take it from config).
- `requirements.lock`: 44 pins, torch / torchvision left out; resolved for Python 3.10 with torch 2.6.0's own
  dependencies (sympy 1.13.1, …), the other engine libraries held to the .venv's versions (ultralytics 8.4.203, opencv
  5.0.0.93, numpy 2.2.6, pandas 2.3.3, …); the Windows x64 and Linux x64 compiles gave the same pins (`Compare-Object`:
  none differ). The header holds the recipe.
- `install.ps1` (134 code lines / 200, UTF-8 with BOM, Constrained Language safe): refuses while anything runs from its
  .venv; uv (winget, else Astral after asking); Python 3.10 .venv in `-Dir` (default `%LOCALAPPDATA%\PickleballAnalysis`,
  made absolute); torch 2.6.0 +cu124 when `nvidia-smi` answers, else +cpu; the lock; the checkout non-editable; the
  program's models from the source and the pretrained ones through the package's own `ensure_pretrained` (config's URL,
  SHA-256 pins, pickle scan), every manifest entry checked; ffmpeg via winget; the shortcut; `pba doctor`, red ending on
  an error.
- README.md (Vietnamese, for the club; no image, no `pba gui`), docs/USER_GUIDE_VI.md, CHANGELOG.md, CAMERA_SETUP (the
  app's court step). CI (`.github/workflows/ci.yml`): pull requests to main and by hand; Python 3.10, CPU torch, the
  lock, ffmpeg, Playwright Chromium; ruff, tests/unit, QC's test_m7 + test_app, `bash -eo pipefail`, failing on a skip.
- diff-reviewer: two passes. Fixed: the torch claim in the lock header (Question 91), update over a running app,
  6 px / 8 px in the guide, needs_court advice, the A/B 1/2 rule (team B's right is the camera's left), the red ending,
  "Cảnh báo" / "LỖI", the trust line first, the FAQ's full path, camera placement, the model URL duplicated (now the
  package's own download), a relative `-Dir`, CI's pipe swallowing pytest's exit code.

## On the PC

- **Free disk:** C: 99.7 GiB before the round's runs; 93.8 GiB just before the fresh install (doctor, 10⁹ bytes: 100.5 GB
  at the library) — above the brief's 15 GB.
- **Fresh clone** of v2 from GitHub (`69f94d9`) into `Documents\Pickleball\r3clone`: 0.1 min.
- **`install.ps1`, default folder:** 0.5 min (uv cache warm: torch 2.6.0+cu124 was downloaded once by a trial install from
  the working tree, 7.0 min), exit 0 — but this session's PowerShell runs inside the Claude desktop app's MSIX container,
  whose writes to `%LOCALAPPDATA%` go to `AppData\Local\Packages\Claude_…\LocalCache` (5.18 GB there): seen from the
  real desktop the shortcut's target did not exist. Removed; a coach's PowerShell is not in that container.
- **`install.ps1 -Dir C:\Users\MSI\Documents\Pickleball\PickleballAnalysis`** (fresh folder, the gate's install): 0.6 min,
  exit 0. `pba doctor`: "Phiên bản: pba 1.0.0 · Python 3.10.6" · "torch 2.6.0+cu124 · GPU: NVIDIA GeForce GTX 1650 with
  Max-Q Design (4.0 GB)" · "Nhiệt độ GPU: 82 °C" · ffmpeg / ffprobe (chocolatey) · "Bộ mã H.264 (libx264): có" · the four
  models "đúng" (the pretrained two downloaded by `ensure_pretrained`) · "Ổ đĩa trống ở thư viện: 100.5 GB" · "Kết quả:
  sẵn sàng." Shortcut "Pickleball Analysis" → `…\PickleballAnalysis\.venv\Scripts\pba.exe app`, minimised.
- **The shortcut start — failed once, cause unknown (Question 92).** The owner's double-click on the real desktop at
  19:56:43 opened a console that closed within seconds, and no app served the library then (the instance file appeared
  only at 20:00:12, from the app started below) — so `pba app` exited or crashed before serving; it writes no log and its
  console closes, so the reason is lost. From this session, opening the .lnk through the shell (Invoke-Item,
  Start-Process, explorer) hangs before any process starts (a Windows prompt this session cannot see or answer); on the
  first, container install the same Invoke-Item started the app in 1.4 s. **Everything that worked below ran inside the
  Claude app's container** (this session's PowerShell): the installs' doctor, the app, the match, the torch run. The
  match runs on the installed `pba.exe app` started directly.
- **A new match on `data/test.mp4`** (the in-app browser pane, 1280 × 900; the app's own browser tab opened as well):

  | time | what | clicks |
  |---|---|---|
  | 20:00:19 | the app up (`pba.exe app`, port 59199) | — |
  | | «Trận mới»; the path pasted; «Mở» (640 × 360 · 4 phút · 29.97 khung/giây) | 3 |
  | | the slider to 120 s, «Dùng khung này» (frame 3596), back to 10 s, «Dùng khung này» (frame 300) | 4 |
  | | 10 points (each: the frame, then the loupe; 4 names chosen from the list): preview 0.59 px | 24 |
  | | «Giải sân»: lines drawn back, mean 1.20 px, max 2.48 px, 10 points; «Dùng sân này» | 2 |
  | | names A1 Minh, B2 Lan; «Phân tích» | 3 |
  | 20:02:26 | the run started (`2026-11-30_test`; points.json, names-only roster.json) | — |
  | 20:02:50 | the browser closed | — |
  | ~20:04 | reopened: the library row «đang chạy · 1 phút»; «Xem tiến độ»: ▶ the detection stage, «Đã chạy 1 phút» | 1 |
  | 20:10:50 | done: 503.7 s for 298.8 s of video — analyze 402.2, pose 17.6, reanalyze 51.4, keyframes 2.1, clips 7.1, reel 1.6, report 0.5, qc 2.6, share 15.3; qc passed | — |
  | | «Mở báo cáo»: trust 5 / 5 rallies read clearly, identity sure 0 / 5; no fix (each KPI under 10 measurements: «—»); the roster's names on the page; its 27 clip links play (cookie); «Xem cả trận»: 22.2 s, 640 × 360; «Clip chia sẻ» × 5: 1080 × 1920, 3.6–5.2 s, the overlay's marks; a range request 206 | 3 |

  36 clicks from the library to the start, the slider check included; about 2 minutes of it, most of it the tools'
  latency. The OS file dialog («Chọn video…») was not used: the owner declined this session control of its window.
- **Stopping the app during a run** (the first, container install, since removed; its match folder was deleted with
  it): `Stop-Process` on the app's `pba.exe` took the app's process tree with it; the run's two processes went on (its
  progress kept "running"), then were stopped by hand. Closing the minimised console window itself — what a coach does —
  was not tried.
- **Left running for QC:** the app on port 59199 (its url and token in `C:\Users\MSI\Documents\Pickleball\tran\.pba_app.json`),
  library `C:\Users\MSI\Documents\Pickleball\tran` (match `2026-11-30_test`), install
  `C:\Users\MSI\Documents\Pickleball\PickleballAnalysis`, source clone `C:\Users\MSI\Documents\Pickleball\r3clone`.
- Sources: `runs/r3trial/install_trial_worktree.out` (7.0 min), `clone_install_default.out` (clone 0.1 min, the default
  install), `install_fresh.log`, `install_fresh_docs.log`; the 5.18 GB container cache, the 1.4 s start, the 0.59 px
  preview, the reviewer's 0 / 1,800 frames and the Windows / Linux lock compare are this session's command output, not
  saved logs.

## torch 2.6.0 + cu124 against the measured 2.14.1 + cu126 (Question 91)

The same `pba run` of `data/test.mp4` (298.8 s, 8,955 frames) with the same `points.json`: the app's match above (the
fresh install, torch 2.6.0+cu124 / torchvision 0.21.0) against `runs/r3trial/t214` (the builder .venv, torch 2.14.1+cu126
/ torchvision 0.29.1; no roster.json), compared by `runs/r3trial/torch_compare.py` and `torch_cols.py`:

| | 2.6.0 + cu124 | 2.14.1 + cu126 | difference |
|---|---|---|---|
| person boxes | 48,400 | 48,400 | every frame the same count; all paired; corners ≤ 0.010 px; 11 confidences differ by 0.0001 |
| ball boxes | 8,542 | 8,542 | the same; corners ≤ 0.010 px; 8,025 confidences differ, ≤ 6.5·10⁻⁶ |
| paddle boxes | 60 | 60 | the same; corners 0 px; 1 confidence differs by 0.0001 |
| events (hit / bounce / rally_end) | 10 / 9 / 5 | 10 / 9 / 5 | equal tables; contacts (108) and shots (10) equal |
| players (22,736 rows) | | | u ≤ 0.005 px, v ≤ 0.01 px, x ≤ 0.000015 m, y ≤ 0.00021 m, speed ≤ 0.00034 m/s, conf (22 rows) ≤ 8.9·10⁻⁵ |
| ball (1,923), rallies (5), pose (189), technique (69) | | | ball conf ≤ 4.3·10⁻⁶; identity_conf at 10⁻¹⁴; 8 pose rows ≤ 0.01 px; one technique value ≤ 0.0005 |
| metrics.json | | | 14 of 958 values differ, ≤ 0.00023 (K15 distance 218.5757 / 218.5754 m) |
| qc | passed | passed | |

So on this video the two torches give the same detections to 0.01 px and the same events; the tables differ only in
float rounding. One video, 640 × 360, one GPU: not a proof for 1080p club footage. The stage times are not comparable
(the 2.14 run shared the PC with the full acceptance suite).

## Guards

- **Engine:** `git diff --stat b8f52b1..` on the seven engine folders: empty.
- **D-PUB** (`runs/r3dpub/guard_run.py`: fresh copies of the frozen runs with M7 round 4's pose and scorer, `pba
  reanalyze` then `pba keyframes`, one clip after another; `compare.py` against `runs/m7r4/final`): events, contacts,
  players, rallies, ball, shots, technique **byte-identical, 21 / 21**. Pages: trust 60 / 36 / 8, 52 / 30 / 8, 35 / 28 / 5;
  fixes Orlando B1 K10 .40, B2 K10 .30, B1 K3 3.38 s, Daytona A1 K10 .70, B1 K10 .36, B2 K3 3.78 s, women none; strengths
  as round 2. Reanalyze 1,284.7 / 911.4 / 540.1 s, keyframes 878.7 / 658.6 / 652.9 s (the keyframes ran beside the
  installs and the app's run: not idle times). The guard started on `a62a24e` with B's version and config edits arriving
  during it; neither file changes a table.
- **`pub_score` Daytona on this round's reanalysed copy of the frozen run** (runs/r3dpub/pirates-daytona): end matched **.878**, one rally per point
  **.879**, winner **21 / 41** — unchanged; GATE round 8 PASS.
- **`test_m4`'s five carried values:** unchanged — rally count 42 / 43, winner 42 / 43, two-bounce .889, final scores
  [True, False, False] and .333, parity false alarm .167 (Tests).
- **Budgets** (`keys.py`): OK — app 700 / 700, 3 keys; doctor 112 / 150; share 187 / 320, 3 keys; report 896 / 900, 3 keys.

## Tests

On `69f94d9`:
- QC's `tests/acceptance/test_m7.py` and `test_app.py`: **48 passed** (40 + 8), none skipped, on `69f94d9`
  (`runs/r3trial/test_m7_app_playwright_69f94d9.log`; the system Python's Playwright pointed at the headless Chromium on
  this PC, `runs/r2trial/pw_shell.py`, a local pytest plugin).
- Unit: **735 passed** (11 min 50 s, `-n 6`).
- Acceptance, `-n 6 --dist loadfile` in the venv: **368 passed, 5 failed, 17 skipped** (42 min 50 s; round 2: 360 / 5 /
  16). The 5 failures are the carried `test_m4` ones above; the skips are the 9 Playwright tests (test_m7 8, test_app 1;
  run with Chromium above) and the usual 8 (`[OWN]` club footage 5, M2 auto-mode ids 2, M3 `train_ball.py` 1).
- `ruff check .`, `ruff format --check .`: clean.

## Not verified here

- The desktop shortcut started by a double-click: it failed once (above, Question 92); the OS file dialog (control
  declined); closing the app's console window during a run.
- Anything outside the Claude app's container: every install check, app run and match above ran in this session's
  PowerShell, whose AppData writes the container redirects.
- The suites in the lock's environment: tests/unit and the acceptance suite ran in the builder .venv (torch 2.14.1; five
  lock pins differ there: certifi, charset-normalizer, markupsafe, packaging, sympy 1.13.1 / 1.14.0); the installed
  environment ran `pba doctor` and one match. CI runs the suites on the lock.
- install.ps1 on a PC without uv (winget / Astral), without ffmpeg (winget; whether an app started from the shortcut sees
  the new PATH), without an NVIDIA card (the CPU torch path), and an update refused over a running app.
- Keep-awake under Modern Standby; the GPU temperature warning (82 °C here, below 85).
- CI on GitHub: reported with the pull request.
