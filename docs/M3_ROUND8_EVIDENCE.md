# M3 round 8 — evidence (builder, 2026-11-20)

One point, one rally. Commits: A `dbf2353` point segmentation, B `fa79230` typing inside the point, then docs.
Scripts and logs: `runs/m3r8/` (not committed; kept: `final/`, `own/`, `windows/`, scripts, logs; `final_prev/` and `final_t/`
as logs and run.json only).

## Hypothesis and what changed
**Hypothesis:** the analysis is offline, so decide per point with hindsight, not per contact. A rally opens only where the
players set up a serve, once per setup; after its end nothing is live until the next setup, so dead-time contacts can no
longer open rallies (round 7's pickups and resumes), and the end is the one change point between two serves (Viterbi over
the whole clip).

| File | Change | Lines |
|---|---|---|
| `events/point.py` (new) | serve setups from players.parquet, openings (clip start, players' gaps), start codes, setup groups, the players' "relaxed" cue | 104 |
| `events/rally_decode.py` | round 7's dead clock, resume, pickup, serve votes and setup penalty removed; one DEAD state; one serve per setup group; crossing bound; floor term; tie-break | 369 |
| `config/default.yaml` | `rally.points` (drills switch), `rally.cross_s` 0.3 s; `serve_line_m` comment | `rally:` 6 → 8 keys |
| `cli.py` | `--no-score` on `analyze` and `reanalyze` (SPEC 8): `rally.points: false` | — |
| `tests/unit/test_rally_decode.py`, `test_cli.py` | scripted players at 10 Hz; 26 decoder tests; `--no-score` | — |

Budgets (`qc/probes/m3/keys.py`, `runs/m3r8/final/keys.log`): events/rally*.py + point*.py **490 / 520**, `rally:` **8 / 8**,
27 keys, ball + event code 1,398 / 1,500 — OK.

### Read-only findings that shaped it (round-7 final runs; the score overlay only as a referee)
- The strict pair formation (server + diagonal receiver, both still) finds one serve in .55 of Daytona's referee points and
  .34 of women's: the near receiver is often out of the frame. The team-level setup (every tracked player of a team deep and
  still, one within `rally.serve_line_m` of his baseline) appears in 30 of 33 Daytona points. It starts early (right after the
  previous point) and ends 2–7 s after the serve (the serving team stays back to the third shot; lag p10 1.8 / p50 3.0–4.4 /
  p90 5.7–8.3 s): setups are serve **zones**, not cut points.
- No cut or insert detection exists in the product: inserts show as stretches without players' rows; jump cuts do not show
  as players jumping (the tracker drops them), so a jump cut opens a point only when it leaves such a gap.
- Players' motion after a contact (`runs/m3r8/cues2.py`, the second after it): "a player clearly off the court, or partners
  across the court" after true contacts from the rally's 4th event on .05, after the serve and the return .50 (receiving
  team deep and at the kitchen), after dead-time contacts .63 → priced only on going on past a shot after the return (Q15).
- Pose reach separates other false hits (46 % beyond 3 forearms) from true ones (8 %) on the men's clips, but women's wrist
  distances run twice as large (30 fps, smaller players): as a vote it cost women 217 → 151 hits (b1 below) — not used.

## Part A — point segmentation (`events/point.py`, before the decoder)
- **Setups** (`setups`): bins of `min_dead_s / 8`; a team is set when every tracked player of it is deep (beyond half-way
  between the kitchen line and the baseline) and still (`technique.stationary_max_speed_mps`) and one stands within
  `serve_line_m` of his baseline; gaps of 2 bins bridged, ≥ 4 bins kept. The serve **zone** is `[t0, t1] + min_dead_s / 2`.
- **Openings** (`openings`): the clip start and the end of every players' gap > `min_dead_s / 2` (inserts, cuts that drop
  the tracks): a rally already under way may start there (one unit).
- **Start codes** (`start`): SERVE — a paddle candidate of the set team's deep player inside its zone (free); UNSEEN — a
  contact of the other team or a floor contact on the receiving half inside a zone (the serve's bounce or the return; one or
  two contacts missed); UNDER_WAY — after an opening; else no rally may start. Drills (`--no-score`, i.e.
  `rally.points: false`): no segmentation, start anywhere at one unit as before.
- **Decoder**: one DEAD state; round 7's dead clock, resume, pickup, `serve_votes` and the setup penalty removed. The state
  space carries a "setup used" bit: one serve per setup group (overlapping zones merged); the bit clears when the group
  changes or after a contact-free gap ≥ `min_dead_s` (two points inside one long setup — the simulator's serving team stands
  still across points: 37 → 43 of 43 rallies). A live rally entering a new setup group pays one unit to go on; ending there
  is free. The players' "relaxed" cue (a player beyond a sideline by more than `serve_line_m`, or partners ≥ court width −
  2 `serve_line_m` apart, within `min_dead_s / 2` after the contact) costs half a unit for going on past a shot from the
  third on (Q15: it prices going on, never the contact).
- **Floor term** (`edit_a9`): a live rally passing a floor-typed candidate as `none` pays one piece of evidence; dead time
  explains it for free (Daytona events in the dead 3 s .27 → .07).

## Part B — typing inside the point
- **Strict alternation by time**: a contact missed in between needs time for the ball to cross the net —
  `int(min(elapsed / rally.cross_s, 2))` crossings (0.3 s: a kitchen volley, ~20 m/s over ~6 m; the men's clips:
  opposite-side consecutive hits p5 .34–.38 s). A tap or dribble (two candidates 0.1–0.3 s apart) can no longer be read as
  two shots with a missed one between them; an own-side bounce followed by a hit stays legal.
- **Clock**: elapsed = clock · step + gap, rounded to its two nearest steps by chance (log share); the Viterbi follows the
  likelier rounding for free on live next states (review B2/N1).
- **Tie-break** `TIE = 0.1`: a tenth of a vote × the candidate layer's confidence orders two candidates of one contact.
- **F-v2-42** (floor typed hit next to the same side's hit, audited): J7O03 and G534 no longer emitted; J7O19, J7D42, G501 and
  H636, H680 (paddle typed bounce) still are — the 2-D layer gives one candidate per contact there and nothing contradicts it.
- **F-v2-43 (server serves, receiver returns): tried and removed.** The relabel from the formation (`roles()`) moved hits to
  players 2.3–4 m from the ball where the 2-D nearest player was 0.2–0.6 m away: women's AC-3.5a far hits .016 → **.032 FAIL**;
  narrowed to the return only, 2 bad relabels remained; the dev hitter is 137/142 without it (136/142 with). J7O40 is ambiguous
  in the frame (A1 0.32 m, A2 1.0 m from the ball). J7O40, J7O06, J7D48 keep their wrong hitter; J7O14 is not emitted. Question 23.

## Iterations (dev set r3–r7 incl. round 7's audit with its `dead_time` flags; `runs/m3r8/dev_eval.py`, `table.log`)
Retention = in-play verified true hits emitted as hit; dead = dead-time contacts emitted as any event, of 68 (the audits'
`dead_time` flags plus false verdicts whose note names dead-time handling, `dev_eval.py`; QC counts 67);
true bounces of 73; other false events of 47 still emitted; `pub_score` Daytona end matched / one rally per point / events
per point in its dead 3 s; women the same (reported).

| run | change | retention | dead | true bounces | other false | hitter | Daytona | women |
|---|---|---|---|---|---|---|---|---|
| round 7 final | — | .912 | 37 | 58 | 31 | 149/156 | .805 / .697 / .56 | .432 / .657 / .73 |
| a1 | segmentation read by the decoder, round-7 machinery out | .906 | 36 | 55 | 31 | 149/155 | .878 / .697 / .41 | .432 / .486 / .57 |
| a3 | one serve per setup group | .889 | 31 | 52 | 30 | 146/152 | .829 / .909 / .41 | .351 / .714 / .49 |
| a4 | crossing bound (`cross_s`) | .854 | 28 | 52 | 24 | 141/146 | .829 / .909 / .37 | .351 / .686 / .41 |
| b1 | pose reach as a vote (rejected) | .848 | 24 | 52 | 16 | 134/145 | .829 / .909 / .32 | .324 / .714 / .24 |
| a5 | players' motion after a contact (Q15) | .860 | 29 | 49 | 22 | 141/147 | .854 / .879 / .22 | .432 / .686 / .11 |
| c4 | contact-free gap refreshes the setup; budget compression | .854 | 25 | 50 | 22 | 140/146 | .902 / .818 / .27 | .432 / .429 / .11 |
| c5 | floor term | .830 | 20 | 51 | 22 | 136/142 | .951 / .818 / .05 | .405 / .429 / .08 |
| r3 | review fixes (derived constants, clock, receiver) | .836 | 20 | 51 | 19 | 137/143 | .951 / .818 / .05 | .405 / .457 / .08 |
| **final** | unbiased lost-ball clock, roles removed | **.830** | **22** | **51** | **21** | **137/142** | **.951 / .818 / .05** | .432 / .400 / .08 |

(Rows a2, a6–a8, b2–b3, the variants `v_*` and `gap*` are in `table.log`; none shipped.)

### Per event (final)
- **Lost true events (29 of the 171 hits; `lostwhy_final.txt` lists all 51 lost true hits and bounces of the audits):** 42
  lie between decoded rallies — 39 of them with a setup found around them (no rally was opened there; why is not decomposed
  further per event), 3 with none tracked (E11, G505, F129) — and 9 inside a rally, typed none.
- **Dead-time contacts still emitted (22 of 68; `leaks_final.txt`):** 4 open a rally, 4 end one, 14 sit inside a rally's span
  (0.2–18.6 s before its decoded end; 5 within 1.6 s of it).

## Simulator (captured inputs re-decoded, `runs/m3r8/sim_redecode.py`; the acceptance suite's own numbers: Builder log)
| | round 7 | round 8 final |
|---|---|---|
| AC-3.1 bounce F1 `end_change_match` (≥ .89) | .890 (195/4/44) | **.897** (196/2/43) |
| AC-3.1b clean hits P / R (≥ .92 / .92) | .930 / .959 | **.943 / .952** (279/17/14) |
| AC-3.1b weak_detector P / R (P ≥ .85, R ≥ .80) | .889 / .870 | **.910 / .863**; bounces F1 .858 → .859 |
| rallies decoded vs truth | 43 / 43 | **43 / 43** (starts within 1 s 40); weak 44 / 43 |

## D-PUB — final numbers (`pba reanalyze` on copies, `runs/m3r8/final/`, one clip after another)
Copies of the frozen runs (detections hard-linked; run.json, players, round 6's pose.parquet copied); `runs/m3r8/final_all.sh`.
Round 7 = `runs/m3r7/final/`. My own sample was drawn from a re-decode of the same contacts (`runs/m3r8/r7`, since removed):
all 160 sampled events are in `final/` (checked by the diff review against `own/sample.json`).

| | Orlando r7 → r8 | Daytona r7 → r8 | women r7 → r8 |
|---|---|---|---|
| hits / bounces | 397 / 273 → 310 / 219 | 398 / 243 → 333 / 220 | 313 / 134 → 187 / 97 |
| rallies (decoded) | 69 → 62 | 53 → 55 | 44 → 53 |
| `pub_score` end matched / one per point / events in the dead 3 s | (no fixture) | .805 / .697 / .56 → **.951 / .818 / .05** | .432 / .657 / .73 → .432 / .400 / .08 |
| crossings explained (AC-3.5b ≥ .85 / .85 / .53) | .910 → **.932** (69/74) | .884 → **.855** (71/83) | .778 → **.714** (10/14; wrong side 1) |
| AC-3.5a (far hits ≤ .02) | PASS → PASS (.006) | PASS → PASS (.003) | PASS → PASS (.016) |
| AC-3.0b / 3.0c | PASS / PASS → PASS / PASS | PASS / PASS → PASS / PASS | — |
| `pub_rallies` serve from behind (reported) | .937 → .893 | .960 → .640 | .721 → .538 |
| events outside every rally | 0 → **0** | 0 → **0** | 0 → **0** |
| shots with a speed | 112 → 95 | 147 → 130 | 64 → 42 |
| `ball_events_seconds` (W ≤ 185 / 305 / 132) | 123.5 → **124.0** | 132.4 → **151.7** | 72.7 → **77.7** |
| players.parquet sha256 | `458ae1e7…314b` = | `f764a1ce…3c2a9b` = | `04a318c5…624c12a` = |

`pub_rallies` serve from behind falls because 22 of Daytona's 55 rallies now open without a seen serve (19 at the serve's
bounce, 2 at the return, 1 under way; the serve contact is no candidate), no longer at a pickup behind the baseline. Stage times: the shipped code `fa79230` re-run
on an idle machine after the test suites (`runs/m3r8/time_all.sh` → `time_all.log`, fresh copies in `final_t/`; events
identical to `final/` on all three clips); `final/` itself ran under load (194 / 238 / 95 s), not a timing. Pose: round 6's
pose.parquet, unchanged.

## Gates of round 8 (builder's numbers; QC's fresh sample decides)
| Gate | Orlando | Daytona | women (reported) | |
|---|---|---|---|---|
| Hit precision ≥ .85 (own sample, dead time false, tertile-weighted) | **.718** (43/60, Wilson .59–.81) | **.792** (47/59, .68–.88) | not judged | FAIL |
| Bounce precision ≥ .90 | **.730** (14/19, .51–.88) | **.785** (15/19, .57–.91) | not judged | FAIL |
| Hitter ≥ .90 | .976 (41/42) | .957 (44/46) | — | PASS |
| Recall, miss-check windows ≥ .85 | **.816** (71/87, .72–.88) | **.805** (66/82, .71–.88) | — | FAIL |
| `pub_score` Daytona: end ≥ .85, one per point ≥ .80, ≤ .10 events / point in the dead 3 s | | .951 / .818 / .05 | .432 / .400 / .08 | PASS |
| Crossings ≥ .85 / .85 / .53 | .932 | .855 | .714 | PASS |
| 0 events outside rallies | 0 | 0 | 0 | PASS |
| Retention pooled ≥ .95; dead-time contacts emitted ≤ 5 of 67 (dev set r3–r7) | **.830** (142/171); **22** of 68 (my count) | | | FAIL |
| AC-3.0b / c, AC-3.5a | PASS / PASS, PASS | PASS / PASS, PASS | AC-3.5a PASS | PASS |
| AC-3.1 (≥ .89), AC-3.1b (clean .92, weak .85) | .897; .943 / .952, weak .910 / .863 (re-decoded); acceptance suite passes them | | | PASS |
| players.parquet byte-identical; budgets | yes; OK (490 / 520, `rally:` 8) | | | PASS |
| Stage runtime (W ≤ 185 / 305 / 132 s; idle, `fa79230`) | 124.0 | 151.7 | 77.7 | PASS |

Tests on the code of `fa79230`: acceptance `pytest -n 6 --dist loadfile tests/acceptance` **163 passed, 151 skipped, 0
failed** (30 min 03 s, `runs/m3r8/tests_acc.log`; started 13:03 after the last code edit 13:02, committed unchanged at 13:06);
unit **472 passed** (13 min 35 s, `-n 6 --dist loadfile`, `tests_unit_fa79230.log`); ruff check and format clean.

## My own sample under the rule (QC_PROTOCOL 3d, amended 2026-11-20)
`runs/m3r8/own_sample.py` (seed **20261126**; per roster clip 60 hits + 20 bounces stratified by the event conf tertiles,
outside the timeline's non-play spans and ≥ 60 frames from every QC audit event incl. round 7), tiles `runs/m3r8/own/`,
verdicts `own/verdicts.json` (160; context strips `own/ctx/` for the 28 unclear tiles, 3 stay U), score `own_score.py`.
Miss-check windows `runs/m3r8/own_windows.py` (seed **20261127**; 30 random 2-s windows inside the build's rallies + 10
outside per roster clip; Daytona's pool ran out at 28 inside windows), verdicts `windows/windows_verdicts.json`; unclear
spans checked frame by frame (`runs/m3r8/frames.py`, `windows/crops/`). Per-event diagnosis `own_diag.py` → `own_diag.log`.
- **False events** (Orlando 17 hits + 5 bounces, Daytona 12 + 4): 26 of 38 are dead time — taps, feeds, scoops, drops,
  dribbles; the rest are rings with no contact (the ball past the net tape or post), floor contacts typed hit, a paddle
  contact typed bounce. Where they sit in their decoded rally: the rally's last event 11, its first or second 10, inside 17
  — 4 of Orlando's in one 19-s decoded rally (459–479 s, 24 events) that opens on a ball dropped off the paddle.
- **Missed contacts** (Daytona, 16): 12 have **no contact candidate within 6 frames** (the 2-D layer: hits right after a bounce,
  dinks at the net, returns at the image edge); 3 are a bounce and a hit 2–5 frames apart that the 2-D layer gives as one floor
  candidate (taken as the bounce); 1 is the decoder's (DAW14: the far bounce typed B1's hit, A1's dink after it dropped).
- The 20 outside-rally windows are all dead time with nothing emitted (no rally missed).
- Compared with round 7's own sample (other seeds): hit precision .728 / .669 → .718 / .792, bounce .618 / .659 → .730 /
  .785, hitter .925 / .889 → .976 / .957, recall .890 / .855 → .816 / .805.

## Review (diff-reviewer, before the commits)
First review: B1 constants in metres/seconds in code → derived from config (`min_dead_s`, `serve_line_m`, court geometry);
B2 the clock biased crossings and could stick → unbiased elapsed, chance rounding, `fix`; B3 receiver of unseen-serve rallies →
from the side; S1–S4 (receiver reset, serve before an opening, roles tie-break, float32 tensors + generator) and tests S5/S6.
Second review: N1 `fix` also applied on transitions into DEAD → live next states only. The lost-ball midpoint convention kept
for the simulator's sake was dropped (simulator numbers alone never justify it): AC-3.1 .888 → .897 after N1. The final
review of the shipped diff: `CURRENT.md › Builder log`.

## What is not verified / known gaps
- Precision, recall and retention gates fail (above). The misses are mostly upstream (no candidate); the false events are
  mostly dead time, at a rally's ends and inside long decoded rallies.
- Jump cuts open a point only when the players' tracks break; no cut detector (none in the product).
- Drills: `pba analyze|reanalyze --no-score` sets `rally.points: false` (SPEC 8; unit-tested); run.json does not record it,
  so a reanalyze needs the flag again (help text); no drill clip measured.
- The players' "relaxed" cue prices going on only; ending early keeps its price, so a pickup tap ~1 s after a winner can
  still be taken as a volley when its paddle evidence is strong (review; Question 24).
- Women: one rally per point .657 → .400 (Question 21); not judged by sample.
- F-v2-43 not implemented (Question 23); F-v2-42 partly (above).
