# After M7, round 4 — evidence (builder, 2026-12-01)

Brief: ACCEPTANCE M7 › "After M7, round 4 — the report on the owner's design" (DECISIONS D39), SPEC v2.25, F-v2-75.
Commits: A0 `1ab7631`, A `3831757`, B `ff766f9`, print fix `c96ab03`, release `b7bd296` (pushed; PR
[#2](https://github.com/vansyson1308/pickleball-analysis/pull/2) v2 → main "Pickleball Analysis 1.1.0", not merged);
this doc and CURRENT in the docs commit after them.

**Hypothesis:** the coach and the club get the owner's report (`qc/design/report_v2_prototype.pdf`), on screen and
printed, with every number, link and check of 1.0.0 unchanged. No engine change: `git diff --stat e3f672c..` on
detect/, track/, events/, physics/, metrics/, technique/, calib/, pipeline.py and config/ is empty (0 lines).

## A0 — Answers 87–93 (`1ab7631`)

- **87:** the app's names go to `<id>/names.json` (`{"A1": name, …}`, A/B ids only, empty names dropped, cleared names
  remove it); never `--roster`, no names-only `roster.json`. The report reads it as a roster's names (roster.json, then
  names.json, then the proposal); it is in the report stage's key.
- **88:** «Dùng sân này» needs mean ≤ `calib.manual_max_mean_px` (6 px), the run's own limit. **89:** `pid` kept.
- **90:** the run's orchestration (`run_job`, `Progress`, `ForeignOutput`) is `pickleball_analysis/runner.py`, outside
  the tables' code digest (with cli, doctor, awake, the root `__init__`, gui/, label/, app/). See "The one re-key".
- **92:** `<library>/app.log` (rotating at 1 MB): the start with the url without its token, the stop (also when the
  console window closes), every traceback. An error before serving keeps the console open ("Nhấn Enter để đóng.",
  EOF-safe); a second start prints "Ứng dụng đang chạy: …", waits 3 s, exit 0. **93:** the cookie stays.

## A — the report on the owner's design (`3831757`)

- **Order** (SPEC v2.25): `header.cover` (h1 "Báo cáo rematch Pick", "Pick" green; the subtitle with its green rule;
  `.meta` "Video: <file> · Thời lượng: m:ss · đánh đôi · Đội A: <names> — Đội B: <names>"; `a#xem-ca-tran` when the film
  exists; `report/cover.svg`, the project's own isometric court, paddle and ball, no video imagery; `nav.toc` one link
  per section in order), then tom-tat (`#trust` first, the score card, the rally strip `.strip` with `data-winner`
  A / B / none and `title` "Pha N", the teams' bars), can-sua (the fix cards, "Cách chọn 3 điều này" a card), diem-manh,
  cau-thu (the 2 × 2 cards, then "Cách đo"), doi-hinh (K3 and K6 bars per player with the target's tick), cu-danh,
  giao-tra, loi, bong-bong-tang-toc, ban-do-nhiet, pha-bong, ky-thuat (stacked bars of the two most decided checks,
  then "Khung hình kỹ thuật"), chat-luong. No `<details>`; every v2.19–v2.24 hook kept (QC's test_m7 42 / 42).
- **Look:** `report/report.css` (265 / 600 lines, comments dropped when inlined): the prototype's tokens of SPEC v2.25
  (team B text #006d8c), cards, bars, the strip, tables, maps; Open Sans 400 / 600 / 700 / 800 (latin, latin-ext,
  vietnamese) and Noto Sans Mono 400 from @fontsource 5.x, base64 WOFF2 (`report/fonts/`, `OFL.txt` for both). On screen
  at 1440 px the cover is QC's ≤ 420 px band; at 390 px one column. `trends.html` takes the same style (printed: the
  title and its first KPI on page 1, header "Xu hướng chỉ số").
- **Print** (Chromium «Lưu dưới dạng PDF»): `@page 960pt 540pt` (margin 54 / 44 / 30 pt), the running header "Báo cáo
  rematch Pick" left and `counter(page, decimal-leading-zero)` right over a rule, the 4 pt gradient foot in the bottom
  margin boxes, the cover page 1 without the header, each section and part from a new page, rows never split, table
  headers repeated, `print-color-adjust: exact`; buttons, the contents and the player hidden. Keyframes are printed
  whole (portrait, `object-fit: contain`) beside their caption, 4 × 3 to a page. A Chromium quirk (the next section's
  5 px green bar painted again in the previous page's bottom margin) is avoided by a half-point margin on `.head`.
- **Budgets:** html.py + sections*.py 961 / 1,000 (keys.py), 3 report keys, no new config key.
- **Stage ownership:** `STAGE_CODE["report"]` owns its styles, its drawing and its fonts by pattern (`report/*.css`,
  `report/*.svg`, `report/fonts/*.woff2`; `.woff2` now hashed), so a later stylesheet, drawing or font never touches
  stages.py or the tables' key (a new `report/*.js`, `.json` or `.html` is still the tables' code, by design). Digests now: tables `362d918e86eb9082`, clips `22ef9f554981099f`, reel `4ee01945096ad5f1`, share
  `9cb573afb648fe30` (clips / reel / share unchanged by A), report `0b2c2a0b79134e52` (at `b7bd296`).
- **Unit tests:** the eight that pinned v2.21's structure retargeted to v2.25 (section order, no details, the method
  card, `#trust` first in tom-tat, the inline fonts allowed as `data:` URLs — QC's own offline regex —, report.css
  instead of the old inline CSS); new: the bars / stacked bars / one scale, the cover (names from names.json, toc order,
  no film link without the film, the drawing inline without a namespace), the technique charts (no chart for a check
  nobody was measured on), the report's asset ownership and every STAGE_CODE entry matching a file.
- diff-reviewer: two passes. Fixed from the first: stages.py re-keying the tables a second time (now pattern ownership,
  the re-key stated below), the fonts in no digest, printed keyframes cropped to 30 %, missing tests, empty technique
  charts drawn as "0 / 0 / 0", trends' empty first page, a legend colour, stale docstrings, a dead class, shadowed
  names; the second: nothing blocking (a docstring fixed).

## B — the app (`ff766f9`)

- The report's tokens and Open Sans: `page.py` writes the @font-face rules to `/fonts/<file>`; the server serves only
  names of the subset pattern that exist in `report/fonts/` (404 otherwise, no 500), under the page's token or cookie
  (403 without).
- The court step: one frame picker (the slider, «Dùng khung này»), the clicker and its loupe, the solved lines, «Dùng
  sân này». The clicker stays the review page's `report/court.html` / `court.js`, which are the tables' code: touching
  them would re-key every match's tables, so they are untouched. `app.css` hides their review-only parts (the "0. Sân"
  title and its points.json note, the frame list and «Mở video gốc» file box, the frame number and seek buttons, the
  overlay note, the auto points, «Mở points.json», "Sau khi lưu", "Camera đang dùng"); `page.py` (`APP_WORDS`) says
  their review sentences in the app's words («Giải sân», "Bấm «Giải sân» để giải camera.", "Chọn khung khác bằng thanh
  trượt.", "chưa giải sân được"); a unit test pins that each replaced sentence is still in `report/court.*`.
- `input#video-path` with `button#video-open`; the library row "Clip chia sẻ:" then «1» … «5».
- app/ 787 / 800 lines, 3 keys. Unit tests: test_app_server 18 (new: the fonts route, the app's words). A Chromium
  check of the new match after opening data/test.mp4: the four weights loaded from /fonts/, no failed request, none of
  "points.json", "Mở video gốc", "Camera được giải khi chạy lại" visible; hidden controls take no keyboard focus
  (reviewer).
- diff-reviewer: nothing blocking; fixed: the two rewrites untested (moved from the browser to page.py, tested), a
  missing font's 500, "không thể lưu" still said.

## Print fix (`c96ab03`)

Chrome's dialog starts with "Đồ họa nền" (background graphics) off; the page margin boxes do not inherit
`print-color-adjust` from `body`, so the foot and the page tint did not print. Measured with Playwright's `page.pdf`
(background off) on runs/r1run (`runs/r4trial/print_dialog.txt`): before the fix the foot on 0 / 21 pages and white
margins; with `exact` on `html` too, 21 / 21 and the tint. The cover's header boxes are `content: ""` (not none) so
that the browser's own header does not take the cover's top margin (seen in the release reviewer's DevTools run, not
saved). With the browser's headers and footers on and Chrome's templates passed explicitly, Chromium prints the page's
address on every page, before and after the fix (the page opened as `file://…/report.html?t=SECRET`; whether the query
is printed whole was not checked, so the app's token in a printed address is inferred): the coach's docs say to
untick "Đầu trang và chân trang" (Question 96). Chrome's and Edge's own print dialogs were not tried.

## Release 1.1.0 (`b7bd296`)

pyproject, `__version__`, `pba --version` and CHANGELOG's top "## 1.1.0 — 2026-12-01"; README and USER_GUIDE_VI for the
new report and the share row; CI installs `pypdf==6.21.3` (test_m7's print test needs it; CI fails on a skipped test).
The docs commit rewords CHANGELOG's printing line: Chrome (Edge has the same engine), since only Chromium was run.

## Answer 91 — torch 2.6.0 + cu124 on Daytona (measured, not committed)

The installed program (`Documents\Pickleball\PickleballAnalysis\.venv`, torch 2.6.0+cu124, run from its own folder so
the installed package ran) detected Daytona's first 180 s from the source already on this PC (no download): `pba analyze
--end 180 --no-video --no-report`, the frozen run's settings (coco persons, imgsz court 640 / objects 1,280 / persons
960, batch 8, fp32 on the GTX 1650), 10,789 frames at 7.74 fps (1,445 s). Against the frozen run's detections of the
same frames (made 2026-11-12 with the builder .venv, torch 2.14.1+cu126 today; the frozen run.json records no torch
version), frame by frame (`runs/r4trial/a91_compare.py`, output `a91_detections.txt`):

| kind | boxes 2.6 / 2.14 | frames with the same count | paired (≤ 8 px) | largest corner difference | confidence |
|---|---|---|---|---|---|
| persons | 160,541 / 160,541 | 100 % | 100 % (159,773 identical) | 0.01 px | ≤ 1.0e-4, mean 0.6514 both |
| balls | 31,507 / 31,507 | 100 % | 100 % (31,503 identical) | 0.01 px | identical, mean 0.3624 |
| paddles | 88 / 88 | 100 % | 100 % (all identical) | 0 | identical, mean 0.4271 |

Court keypoints on the 17 frames both ran the court model: ≤ 0.001 px apart. The 0.01 px are the detections' two-decimal
rounding. The new frames spliced into a copy of the frozen run, reanalysed as the D-PUB guard does (its points, scorer
config and roster): the 13 rallies that end inside the 180 s hold **135 / 135 events identical** (type, player, frame;
0 moved, 0 only on one side), each with the same winner, end reason and shot count (`a91_events.txt`); over the whole
match the tables keep their row counts and the 582 events their type, player and frame; the largest differences
(`a91_tables.txt`): players x / y 6e-5 m, speed 2.1e-4 m/s, u / v 0.01 px, conf 5e-5; ball u / v 0.005 px, x / y / z
4e-6 m; events x / y / z 2e-6 m and `attrs` text in 5 events; contacts v 1e-4 px (1), conf 0.002 (2) and `evidence`
text in 6; shots
2e-6 m and confidence 0.002 (1); rallies `identity_conf` text in 10. Pose and appearance were the frozen run's inputs.

## D-PUB guard and gates

- **D-PUB guard** (`runs/r4dpub`: fresh copies of the frozen runs with M7 round 4's pose and scorer config, `pba
  reanalyze --points --config [--roster]`, then `pba keyframes`, one clip after another): **21 / 21 tables
  byte-identical** to `runs/m7r4/final` (events, contacts, players, rallies, ball, shots, technique, each clip); the
  pages' fixes, strengths and trust attributes read as round 3's. Times under load (the acceptance suite ran beside):
  reanalyze 2,313 / 1,190 / 602 s, keyframes 1,182 / 736 / 483 s (Orlando / Daytona / women; round 3 1,285 / 911 / 540
  and 879 / 659 / 653). players.parquet sha256 unchanged (458AE1E7…, F764A1CE…, 04A318C5…).
- **pub_score Daytona** (runs/r4dpub/pirates-daytona): end matched **36 = .878**, one rally per point **29 = .879**,
  winner **21 / 41** — unchanged; GATE round 8 PASS.
- **`test_m4`'s five carried values:** unchanged — rally count 42 / 43, winner 42 / 43, two-bounce .889, final scores
  [True, False, False] and .333, parity false alarm .167.
- QC's `test_m7.py` + `test_app.py` at `b7bd296`: **53 / 53** (42 + 11), none skipped (`runs/r4trial/qc_m7_app_head.txt`;
  system Python's Playwright pointed at the headless Chromium 1248, `runs/r2trial/pw_shell.py`; Windows needs
  `PYTHONUTF8=1` for one test, Question 94).
- Unit at `b7bd296`: **744 passed** (9 min 44 s, `-n 6`; `runs/r4trial/unit_head.txt`). Acceptance, `-n 6 --dist loadfile` in the repo .venv at `b7bd296`: **371 passed, 5
  failed, 19 skipped** (50 min 26 s under the guard's load; round 3: 368 / 5 / 17). The 5 failures are the carried
  `test_m4` ones above; the skips are the 11 Playwright tests (test_m7 9, test_app 2; run with Chromium above) and the
  usual 8 (`[OWN]` club footage 5, M2 auto-mode ids 2, M3 `train_ball.py` 1). A first run with the system Python
  instead gave 4 more failures of its own: its ultralytics cannot load the court model (test_m0's three CLI fixtures,
  test_m1's broadcast reprojection) — environment, not code; the .venv run above is the gate.
- `ruff check .`, `ruff format --check .`: clean. `keys.py`: OK (report 961 / 1,000, report.css 265 / 600, app 787 / 800,
  share 187 / 320, doctor 112 / 150).
- **For QC's eye:** runs/r1run's report re-rendered at `b7bd296` (report stage only, 3.1 s): `report.html` **459,050
  bytes** (the fonts inlined); printed with Chromium (Playwright `page.pdf`, QC's way) to `runs/r1run/report_print.pdf`
  (not committed; `runs/r4trial/r1run_print.txt`): **21 pages**, all 960 × 540 pt: 01 cover, 02 tom-tat, 03 can-sua,
  04 diem-manh, 05–06 cau-thu, 07 Cách đo, 08 doi-hinh, 09 cu-danh, 10 giao-tra, 11 loi, 12 bong-bong, 13
  ban-do-nhiet, 14–15 pha-bong, 16 ky-thuat, 17–18 keyframes, 19–21 chat-luong. The prototype has 19: its "Điều đang
  làm tốt" shares page 3 with the fixes, where SPEC's "each section from a new page" gives it page 04, and its four
  player cards fit page 4 with 8 rows each, where 1.0.0's targets give 10 (pages 05–06). Its keyframes (2 pages) and
  Chất lượng dữ liệu (3) match.
- **The install** (`Documents\Pickleball\PickleballAnalysis`) updated as README § 6 says: `install.ps1 -Dir … -Yes`
  from a `git archive` of `b7bd296` (as a downloaded zip): pickleball-analysis 1.0.0 → 1.1.0, torch 2.6.0+cu124 kept,
  the models checked, the shortcut rewritten, `pba doctor` "Kết quả: sẵn sàng" (0.8 min). Round 3's clone
  `Documents\Pickleball\r3clone` deleted (the install no longer comes from it).
- CI on PR #2: running when this doc was committed (see "Not verified" and the hand-back message).

## The one re-key

A match analysed with 1.0.0 remakes its tables and every stage after them once on its next run in 1.1.0: A0 moved the
orchestration out of stages.py and A made the report own its assets by pattern; both are edits of stages.py, which is
the tables' code (QC's split: config.py and stages.py stay in). The detections are reused; the tables come out
byte-identical (the D-PUB guard). After 1.1.0 a change to runner.py, the app, the report's styles, drawing or fonts
remakes no table (runner.py and the report's assets are unit-pinned in test_stages; the app's exclusion is in the
code, not yet pinned by a test).

## Windows notes

- QC's `test_v2_25_app_log_and_reuse` passes on Windows only with `PYTHONUTF8=1` in the parent pytest: the child's
  UTF-8 output ("Ứng dụng đang chạy") is decoded as cp1252 otherwise (Question 94). CI (Linux, `PYTHONUTF8: "1"`) is
  not affected.
- The builder's Claude session runs in an MSIX container whose `%LOCALAPPDATA%` writes are virtualised: the club's
  install on this PC is `Documents\Pickleball\PickleballAnalysis` (as in round 3).

## Not verified

- Printing from the real Chrome / Edge print dialog on the owner's desktop (here: Chromium headless shell 1248 through
  Playwright's `page.pdf` with the CSS page size, as QC's test does, with and without background graphics and with
  injected header / footer templates).
- CI on PR #2 (the pinned tools on Linux, pypdf included): not finished when this doc was committed.
- The new app on the owner's desktop through the shortcut (here: the server in a thread and Chromium).
