# After M7, round 5 — evidence (builder, 2026-12-03)

Brief: ACCEPTANCE M7 › "After M7, round 5 — the print as the prototype; release 1.1.1" (DECISIONS D40), SPEC v2.26,
F-v2-76, Answer 96. Commits: A `c764e7e`, B `1a1acc2`, release `286f57d` (pushed; PR
[#3](https://github.com/vansyson1308/pickleball-analysis/pull/3) `v2` → `main` "Pickleball Analysis 1.1.1", not merged);
this doc and CURRENT in the docs commit after them.

**Hypothesis:** the printed report is the owner's prototype (`qc/design/report_v2_prototype.pdf`) page for page, and no
address the user sees in the browser holds the session token. No engine change: `git diff --stat 68c743d..` on detect/,
track/, events/, physics/, metrics/, technique/, calib/, pipeline.py and config/ is empty; no QC path changed.

## A — the print (`c764e7e`)

**Type.** The prototype's sizes are its CSS px at 0.75 pt each (66 pt = 88 px, 24 = 32, 12.8 = 17, 9.8 = 13, 9.4 =
12.5, 8.2 = 11), read page by page with QC's pypdf visitor (`runs/r5trial/sizes.py`). The print rules now set them in
pt; on runs/r1run's print 18 of the 19 pages have exactly the prototype's set of sizes, and page 4 adds one, 6.9 pt for
"chưa kiểm chứng" (K20's unverified row, which the prototype's targets did not have) (the reviewer's comparison):

| Text | 1.1.0 | 1.1.1 | prototype |
|---|---|---|---|
| cover title / subtitle / meta | 54 / 16 / 9 | 66 / 18.8 / 9.8 | 66 / 18.8 / 9.8 |
| section title, "Cách đo", keyframes' title | 22 | 24 | 24 |
| running header and page number | 7.5 | 8.2 | 8.2 |
| rally list, data-quality table | 8 | 9.4 | 9.4 |
| player cards: name / rows / target / count | 15 / 9.8 bold / 8.2 / 6.9 | 12.8 / 8.6 / 7.9 / 6.8 | 12.8 / 8.6 / 7.9 / 6.8 |
| fixes: figure / title / eyebrow | 20 / 11.2 / 8.2 | 20.2 / 11.2 / 8.2 | 20.2 / 11.2 / 8.2 |
| "Theo đội", "Điều đang làm tốt" | 12 / 22 | 16.5 / 16.5 | 16.5 / 16.5 |

The 1.1.0 column is computed from 1.1.0's print rules (`git show b7bd296:pickleball_analysis/report/report.css`). The
page's content area is the prototype's too (`@page` margin 50 / 44 / 22 pt, was 54 / 44 / 30).

**Pages.** runs/r1run (Daytona, report stage only) printed with Chromium (`page.pdf`, the CSS page size, backgrounds,
as QC's test): **19 pages** (1.1.0: 21), the prototype's map page for page — 01 cover, 02 tom-tat, 03 the fixes,
"Điều đang làm tốt" and "Cách chọn 3 điều này", 04 the four player cards, 05 Cách đo, 06 doi-hinh, 07 cu-danh, 08
giao-tra, 09 loi, 10 bong-bong, 11 ban-do-nhiet, 12–13 pha-bong, 14 ky-thuat, 15–16 keyframes, 17–19 chat-luong.
`check_print_like_prototype()` (QC's, `tests/acceptance/test_m7.py`): **0 findings** (1.1.0's print 50, the
prototype's PDF 0; `runs/r5trial/check_print.py`, `r1run_print.txt`).

- **Titles on continued pages.** Chromium repeats a real `<thead>` on every page its table continues on, never a CSS
  `table-header-group` built from other elements (probes `runs/r5trial/probe_repeat.py`, `probe_repeat2.py`: the CSS
  versions printed no title on pages 2–4, the `<thead>` version on every page). `html.frame()` puts a section's title in
  a layout table's `<thead><tr><td>` (`role="presentation"`, no heading in a `<th>`) and its body in one cell; on screen
  `report.css` shows the frame's parts as plain blocks. Every section is framed but tom-tat (`#trust` comes before any
  table, QC's rule), can-sua and diem-manh (page 3's grid); a part with its own pages ("Cách đo", the keyframes) follows
  its section's frame, framed itself. trends.html's sections are framed too (the same on screen).
- **Page 3.** A print-only grid around can-sua and diem-manh (`<div class="p3">`) shows the fixes, the strengths and
  then the method; "Cách chọn 3 điều này" stays in can-sua's own text (QC's test). Its `order` paints both titles first,
  so the PDF's text reads "3 điều cần sửa", "Điều đang làm tốt", then the cards: QC's older `test_v2_25_print_pages`
  (each section's title among a page's first lines) then still passes although v2.26 puts the strengths under the
  fixes. With the order the page shows, that test fails on "Điều đang làm tốt" (measured while building, 54 / 55, output
  not saved), and CI runs it; v2.26's own check passes either way:
  Question 97 asks QC which to keep.
- **Player cards.** One line per row (`.kpi td` nowrap in print, the label column ~228 pt, the bullet 46 pt, target
  and count on one line); 10 rows a card with 1.0.0's targets fit the page. With more targets the cards take two
  pages, the second titled again.
- **Robustness** (the reviewer's prints in memory, QC's check): no targets 18 pages, 104 rallies 23, 3 rallies 17, no
  keyframes 17, 11 targets 20 — every page opens with its section's title (with 11 targets the only finding is the
  cards on two pages, which SPEC promises only for 1.0.0's targets). A short match's data-quality table starts its own
  page, as the prototype's page 18.
- **Screen.** Full-page screenshots of runs/r1run rendered by 1.1.0's code (a worktree at `68c743d`) and by `286f57d`:
  **0 differing pixels** at 1440 and 390 px, no page-wide scroll (`runs/r5trial/screen_diff.txt`); the reviewer also
  at 1024, 761 and 760 px, and trends.html (in memory, not saved).
- Budgets: report code 978 / 1,000, report.css 317 / 600, 3 report keys, no new config key.
- diff-reviewer: two passes; fixed from the first: headings in a `<th>`, the cards and "Cách đo" unframed (an extra
  target left a page untitled), page 17's note and bar labels, a stale docstring; the titles-first order kept and asked.

## B — no token in an address (`1a1acc2`)

- The server checks Host, then the token: the API by its `X-PBA-Token` header only (never the cookie); a page or file
  by a present `t` (a wrong one: 403, whatever the cookie), else by the cookie. A page or file asked with a valid `t`
  answers **303** to the same address without `t` (its other query kept; the Location starts with one `/` and never
  `//` or `/\`, so never another host) and sets `pba_t_<port>` (HttpOnly, SameSite=Strict, Path=/).
- The library's links carry no `t` (`app.js`); the page gets the API token inside the page served to the cookie; a file
  no longer sets the cookie itself.
- QC's `test_app.py` 12 / 12 (Playwright; its `_req` follows the 303 as a browser does); unit test_app_server 19 (a
  `jar()` helper takes the cookie through the 303; a new test: the redirect keeps the query and the host, a wrong `t`
  is refused with a good cookie, no `?t=` in the page, the API refuses the cookie). app/ 799 / 800 lines.
- **Not changed (Question 98):** the console window prints the start address with its token
  (`app/__init__.py`: "Pickleball Analysis: …", "Ứng dụng đang chạy: …"), how one opens the app when no browser
  started; the instance file keeps it (QC's test reads it). The browser's address bar shows it only until the 303.
- diff-reviewer: two passes; fixed: a `/\host` path could have made a scheme-relative Location (not reachable from a
  browser, which sends `/`), and the test that claimed to check it.

## Release 1.1.1 (`286f57d`)

pyproject, `__version__`, `pba --version` and CHANGELOG's top "## 1.1.1 — 2026-12-03"; README and USER_GUIDE_VI
(printing, where the session's code is kept). Stage digests against 1.1.0 (`b7bd296`): tables `362d918e86eb9082`, clips,
reel and share unchanged; only the report's (`032f12948982188f`): a 1.1.0 match remakes only its report when made again.

## Gates and guards

- QC's `test_m7.py` + `test_app.py` at `286f57d`: **55 / 55** (43 + 12), none skipped (`runs/r5trial/qc_m7_app_head.txt`;
  system Python's Playwright on the headless Chromium 1248). Baseline on `68c743d` (ACCEPTANCE M7 › round 5): 42 + 1
  failed, 10 + 2 failed.
- **CI** on PR #3, run 47054809193 on `286f57d`: green — ruff clean, unit 746 passed, QC's test_m7 + test_app 55 passed,
  none skipped. Pushing this docs commit runs it again on the new head.
- Unit: **746 passed** (A + B + the version bump, `runs/r5trial/unit_all.txt`).
- Acceptance, `-n 6 --dist loadfile` in the repo .venv at `286f57d`: **372 passed, 5 failed, 20 skipped** (48 min 45 s
  beside the guard; round 4: 371 / 5 / 19). The 5 are `test_m4`'s carried values, unchanged — rally count 42 / 43,
  winner 42 / 43, two-bounce .889, final scores [True, False, False] and .333, parity false alarm .167; the skips are
  the 12 Playwright tests (test_m7 10, test_app 2; they pass in the 55 / 55 run above) and the usual 8 (`[OWN]` club
  footage 5, M2 auto-mode ids 2, M3 `train_ball.py` 1) (`runs/r5trial/acceptance_venv.txt`).
- ruff check / format: clean. `keys.py`: OK (no cap moved).
- **D-PUB guard** (`runs/r5dpub`; reanalyze on `1a1acc2` with the release's version, docs and comment edits not yet
  committed, keyframes on `286f57d` — the same package code: fresh copies of the frozen runs with M7 round 4's
  pose and scorer config, `pba reanalyze --points --config [--roster]`, then `pba keyframes`): **21 / 21 tables
  byte-identical** to `runs/m7r4/final`; the pages' fixes, strengths and trust attributes as round 4's, line for line.
  Reanalyze 1,831 / 1,201 / 515 s (under the test suites' load), keyframes 731 / 644 / 493 s (Orlando / Daytona /
  women). players.parquet sha256 unchanged. A first attempt failed: I edited the report while its first reanalyze
  ran, and its late import of the report met the new code (`detail() got an unexpected keyword argument`); re-run on
  the committed code.
- **pub_score Daytona** (runs/r5dpub/pirates-daytona): end matched **36 = .878**, one rally per point **29 = .879**,
  winner **21 / 41** — the log identical to round 4's; GATE round 8 PASS.
- **For QC's eye:** runs/r1run's report re-rendered at `286f57d` (report stage only): `report.html` **463,595 bytes**;
  printed to `runs/r1run/report_print.pdf` (not committed): **19 pages**, all 960 × 540 pt;
  `check_print_like_prototype()`: **0 findings**.
- The install (`Documents\Pickleball\PickleballAnalysis`): `install.ps1 -Dir … -Yes` from a `git archive` of `286f57d`,
  1.1.0 → 1.1.1, `pba doctor` "Kết quả: sẵn sàng" (1.0 min).

## Not verified

- The real Chrome / Edge print dialogs (here Chromium headless 1248 through `page.pdf`, as QC's test).
- The cookie after the 303 in the cases a browser withholds a SameSite=Strict cookie (the start address clicked on
  another web site; cookies blocked for 127.0.0.1), and whether Chrome's history keeps the pre-303 address with `?t=`
  (Question 98).
- The app on the owner's desktop through the shortcut (here the server in a thread and Chromium).
- CI on the docs commit's head (the code's head `286f57d` is green, above).
