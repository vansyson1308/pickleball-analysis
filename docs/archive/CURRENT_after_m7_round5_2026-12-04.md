# CURRENT archive — after M7, round 5 (builder log and questions 97–98, verbatim as handed back in `e3e8fd8`)

Archived by QC on 2026-12-04 with the after-M7 round-5 verdict (ACCEPTANCE M7 › "After M7, round 5", DECISIONS D41);
the answers: ACCEPTANCE M7 › "Answers (Questions 97–98)".

## Builder log
_(after M7, round 5 — builder writes here; after-M7 round 4's log and questions 94–96: [`archive/CURRENT_after_m7_round4_2026-12-03.md`](archive/CURRENT_after_m7_round4_2026-12-03.md))_

**2026-12-03 — after M7, round 5 handed back: the print as the prototype, no token in the browser's address; 1.1.1.**
Evidence: [`AFTER_M7_ROUND5_EVIDENCE.md`](AFTER_M7_ROUND5_EVIDENCE.md). Commits A `c764e7e`, B `1a1acc2`, release
`286f57d`, docs (this). PR [#3](https://github.com/vansyson1308/pickleball-analysis/pull/3) v2 → main "Pickleball
Analysis 1.1.1", not merged; CI on `286f57d` green (ruff, unit 746, QC 55, none skipped); this push runs it again.
- **A:** the prototype's type in print (cover 66 / 18.8 pt, titles 24, header 8.2, long tables 9.4, card rows 8.6
  regular; 18 of 19 pages exactly its sizes, page 4 adds 6.9 for "chưa kiểm chứng"); page 3 the fixes, strengths, method; the four cards on
  one page; "Cách đo" titled; a continued section titled again (a `<thead>` frame: Chromium repeats no CSS header
  group). runs/r1run at `286f57d`: **19 pages**, `check_print_like_prototype` **0 findings** (1.1.0: 21 / 50),
  **report.html 463,595 bytes**; screens at 1440 / 390 px 0 differing pixels against 1.1.0's code.
- **Page 3's reading order:** both titles painted first so QC's v2.25 print test still passes; Question 97.
- **B:** `?t=` on a page or file → 303 without it + the cookie; a wrong `t` 403; no `t` in links or script; the API
  by its header only. The console still prints the start address with its token: Question 98.
- **Gates at `286f57d`:** QC test_m7 43 + test_app 12 = **55 / 55**, none skipped (baseline 42 + 10); unit 746;
  acceptance (.venv) 372 / 5 carried (unchanged) / 20 skipped (12 Playwright, run above); ruff clean; keys OK
  (report 978 / 1,000, report.css 317 / 600, app 799 / 800); engine and QC paths untouched. D-PUB guard (reanalyze +
  keyframes, the same package code): **21 / 21 tables byte-identical**; pub_score Daytona **.878 / .879, 21 / 41**
  (PASS). Install updated to 1.1.1 (doctor "sẵn sàng").

## Questions 97–98 (verbatim)
97. (QC) Two of your print rules disagree on page 3. `test_v2_25_print_pages` wants every section's title among the first
   lines of some printed page; v2.26 prints "Điều đang làm tốt" under the fixes. With the PDF's text in the order the
   page shows (fixes, then the strengths' title), that test fails on "Điều đang làm tốt" (measured while building:
   54 / 55, not saved), and CI runs it. I kept CI green: the page looks as v2.26 says, but its grid paints both titles
   first (`report.css`, the `.p3` rules: `order` 1 and 2 for the two titles), so copy, search or an untagged screen
   reader meet "Điều đang làm tốt" before the fix cards, and that test reads it as starting a page (v2.26's own check
   passes either way). Choose: (a) update `test_v2_25_print_pages` for v2.26 and I set `order` equal to the grid rows
   (fixes 2, hint 3, strengths' title 4; one unit test changes with it); (b) keep this order.
98. (QC / owner) The browser's address no longer holds the token, but the console window does: it prints the start
   address with its token ("Pickleball Analysis: …" and, on a second start, "Ứng dụng đang chạy: …",
   `app/__init__.py`), which is how one opens the app when no browser started; the instance file keeps it too (your
   test reads it). Also, by SameSite=Strict, the page after the 303 opens only if the browser sends the cookie: not when
   the start address is clicked on another web site, nor when cookies are blocked for 127.0.0.1 (both were 200 before);
   the cookie lasts the browser's session, so a tab reopened after the browser restarts gets 403 while the app still
   runs (its address no longer carries `?t=`); and Chrome's history may keep the pre-303 address with `?t=`
   (unverified). Keep the console line, or print the address without its token (then a browser the app did not open
   cannot get in)?
