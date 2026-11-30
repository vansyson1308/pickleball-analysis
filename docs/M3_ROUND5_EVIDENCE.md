# M3 round 5 — evidence (builder, 2026-11-19)

Builder: Claude Code on the owner's PC (DECISIONS D19). Base: the round-5 work in progress QC checked on 2026-11-19
(`efbf266` + uncommitted tree; QC re-ran it on L with identical numbers) — called **WIP** below. Commits of this hand-back:
`c5c93fb` (pytest-xdist), `676a2b8` (part C, pushed first), `d760dea` (A+B), this document.

## Hypothesis of the round and what changed
SPEC §5.6 v2.9: one layer finds contact candidates (judged on recall), a second types them from stored evidence; until
labels exist only physically unambiguous types are applied. QC's 2026-11-19 changes: a fitted depth never vetoes or retypes
(F-v2-36); find why the 17 judged crossings miss a visible contact (F-v2-37); fix the unambiguous mistypes (F-v2-34).

| Part | Change (files) |
|---|---|
| C | `pba label --mode contact`: `rallies[].contacts_complete` (key `C`), verdict on the candidate within ±3 frames only, frame stays after a verdict, Space pauses on candidates, server = first paddle after `S`; `pba eval-events`: recall / bounce recall in complete rallies, precision in every labelled rally, coverage printed, unjudged hits counted, overlapping rallies merged, wrong-video labels refused; owner protocol in `docs/LABELS.md` (`label/model.py`, `label/tool.py`, `label/eval_events.py`, `cli.py`) |
| A | `events/contacts.py::assess`: the fitted contact depth (`on_ground`, lifted, `flights_outside`) is evidence only, never a type; hitter reassignment kept (2-D player contradicted, another consistent) |
| B2 | `events/hits_cleanup.py`: two paddle estimates of one impulse (the 2-D F-test finds no second impulse) are one contact whoever each copy names |
| B4 | `events/contacts.py::place`/`box_scale`: a 2-D upward turn typed floor within a player's reach becomes his contact when the box size excludes the floor under the pixel, fits the player's depth, and the two places are far enough apart in depth for the size to tell — calibrated per clip on floor contacts away from every player (no fitted depth) |
| tool | `tools/replay_stage.py` (stage replay on the frozen D-PUB runs; promotes `runs/m3r5/harness.py` + `trial.py`) |

Budgets (`qc/probes/m3/keys.py`): 27 keys (≤ 28, `ball:` 14), ball + event + contact code 1,349 lines (≤ 1,350).
No key added; `contact_height_m`, `max_player_dist_m`, `min_contact_conf` reused.

## Simulator (W, `.venv` numpy 2.2 / pandas 2.3)
| Gate | WIP | after |
|---|---|---|
| AC-3.1b `clean` hits (≥ .92 / .92) | PASS (QC) | **281 / 22 / 12: P .927 R .959 PASS** |
| AC-3.1b `weak_detector` (≥ .85 / .80) | 258 / 46 / 35: .849 / .881 (QC) | **256 / 44 / 37: P .853 R .874 PASS** |
| AC-3.1 bounce F1 `end_change_match` (≥ .90) | PASS (QC) | **199 / 5 / 40: .898 FAIL** (auto and roster, acceptance suite) — Questions 5 |
| full acceptance suite (`pytest -n 6 --dist loadfile tests/acceptance`) | green except as QC noted | **161 passed, 151 skipped, 2 failed** (the two AC-3.1 bounce F1 cases above); 1 h 05 min wall, partly under load |

Decomposition of the simulator's errors (`runs/m3r5/r5b/sim-B12-decomposition.log`): weak false hits 44 = 22 with no GT
contact within 10 frames, 12 at a GT bounce (2-D typed hit near a player; 1 of them lifted), 6 duplicates of a matched hit
(2 renamed by depth), 4 near an unmatched GT hit; clean bounce F1: all 5 false bounces lie within 3 frames of a GT hit (far
contacts with no player inside the 1.5 m reach sphere), of 40 missed bounces 18 are typed hit near a player, 16 have no
candidate, 4 are foreign (GT bounces 13–14 m beyond the far baseline). Part A alone moved bounce F1 from PASS to .898 (pytest,
auto and roster): the fitted depth had retyped those 2-D hits as floor.

## D-PUB (final: `pba reanalyze` on copies of the frozen runs, idle machine, clips one after another)
| | orlando WIP → after | daytona WIP → after | women WIP → after |
|---|---|---|---|
| AC-3.5b crossings explained | .808 (105/130) → **.828 (101/122)** | .706 (84/119) → **.777 (87/112)** | .562 (18/32) → **.594 (19/32)** |
| wrong side / unexplained | 2 / 23 → 2 / 19 | 2 / 33 → 2 / 23 | 4 / 10 → 4 / 9 |
| hits / bounces | 575 / 412 → 600 / 386 | 470 / 361 → 499 / 331 | 385 / 210 → 416 / 202 |
| contacts paddle/floor/none/foreign/hand | 575/412/21/12/1 → 600/386/21/6/1 | 470/361/20/9/1 → 499/331/20/6/1 | 385/210/10/313/0 → 416/202/10/283/0 |
| AC-3.5a far / no row / behind | .009 / 0 / .006 → .008 / 0 / .005 PASS | .002 / 0 / .000 → .004 / 0 / .002 PASS | .010 / 0 / .015 → .010 / 0 / .014 PASS |
| AC-3.0c flight correct / wrong | .993 / .000 → .993 / .000 PASS | .974 / .013 → .974 / .013 PASS | — |
| AC-3.0b flight+second | .993 / .000 PASS | .960 / .012 → .960 / .012 PASS | — |
| anchors (QC ball kinks) | 7 / 9 → 7 / 9 | 5 / 7 → 5 / 7 | — |
| shots with a speed | 141 → 163 | 156 → 170 | 70 → 75 |
| `ball_events_seconds` (budget W) | 116.5 s ≤ 185 PASS | 136.2 s ≤ 305 PASS | 67.1 s ≤ 132 PASS |
| players.parquet sha256 | `458ae1e7…314b` unchanged | `f764a1ce…a9b` unchanged | `04a318c5…c12a` unchanged |

WIP column: the same stage replayed with `tools/replay_stage.py` (reproduces QC's trial c2: 575 / 470 / 385 hits).
Part A alone (replay): .811 / .728 / .594.

## Depth reassignment of the hitter (part A)
Per clip (final): Orlando 32 (cross-net 24), Daytona 27 (cross-net 20), women 16 (cross-net 14). Cross-net, Daytona:
3508 A2→B2, 5288 B2→A1, 11806 A2→B2, 12704 A2→B2, 12729 A2→B2, 14086 A2→B2 (QC D01: right), 14195 A2→B2, 22352 A2→B2,
24693 B2→A1 (a lifted floor bounce, see below), 24713 B2→A1, 27565 B2→A2, 29687 B1→A1, 31111 B1→A1, 31378 A2→B1,
32742 A2→B1, 43052 B2→A1 (D03 right), 45130 B2→A1, 45151 B2→A1 (D04 right), 48036 B1→A1, 53312 B1→A2. Orlando: 283, 585, 602, 642 B1→A1; 1499 A1→B2; 3916,
3944, 14599, 15356, 16428, 28147, 48756 A1→B1; 22504, 28529, 44839, 47495 A1→B2; 24861, 40201, 40229 A2→B2; 26163 B2→A2;
26370, 26379, 43364 B2→A1; 32684 B1→A1. Full lists: `runs/m3r5/r5b/reassign.py final`. On the dev audits the matched true
hits carry the right hitter in 77 of 78 (E39: a same-side reassignment B2→B1 is wrong).

## Typing on the dev audits (rounds 3, 4, 4b + X412/X414; `runs/m3r5/r5b/dev_table.py`)
| QC category (n) | WIP | after |
|---|---|---|
| verified true hit (82) | paddle 78, floor 1, foreign 1, no candidate 2 | paddle 78, floor 1, foreign 1, no candidate 2 |
| verified true bounce (45) | floor 45 | floor 44, paddle 1 (F128: a 2-D hit the fit had retyped — part A) |
| floor bounce typed hit (E12, E50, G209, G236) | paddle 4 | paddle 4 |
| contact typed floor (E59, X412, X414) | floor 3 | paddle 1 (E59), floor 2 |
| ring without contact (G238, G253) | paddle 2 | paddle 2 |
| another court (E37, E38, E49, E64–E66, E68, E70) | foreign 5, none 1, paddle 2 | foreign 4, none 1, paddle 3 (E70 was foreign by `flights_outside`, a fitted depth) |
| ball in the hand / at the feet (23) | paddle 22, none 1 | paddle 22, none 1 |
| false bounce (G218, G219, G240) | floor 3 | floor 3 |

Retention: verified true hits still emitted as `hit` **78 / 82 = 95.1 %** (gate ≥ 95 %).
What separates, measured on the dev set (`runs/m3r5/r5b/floor_evidence.py`): the box size places a ball either on the floor
under its pixel or at a player's depth; at verified true bounces behind a nearer player the size depth sits on the ground point
(size/ground 1.0–1.1), at verified true hits on the player (size/player median 0.95), at the two missed far contacts X301/X404
on the player (0.79 / 0.69 vs ground 1.69 / 1.91). The floor bounces typed hit (G209 reads "at the player"), the other-court
balls E37/E49 and the rings are **not** separable by any 2-D evidence I measured (height, reach, size, image turn, tangent):
left to round 6 (labels). No new hand rule (none I measured keeps ≥ 97 % of true hits); the WIP held-ball rule stays
(`hand` 1 / 1 / 0); left to round 6.

Tried and rejected (each measured; numbers in `runs/m3r5/r5-*.log`):
- *Ball below 0.2 m at the hitter's depth → floor* (dev: E12, G214, G215 caught, 0 of 79 true hits lost): on full clips it
  retyped 65 Orlando candidates and lost the far players' half-volleys X402/X403; crossings .811 → .791. Not unambiguous.
- *Size rule calibrated on hit candidates*: on the simulator 15 of 17 lifts were true bounces (scale biased by the reach
  offset, spread too small on exact boxes) → recalibrated on floor contacts away from every player + a 1-pixel floor.
- *Reverse size rule (a 2-D hit the size puts on the floor → floor)*: no effect on the simulator; D-PUB .835 → .802 / .783 → .752.
- *Reach as a vertical segment over 0.2–2.6 m* (for typing: sim clean .937 / .959 and bounce F1 .901, weak P .821; D-PUB
  .818 / .759) and *only for naming the player in reach* (sim unchanged, D-PUB .826 / .766). Reverted.
- *Size lift without the separability test* (B8): .835 / .783 (women .667 in the B7 replay), but strobes of 8 Daytona lifts: 3 contacts, 3 floor
  bounces lifted to hits, 2 unclear; on the dev set it lifted 2 women's true bounces. With the test (final): kept 5 seen
  contacts (42740, 44788, Orlando 1451, 18326, 35445), dropped 1 wrong (8130) and 2 right (26258, 28325), still lifts 2 floor
  bounces seen on strobes (Daytona 24693, 45486). QC's fresh audit will measure the rest.

## F-v2-37: the 17 crossings QC judged "missed visible contact"
Diagnosis per crossing from the 2-D layer (`runs/m3r5/r5b/cross_diag.py`, `cross_probe.py`, `cross_causes.py`): every break
`turns()` finds between the two bounces, the branch of `classify()` that typed it, the ray distance of each player, the
observations around the contact, and `turns()` re-run with a threshold relaxed (none of those found a new break).

| key | clip | bounces | 2-D break near the hitter? | cause | after |
|---|---|---|---|---|---|
| X301 | orl | 1406–1483 | yes, 1451, upward turn | far B2's contact typed floor (vertical image turn) | explained (size lift) |
| X302 | orl | 8408–8487 | no | ball unobserved 9 frames at far B1's contact (8420) | unexplained |
| X303 | orl | 16196–16272 | yes, 16216 | nearest player ray distance 1.6 m > 1.5 m reach | unexplained |
| X307 | orl | 50233–50294 | no | ball unobserved 9 frames | unexplained |
| X308 | orl | 52688–52751 | no | observed path smooth (return along the line of sight) | unexplained |
| X402 | orl | 13644–13715 | yes, b0 itself, typed hit | the fitted depth retyped it floor | explained (part A) |
| X403 | orl | 14565–14678 | yes, 14599, typed hit | fit retyped floor; 2-D hitter A1 (near) | explained (part A; depth reassigned A1→B1) |
| X404 | orl | 18306–18386 | yes, 18326, upward turn | far B2's contact typed floor, ground point off court → foreign | explained (size lift) |
| X405 | orl | 25924–26137 | no | ball unobserved 60 frames | unexplained |
| X406 | orl | 35445–35513 | yes, b0 itself | near A2's contact typed floor | pair dissolved (size lift: A2's hit, seen) |
| X407 | orl | 54859–54981 | no | ball unobserved 66 frames | unexplained |
| X310 | day | 5715–5776 | yes, b0 itself, typed hit | fit retyped floor | pair dissolved (part A) |
| X314 | day | 24628–24693 | no | b1 lifted to a hit — **wrong** (strobe: floor bounce behind the net) | dissolved, not truly fixed |
| X315 | day | 27329–27398 | no | ball unobserved 8 frames | unexplained |
| X316 | day | 39062–39183 | no | ball unobserved 53 frames | unexplained |
| X317 | day | 42740–42862 | yes, b0 itself | near B2's contact at the net typed floor | dissolved (size lift: B2's hit, seen) |
| X416 | day | 49042–49119 | yes, 49059 | hitter (near-left B2) has no players row: at the frame edge | unexplained |

Generic causes, all 17: track gap at the contact 6, smooth path along the line of sight 1, no player inside the reach
sphere 1, hitter without a players row 1, far/near contact typed floor (vertical image turn) 4 → size lift, 2-D hit retyped
floor by the fitted depth 3 → part A, wrong lift 1. The "bounce at the net in the image" of the WIP notes is where b0 lies
in 9 of 17, not a cause. No hit is created from two bounces on opposite sides.
Beyond the 17, the largest remaining cause in both roster clips is a 2-D break with **no players row for the hitter** (out
of frame at the near corners): of the unexplained crossings, 10 / 19 (Orlando) and 15 / 23 (Daytona) are a 2-D break with no
player within reach, and in 9 / 10 and 15 / 15 of those a roster player has no players row at that frame (break pixel at the
image edge, ray distance 2–5.6 m to the tracked players; `runs/m3r5/r5b/out_of_frame_final.log`). Interpolating the missing player's position between his rows would put him in
reach of 28 / 26 such breaks, but every such hit has no players row and AC-3.5a caps those at 0.02 — not done; Questions.

Daytona's 16 crossings of `daytona_lost_r3_hits` (AC-3.5b condition): explained 11 (3126, 4910, 6297, 19576, 19685, 24544,
39387, 42405, 42919, 44699, 47582); pair changed 4 — 5633–5715 (5715 is A2's hit now, part A), 13914–14144 (a bounce at
14004 between), 45130–45197 (45130 A1's hit), 45824–45889 (45824 B1's hit, size lift); wrong side 1 — 26149–26258 (26195
reassigned A2→A1 by depth; QC D02 "unclear").

## Part D — why the fitted contact depth is 2–6 m off at σ 0.05–0.5 m (investigation, no fix)
Measured on the 8 Daytona contacts D05–D12 and the dev audits' 56 verified true hits with a fit (`runs/m3r5/r5b/depth_d.py`,
`part_d.py`, `part_d_focal.py`):
1. **The error lies along the camera ray.** Median |error along the ray| 1.21 m (Daytona) / 0.88 m (Orlando) / 0.77 m
   (women) against 0.61 / 0.53 / 0.44 m across it (the latter is the reach offset itself). Error / stated σ: median 14.6 / 5.3 /
   2.6 (`runs/m3r5/r5b/depth_d_final.log`).
2. **Far contacts come out near.** D05–D10 (hitter 17–18 m from the camera): fitted depth / hitter depth 0.67–0.84
   (3–6 m toward the camera) on the flight *after* the contact (n = 33–58 points; D12 0.98); the flight *before* is short and
   erratic (n = 7–31, ratios 0.85–2.8) (`part_d.log`). Near hitters' away-going flights are mixed and often too far (1.07–1.36).
3. **Not the box-size depth term, not drag.** Refitting the same flights without the size term or without drag moves the
   median ratio by ≤ 0.03 (all true hits, flight after the contact: 0.96 / 0.97 / 0.94; D05 0.740 / 0.739 / 0.722; the largest
   single change D12 0.976 → 0.931 without drag).
4. **Not the focal length.** Re-solving the pose from the same 8 court points at a fixed focal ×0.8 … ×1.6 makes the far
   contacts consistent at ×1.2–1.3, but the court points then miss by 26–36 px rms (4.97 px at the calibrated 1,551 px):
   the points pin the focal (`part_d_focal.log`).
5. **σ is pixel noise only.** `ball3d.fit_flight` returns pinv(JᵀJ)·max(noise², median residual²): no term for the model
   (constant g, quadratic drag, no spin), the contact clock, the calibration, or box-centre bias.
Leading hypothesis (consistent with 1–5, not yet tested): **spin.** Topspin adds downward acceleration that a constant-g fit
reads as a nearer ball (a = f·g/Z); 0.67–0.84 is g/(g + 2…5 m/s²), typical Magnus for a topspin drive, and the far players'
contacts are mostly drives toward the camera; slices/dinks (lift) read too far. A flight moving along the ray carries little
other depth information (corner camera 2 m high).
Proposed fix, for round 6 or later: fit a per-flight vertical acceleration (Magnus) with a prior, or constrain depth at the
contact by the hitter (player-depth prior) instead of using the fit to judge the hitter; inflate σ by the calibration
covariance (court-point residuals through the pose) and a model term fitted on the simulator with spin; trust a contact depth
only when the incoming and outgoing flights agree. How QC measures: the dev audits' verified true hits with a fit — share
with |log(fitted/hitter depth)| ≤ log 1.1 and contradicted ≤ 5 % (the gate for the depth veto's return), split by
flight direction (toward / away from the camera); and D05–D12. Now: 26 of 56 within 10 % (0.46), 3 of 56 contradicted;
D05–D12 0 of 8 within 10 % (ratios 0.68–0.84, D11 1.81).

## Not verified / known gaps
- QC's fresh held-out audit (AC-3.5c) — by design not visible to the builder. My strobes of 12 lifts are a sample, not an audit.
- AC-3.5b Orlando .828 and Daytona .777 are below 0.85; AC-3.1 bounce F1 .898 < .90 (Questions).
- `pba eval-events` on the owner's labels: no labels yet.
- The final runs were measured before one last change that touches no event: a duplicate estimate of one impulse now
  stays a `contacts` row typed `none` with `evidence.duplicate = true` (it was dropped; AC-3.5c wants every candidate):
  hit/bounce events checked identical on a replay of Orlando and women (duplicate rows there: 18 and 12).
- Remaining uses of a fitted flight's *existence* (not its depth) in the typing, kept from the WIP and listed for QC: the
  box-size `foreign` rule applies only without a supporting flight (3 / 1 / 3 hits stay paddle only because a flight
  exists); the floor court margin widens by the flight's σ (1 women bounce); `one_sided` → `none` only without a flight.
  `size_model` (the box diameter fitted on flights) still feeds the evidence `size_depth_inside`.
- A `none` candidate (no velocity change) still bounds the flights it sits on (WIP behaviour), which shortens fits.
- A lifted contact can afterwards be reassigned by depth (3 of the Daytona lifts, among them 24693, a floor bounce).
- The size lift's 1-pixel box-edge error is the unit of the measurement, not a config key; `box_scale` needs ≥ 3 floor
  contacts (a median and its scatter).
- Scratch scripts and logs in `runs/m3r5/r5b/` (not committed).
