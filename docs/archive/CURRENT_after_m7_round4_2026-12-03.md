# CURRENT archive — after M7, round 4 (builder log and questions 94–96, verbatim as handed back in `32efa9e`)

Archived by QC on 2026-12-03 with the after-M7 round-4 verdict (ACCEPTANCE M7 › "After M7, round 4", DECISIONS D40).

## Builder log
_(after M7, round 4 — builder writes here; after-M7 round 3's log and questions 87–93: [`archive/CURRENT_after_m7_round3_2026-12-01.md`](archive/CURRENT_after_m7_round3_2026-12-01.md))_

**2026-12-01 — after M7, round 4 handed back: the report on the owner's design, version 1.1.0.** Evidence:
[`AFTER_M7_ROUND4_EVIDENCE.md`](AFTER_M7_ROUND4_EVIDENCE.md). Commits A0 `1ab7631`, A `3831757`, B `ff766f9`, print fix
`c96ab03`, release `b7bd296`, docs (this). PR [#2](https://github.com/vansyson1308/pickleball-analysis/pull/2) v2 → main
"Pickleball Analysis 1.1.0", not merged; its CI was running when this was committed.
- **A0:** Answers 87–93 (names.json, the run's 6 px, `runner.py` out of the tables' digest, app.log, the console that
  stays, the pid and the cookie kept).
- **A:** the cover, then tom-tat (#trust first) … chat-luong, no details, report.css 265 / 600, Open Sans + Noto Sans Mono
  inlined, 960 × 540 pt print; report code 961 / 1,000. runs/r1run re-rendered at `b7bd296` (report stage only):
  **report.html 459,050 bytes, printed 21 pages** (runs/r1run/report_print.pdf, not committed). The prototype has 19:
  diem-manh starts its own page (SPEC: each section from a new page) and the cards take 2 (10 target rows, its 8).
- **B:** the app's tokens and Open Sans from /fonts/; the court step one frame picker + clicker (report/court.* untouched,
  review parts hidden, its sentences in the app's words); `button#video-open`; "Clip chia sẻ: 1 … 5"; app 787 / 800.
- **Fix:** colours print with background graphics off (Playwright page.pdf: foot 21 / 21 pages, before 0 / 21; the real
  dialog untried); the coach's docs say to untick "Đầu trang và chân trang" (Question 96).
- **The one re-key:** a 1.0.0 match remakes its tables once (A0's and A's stages.py edits; the report now owns its
  styles, drawing and fonts by pattern, so later ones never touch the tables' key). D-PUB guard (runs/r4dpub,
  reanalyze + keyframes): **21 / 21 tables byte-identical** to M7 round 4; the pages' fixes / strengths / trust as round 3.
- **Answer 91 (measured):** Daytona's first 180 s detected by the installed program (torch 2.6.0+cu124) vs the frozen run
  (the builder .venv, 2.14.1+cu126 today): every box paired (persons 160,541, balls 31,507, paddles 88), largest corner diff 0.01 px, conf ≤ 1e-4;
  spliced and reanalysed, the 13 rallies inside: 135 / 135 events identical (type, player, frame), same winners and ends.
- **Gates at `b7bd296`:** QC test_m7 42 + test_app 11 = 53 / 53, none skipped; unit 744; acceptance (.venv) 371 /
  5 carried / 19 skipped (11 Playwright, run above); ruff clean; keys OK; test_m4's five carried values unchanged;
  engine diff empty; pub_score Daytona **.878 / .879, 21 / 41** (gate PASS). Install updated to 1.1.0 (doctor "sẵn
  sàng"); r3clone deleted. Questions 94–96.

## Questions 94–96
94. (QC) `test_app.py::test_v2_25_app_log_and_reuse` fails on Windows unless the parent pytest runs with `PYTHONUTF8=1`:
   its `subprocess.run(..., text=True)` decodes the child's UTF-8 ("Ứng dụng đang chạy: …") with the ANSI code page
   (cp1252). It should pass on Linux (CI sets `PYTHONUTF8`). Proposal: `encoding="utf-8"` in that test's subprocess
   calls. I did not touch it.
95. (QC) `docs/API_CONTRACT.md` (lines 95–96, `__version__ == "1.0.0"`) and `docs/SPEC.md` (line 879) still name 1.0.0; the
   package, `pba --version` and CHANGELOG are 1.1.0 and QC's version test reads CHANGELOG. Update them or make them
   version-neutral?
96. (owner / QC) Printing from Chrome with its "Đầu trang và chân trang" (headers and footers) on: with Chrome's own
   templates Chromium prints the page's address on every page, and a report opened from the app carries the session
   token (`/files/…/report.html?t=…`, 127.0.0.1 only, new at each app start). The docs say to untick it. Should the app's
   links to a match's report drop `?t=` (the page's cookie already lets it open, Answer 93), so a printed address never
   shows the token? A product / security choice; not changed.
