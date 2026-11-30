# QC protocol (Claude as QC, from 2026-11-08)

QC verifies; it does not design (ACCEPTANCE P4). Every verdict is reproducible from this document.

## 1. Inputs QC owns
`docs/ACCEPTANCE.md`, `docs/API_CONTRACT.md`, `tests/acceptance/**`, `qc/sim/**`, `qc/fixtures/**`, `qc/probes/**`, this file.
QC never edits `pickleball_analysis/`; to reproduce a finding QC runs the builder's code in a scratch worktree.

## 2. Per hand-back (same order every time)
1. **Scope check**: `git log v2` since the last verdict; the builder log names exactly one hypothesis (P3) and the AC list. More than one
   unrelated change → return without measuring ("split the hand-back").
2. **Static**: `ruff check . && ruff format --check .`; `python -c "import pickleball_analysis"`; `players:` key count ≤ 25 (`qc/probes/m2/keys.py`);
   identity line count ≤ ~900 (`cloc`-style count of `track/` minus ball); no edits in QC-owned paths (`git diff --stat` on them is empty).
3. **Tests**: `pytest -q` (full, ~15 min) → every failure classified: builder bug / QC test bug / undecidable. QC test bugs are fixed by QC and
   recorded in the QC log.
4. **Simulation gates**: the AC numbers of the milestone from the acceptance tests; `probe_scaling` for M2.
5. **Real footage** (`PBA_OWN_DIR`): `pba analyze` (GPU on W via the owner's machine, or `pba reanalyze` from saved detections on L);
   `pba qc`; the [OWN] gates against the human labels (§3); `pba review` opened in a browser and screenshot; the manual-action count (§4).
6. **Determinism**: `pba reanalyze` twice → hash of every table identical (AC-G.4).
7. **Code review** of the diff; an independent reviewer agent for identity, rules and score changes (high-stakes).
8. **Verdict** per AC in `docs/CURRENT.md`: PASS / FAIL (with repro command and numbers) / INTERIM (own1 only) / PENDING (needs labels or D-OWN). For v1 the real-footage verdicts are given on D-PUB / D-PUB-GT (DECISIONS D16).
   P5 stop rule: the third consecutive hand-back without improvement of the primary real metric → QC stops the loop and reports to the owner.

## 3. Human labels (D-OWN-GT) and how QC uses them
- Labels are made by a person with `pba label`; QC may pre-label with the pipeline, never sign off its own labels as GT.
- Identity (AC-2.4b): every 5 s inside rallies, the 4 players' foot points with ids → ≥ 200 player-frames/session. Metric: share of labelled
  player-frames where the output id within 0.5 m is the labelled id. QC re-checks 50 random labels by eye before using the set.
- Rally boundaries/winner/server (AC-4.4): all rallies, from the video and the audible score calls.
- Hits/bounces (AC-3.5): ≥ 30 rallies/session, frame ± 1, hitter id. Bounce = first ground contact frame.
- Ball centres (M3b training): ≥ 2 000 frames, one session, pre-labelled by the detector and corrected.
- Every label file carries labeller, date, tool version; disagreements between two labellers on a 10 % sample are reported with the gate.

### 3a. QC's own ball labels on D-PUB (added 2026-11-12)
- Method in the fixture's `note` (stroboscopic composites on a time grid fixed before looking at detections, inspected by eye);
  positions never come from the detector. Frame index: `ffmpeg -ss T` returns frame round(T·fps); every window is checked against
  the saved detections at shift −1 / 0 (time index only).
- **Held-out rule:** for every verdict QC labels windows on a NEW time grid and measures the build on them before publishing
  them; the fresh windows then join `qc/fixtures/pub/<id>_ball_gt.json` (`windows[].added`). A gate that passes on the published
  sample and fails on the fresh one is reported as such; the next round's gate applies to the grown sample.
- A window whose match ball is not unambiguous is excluded and listed with the reason; `kind` marks `second_ball` and
  `near_camera` windows so that the ledger can be read by cause.

### 3b. QC's audit of emitted events on D-PUB (added 2026-11-13)
- Purpose: precision of `hit` / `bounce` (and the hitter) on real footage while no person-made event labels exist. It does not
  measure recall.
- Sample, fixed before looking: per clip the emitted hits and bounces outside intro (< 20 s), inserts and outros, sorted by frame,
  evenly spaced (20 hits + 10 bounces per labelled clip). A new audit never reuses the frames of an earlier one.
- One tile per event: the event frame itself, with the ball-coloured moving blobs of the 8 frames before and after pasted in and
  numbered — independent of the pipeline's track — the event pixel ringed, the players table's ids at the foot points.
- Verdict: `correct` (a contact of the emitted type within 3 frames; for a hit a paddle contact), `false`, or `unclear` (left out of
  the rates, counted in the log). Hitter by shirt colour against the roster. **From M3 round 6 (2026-11-19, SPEC v2.10): a
  contact or a floor contact in dead time (pre-serve dribble, pickup, feeding the ball back, a rolling ball) emitted as an event
  is `false`** — the product's events are the ones of play; earlier audits mark such verdicts `dead_time: true`. The log goes to `qc/audits/` (frames and verdicts, no
  imagery); the builder can rebuild any tile from frame and clip.

## 4. Manual-action count (DECISIONS D11)
For each D-OWN match QC counts, in `pba review`: roster clicks (assign/confirm), identity ops, rally/score ops, and the wall-clock minutes a
person needs for a clean result. Reported per hand-back as a trend; target ≤ 2 minutes per clean match. Not a gate, but a regression here is
a finding.

## 5. Coach review form (AC-7.5)
Five questions answered by the owner/coach on one report: (1) which three numbers would you act on this week? (2) which number do you not
believe, and why? (3) which clip link was wrong? (4) what is missing that you look for after a match? (5) how long did reading take?
Every "do not believe" and every wrong clip is a finding.

## 6. External baseline (DECISIONS D9, informational)
Once, on one at-spec clip: run PB Vision (owner's account) and compare rally count, serve/return stats and the clip list with ours. Reported in
CURRENT › QC log; never a gate.

## 7. QC's own error budget
QC made four wrong gates in rounds 8–15 of 2026-11-08. Rules to avoid repeating it: a new gate is written as a test with a passing control
scene before it is applied to the builder's code; thresholds come with the sample size and a binomial/normal CI; a gate that the frozen set
of the milestone does not contain is not applied (P1); QC's own labels are audited (§3).

### 3c. Recall without labels (added 2026-11-16)
- `qc/probes/m3/pub_crossings.py`: in a rally the ball crosses the net only off a paddle, so two consecutive bounces on opposite
  sides need a hit between them by the first bounce's side. The share of such crossings explained is a lower bound on recall
  for strokes after a bounce. Validated: 1.000 on the simulator's truth; on `e278744` 12 of 12 unexplained crossings of the two
  roster clips were missed paddle contacts on QC's strobes (the log is in the round's audit file under `crossings`).
- With every verdict QC also checks which true events of the previous audit are still emitted (a retention check).
- Precision still comes only from the audit (3b); recall in full only from the owner's labels (AC-3.5).
- Corrected 2026-11-16 (round 4b): bounces inside overlays and end changes (± 1 s) and pairs across a jump cut are left out —
  a promo card made a ball-coloured blob that the build took for a bounce. On `db8da2a` 6 of 24 judged unexplained crossings
  were a false bounce (net 4, overlay 1, other court 1): the probe's denominator carries the build's bounce errors, so its value
  is read with the strobe sample, never alone.
- The audit sample (3b) is drawn with a fixed seed from the events outside intro, inserts, outros, overlays and end changes;
  roster clips 16 hits + 6 bounces, `pirates-women` 10 + 4 (from round 4b; its tiles stay noisy on the green court).

### 3d. Verification sampling instead of labels (added 2026-11-19, DECISIONS D20)
No development ground truth is labelled by hand. Every verdict on D-PUB uses:
- **Precision:** ≥ 60 emitted hits and ≥ 20 bounces per roster clip (women: 30 + 10, reported), drawn with a fixed seed from the
  events outside intro / inserts / outros / overlays / end changes and ≥ 60 frames (from 2026-11-21: ≥ 15 frames, a different
  contact — at 60 frames Daytona's pool ran out at 31 hits after seven audits) from every earlier audit, stratified by the
  build's event confidence (tertiles, weighted back). Judged on strobe tiles (3b rules). Reported with a Wilson 95 % interval;
  a gate is met when the point estimate meets it and the interval is printed beside it.
- **Recall:** the crossings probe (3c) and ≥ 30 **miss-check windows** per roster clip — random 2-s windows inside the build's
  rallies (and 10 outside them), judged on a strobe of the whole window: every visible paddle contact and floor contact is
  counted, found (an event within ± 3 frames) or missed. Recall = found / (found + missed), Wilson interval.
- **Rallies:** `qc/probes/m3/pub_rallies.py` (serve from behind the baseline, serve landing, no event outside a rally, durations)
  on every clip; strobe stills of rally edges proved undecidable (2026-11-19), so rally start / end is checked by the owner on
  video in his calibration (10 random rally edges played back) and by QC on full-frame strobes only where the probe flags one.
  From 2026-11-20 the rally referee is `qc/probes/m3/pub_score.py`: on edited videos with a score overlay (Daytona, women)
  each change marks a rally's end (QC-checked at 8 changes: the rally ends 0–2 s before it, players walk 1–4 s after it);
  `pub_rallies.py` is reported (its serve rule is also a decoder rule since round 7).
- **Dead time on stills (2026-11-20):** when a strobe tile cannot tell play from dead time, QC judges on a context strip —
  the full frame at −1, −⅓, 0, +⅓, +1 s — by the players: ready positions and a continuing exchange = play; walking,
  standing upright with the ball in hand, a ball fed to the server, a ball at rest = dead time. Still undecided = unclear.
- **The builder as judge (2026-11-20):** QC shuffles 10 of the builder's own-sample events per roster clip into its own tiles,
  blind, and reports the agreement on the decided ones (round 7: 14/16, both differences QC stricter).
  Round 8: 19/20 — the one change was QC's own: a tile judged alone (K8O07) that its context strip showed as a feed. From
  2026-11-21 QC opens the context strip for every hit or bounce whose players are not plainly in a rally, before the verdict.
- **The builder's sample as the measurement (2026-11-21, DECISIONS D23):** from M3 round 10 the builder's full-size sample
  (ledger committed as `docs/M3_ROUND<n>_AUDIT.jsonl`: seeds, strata, populations, per-item verdict and note) is the round's
  measurement when QC's blind re-judge of ≥ 24 of its items (12 per roster clip, context strip each) agrees on ≥ 85 % of the
  decided ones; below that QC draws its own full-size sample. QC always reproduces the run on L, runs every probe and the dev
  set, and keeps its right to a fresh sample of its own (it draws one for every milestone close). Round 9: 19/20.
- **Two-stage re-judge (2026-11-26, M5 round 1):** when the first blind draw of 24 agrees on fewer than 85 % of the decided
  items and every difference has the builder stricter than QC (an event the builder calls false or dead that QC called
  true — the sample then under-states precision), QC draws a second blind 24 (new seed, the first draw's items excluded)
  before deciding; the builder's sample stands when the pooled agreement is ≥ 85 %. A difference where the builder is the
  more lenient one, or a pooled agreement below 85 %, means QC draws its own full sample. M5 round 1: 20/24, then 21/22,
  pooled 41/46 = .891 (3 of the first draw's 4 differences were QC's own, dead time read as play).
- **Sampling from M4 (2026-11-21, Question 31):** a fresh sample excludes ±15 frames of QC audit events only (the dev set);
  earlier builder sample items may be drawn again, since every gate run is leave-one-clip-out and keeps them held out. A clip
  with fewer than 30 miss-check windows reports its n.
- **"Never worse" (AC-4.5, AC-4.6):** paired dev-set counts compare strictly; a sample estimate is worse only when its 95 %
  Wilson upper bound falls below the earlier point estimate. **Paired first (2026-11-23):** when a sample estimate reads
  worse, QC checks the sample's events against the earlier build's LOCO run; if the earlier build emitted the same sampled
  events, the false ones included, the difference is the sample's, not the build's, and the rule is not breached (M4
  round 1: Orlando hits .917 vs .986, 79/80 sampled events and all 5 false hits emitted by round 10).
  **Difference audit (2026-11-24):** when the pairing leaves new errors, QC judges the whole difference between the two
  builds for that event type on the roster clips (events emitted by one build and not the other, ± 3 frames; judged on
  context strips without knowing the set) when it holds ≤ 60 events, and its net count of the error kind decides the
  guard: more errors added than removed = worse. M4 round 2: Orlando's dead-time bounces 2 added, 2 removed (not
  worse, the sample breach was the sample's); Daytona 3 added, 0 removed (worse, a finding, F-v2-56).
- **Winner referee (2026-11-23, AC-4.4 on D-PUB):** `qc/probes/m3/pub_score.py` also reads the overlay's states in
  `qc/fixtures/pub/<clip>_score.json` (read by eye by QC, every transition checked against the scoring rules): winner per
  point (the last decoded rally ending in the point's window), and on Daytona the server the overlay names against the
  point's first decoded serve. Control: the overlay's own outcomes as rallies give 41/41 winners and 33/33 servers;
  flipped, 0/41. pirates-women is rally scoring to 21 (the game ends 20–21), has no roster, and is reported only.
- **In-play precision (2026-11-21, DECISIONS D22):** true / (true + false events that are not dead time), reported beside the
  precision with dead-time events false; M3 gates the first, M4 (AC-4.5) the second.
- **Sample size:** the full sample above for any PASS; when the builder's own sample already fails a gate, QC may confirm the
  FAIL with half (30 hits + 10 bounces per roster clip), and says so.
- **Owner calibration, once per milestone:** 20 of QC's verdicts (stratified: hits, bounces, misses), re-judged by the owner with
  `pba label --mode verify` (Y / N / unsure). Agreement ≥ 90 % keeps QC's audits as the reference; below that, QC re-judges with
  the owner's notes and states the change. QC's audits are never shown to the builder before the verdict; afterwards they join
  the builder's dev set (`qc/audits/`).
