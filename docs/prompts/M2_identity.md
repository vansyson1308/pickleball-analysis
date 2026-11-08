> **SUPERSEDED 2026-11-08** by `docs/prompts/BUILD_BRIEF.md` and SPEC §5.4 v2. The layered design here is retired. Background only.

# M2 — identity redesign brief (QC, 2026-11-07)

Read this before touching `track/roster.py` again. It replaces "fix the next finding" with a design that cannot regress
the way rounds 1–6 did. SPEC §5.4 (rewritten 2026-11-07) is the contract; this file is how to meet it.

## 1. Why the last six rounds kept breaking

Facts from rounds 1–6:
- 34 QC findings. In round 6, 4 of 6 were regressions of cases the previous round handled.
- `roster.py` grew to 1084 lines, with about 90 `players:` config keys.
- It holds about 20 interacting special rules: pending people, slot hold / exit hold, takeover + alongside + offset ratio, promotion, idle release, preempt, revalidate rounds, leading-episode unlink, select-drop, merge (added then removed), round-the-post (added then removed), handover, the stage-1 net rule, and two evidence tiers.

Root causes:
1. **Online greedy decisions that cannot be undone.** Tracklets are decided batch by batch in time order. Every rule acts at a particular batch moment and mutates state:
   - It splits, trims, cuts, drops, releases or dissolves.
   - Later evidence cannot reverse it. Examples: F-M2-30 (a cut tail is never re-linked) and F-M2-21/27 (a slot is kept or lost forever).
   - The result depends on batch timing and processing order. Examples: F-M2-22 (box order) and F-M2-30 (a stray box elsewhere triggers the rule).
2. **Each fix is a new rule tuned to the test's geometry.** The rule's threshold matches the visible case, so the neighbouring case fails:
   - F-M2-25 was fixed for ≥ 1.5 s of overlap → F-M2-29 at 0.5 s.
   - F-M2-20 was fixed for "hidden behind" → F-M2-26 for "standing beside".
   - Evidence went to court-only (F-M2-22) → broke the drill (F-M2-24) → near-court tier → broke the 3-player drill (F-M2-33).
3. **A fixed roster of exactly 4 ids.** With more than 4 real participants, someone must be dropped wholesale, and the code picks by a heuristic "strength". This is where whole games or sessions of rows vanished: F-M2-19, -21, -28, -30, -32. It is now also against SPEC: substitutes get their own ids.
4. **Hard decisions in stage 1 that stage 2 cannot repair.** Examples: the net-side test on a filtered position (F-M2-31) and appearance splits that discard samples.
5. **No physical invariants in the output.** The product emitted an id that jumps 2.8 m in 0.17 s (16 m/s) and an id that is in two places at once. Nothing in the code checked for it, so only QC's scenarios could find it.
6. **Verification was per-case.** The builder's held-out checks were small variations of the visible test. Nobody swept each family (positions, timings, seeds, shirts) before hand-back.

## 2. Target architecture (four layers, each with one job)

Keep what works: candidate filter, cut-box foot points, CV Kalman in metres, appearance descriptor + Hellinger, smoothing, team convention, `tracking.warnings`.

**L1 Tracklets — pure, not long.**
- Stage 1 links detections frame to frame (Kalman + Hungarian, gating by kinematics and noise).
- A tracklet ends at any ambiguity it cannot resolve with high confidence:
  - two people's predicted positions within gate range of each other while boxes overlap or descriptors are missing;
  - a coast longer than a few frames;
  - an appearance change.
- Purity over length: stage 2 re-joins.
- No semantic rules here: no net rule, no court rule, no role logic.
- Duplicate boxes of one person are merged here, by a strict same-person test (box overlap + foot points within noise with no consistent offset). Nowhere else.

**L2 Person association — one global, offline solution.**
- The whole session is available, so solve it globally, not greedily. Suggested: min-cost flow / k-shortest disjoint paths over the tracklet DAG, or an ILP / lifted multicut on the tracklet graph. A windowed solver is fine if windows overlap and the stitched result obeys the same constraints.
- Nodes are L1 tracklets. Edges are possible continuations a → b (b starts after a ends). Edge cost:
  - motion (kinematic reachability from the actual endpoints, noise-aware);
  - gap length;
  - appearance (when both sides have it);
  - a cross-net prior that is cheap only where an end change is plausible (outside the sidelines / at a break) — a cost, not a refusal.
- Hard constraints:
  - (a) an edge exists only if physically reachable at ≤ `max_speed` from the real end sample (no extrapolation from a trimmed tail);
  - (b) a person never has two tracklets overlapping in time, unless L1 already merged them as duplicates;
  - (c) every tracklet belongs to exactly one person.
- The result is a set of persons (players and non-players alike). No dropping happens here: everything is somebody.

**L3 Roles — who is a player, when.**
- For each person and each time bin (≈ 1 s), a play score from his own behaviour:
  - graded, noise-aware distance to the court (depth uncertainty of the camera at that point);
  - movement during rallies;
  - synchronisation of that movement with rally starts and ends;
  - presence in the court.
- Calibrate it so these four behaviours land where SPEC puts them:
  - a server or a drill player 0.3–0.9 m behind the baseline during rallies → player;
  - a coach pacing 1.5 m behind or 0.5 m beside the court → non-player;
  - someone standing still in the margin → non-player;
  - a person standing in the court → player.
- Solve the role labelling jointly over time with a switching cost (Viterbi / DP or small ILP), under the constraint ≤ 2 players per side per bin.
  - Competition only decides between two player-like people.
  - A free slot never makes a non-player a player (F-M2-33).
- A warm-up hitter is a player while he drills and stops being one when he stops (F-M2-27).
- When three player-like people share a side, the person who goes on playing takes the slot from the moment both play. Examples: a warm-up hitter still on court as the partner walks on, or a player walking off as the substitute walks on. The existing tests expect this: nR from 14 s in the warm-up coach test; nR's 0-60 s and the substitute from 66 s.
- Persons who play after the match (the next group warming up at the end of own1) simply get further ids — accepted.

**L4 Ids.**
- Persons who are players at the reference frame → `A1 A2 B1 B2` (team convention as now).
- Every other person who is a player at some time → next number of the team on whose side he plays (`A3`, …).
- A person keeps his id for every stint (drink break, rotation).
- Rows of a person are output only while he is a player (plus short gaps, interpolated as now).
- Uncertain links are reported in `tracking.warnings`.

## 3. Hard invariants — enforce in code and in unit/property tests

- I1: consecutive rows of an id never imply a speed above `max_speed_mps` + noise allowance.
- I2: an id is never in two places in the same frame, and its rows come from one L2 person.
- I3: ≤ 2 player ids per side and ≤ 2 per team in any frame (1 in singles).
- I4: no deletion of a person's rows by a decision about a later time. Running on frames 0..T and on 0..T+Δ gives identical L2 persons and L3 roles for t < T − horizon (a horizon of ~60 s is fine).
- I5: the output is invariant to the order of boxes within a frame and to stray detections elsewhere in the image.

Add a cheap runtime self-check: `metrics.json › tracking.invariants` with counts of I1–I3 violations, which must be 0. Add property tests that feed random scenes through and assert I1–I5.

## 4. Engineering rules

- One decision, one place:
  - no rule may undo another's output;
  - nothing may cut, drop or release rows after the solver;
  - L2 and L3 are pure functions of their inputs.
- Few, physical parameters:
  - every threshold is in metres / seconds / sigmas, scaled by measured noise;
  - target ≤ 25 identity/role keys in `players:`;
  - delete keys that no longer apply.
- Complexity budget:
  - L2 + L3 + L4 ≤ ~700 lines;
  - cost O(n log n)-ish in tracklets;
  - roster at 108k frames ≤ 60 s (probe_scaling).
- Reuse the existing unit tests only where they test behaviour SPEC still wants. Delete tests of removed mechanisms and say so in the log.

## 5. Verification before every hand-back

1. Build a scenario-family generator (yours, in `tests/unit/` or `tools/`; not QC-owned). It covers every family in F-M2-1..33 and the new SPEC behaviours:
   - end changes: lanes, bench, same lane, quick change, handshake first;
   - coaches: warm-up who leaves, stays, stands, paces, demonstrates;
   - static and pacing bystanders at the margins and behind the baselines;
   - players hidden, beside a coach, at the post, at the net, picking balls out of the net, fetching balls, on a drink break;
   - duplicate boxes, constant-offset copies, stray boxes;
   - stacking with distinct and same shirts;
   - drills from behind the baseline, 3-player drills;
   - substitution and rotation;
   - low camera, 2 px and 8 px noise.
2. Randomise positions, distances, timings, durations, seeds and shirts (distinct / same / none) within each family's realistic range. Every generated path must be physically possible (≤ 8 m/s; use the QC helper `_assert_physical` idea).
3. Run ≥ 300 random scenes and report the pass rate per family. Expected 100 %. Any failure is either fixed at its cause or listed with the reason it is physically undecidable (e.g. identical shirts and a real crossing with no motion difference). QC judges those.
4. Report: full pytest + ruff, all acceptance cases, I1–I5 property tests, probe_scaling (10.8k / 21.6k / 108k), 8 px numbers, lowcam p90, own1 coverage from saved detections.

## 6. Process (two phases)

**Phase A — design (no production code).**
- Write `docs/design/M2_identity.md`:
  - L1–L4 data structures and the solver chosen, with its cost terms and constraints written as formulas;
  - how each of F-M2-1..33 is handled by construction (one line each);
  - the parameter list;
  - the invariants;
  - the generator's families and ranges.
- Commit on branch `m2-redesign` with the generator skeleton and the I1–I5 property tests (they may fail now).
- Hand back. QC reviews the design before Phase B.

**Phase B — implementation.**
- Implement on `m2-redesign`. It may replace `roster.py` wholesale; keep the public API (`analyze_detections`, tables, `person_descriptor`).
- Merge origin/main, run section 5, hand back.
- QC then runs its own held-out families, which you have not seen, plus own1 / Windows.
