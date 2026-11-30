# M4 round 3 — evidence (builder, 2026-11-24)

M4's last round (DECISIONS D24; ACCEPTANCE M4 › "Round 3", Answers 37–40). Two parts, two commits, each measured on
its own:

- **A** (`7356e82`): shot types.
  - Hypothesis: a shot's SPEC 5.7 type follows from its own physics fit (launch, apex, landing, incoming speed) and
    the court. Where the fit cannot tell a rule, the shot is `unknown`.
- **B** (`166f8ad`): the simulator's point accounting.
  - Hypothesis: the kitchen rule never fired with ankles because the product never read the stream's own
    keypoints (F-v2-57). Each other failing case was traced to its cause and fixed where the cause is the outcome
    stage's.

Every D-PUB number is leave-one-clip-out with round 2's committed models (no retraining this round); women runs rally
scoring to 21. Simulator numbers come from QC's `analyzed()` on the gated scenarios, dumped once per code state
(`runs/m4r3/sim_dump.py`) and scored as `tests/acceptance/test_m4.py` scores them (`runs/m4r3/sim_metrics.py`,
`types_eval.py`).

## The M4 close: D-SYN gates after round 3

| Gate (`test_m4.py`) | Value | Round 2 | After A | After A + B | Status | Root cause where short |
|---|---|---|---|---|---|---|
| AC-4.1 `test_score.py` | 100 % | 82/82 | | 82/82 | PASS | |
| AC-4.2 rally count | exact 43 | 43 | 43 | 43 = 42 decoded + 1 inferred | passes by coincidence | (a) |
| AC-4.2 rally winner | all 43 paired, ≥ .95 | 37 of 40 paired | same | 37 of 40 paired | **FAIL** | (a) |
| AC-4.2 shot idx | ≥ .95 | .993 | same | .993 | PASS | |
| AC-4.2 shot type (macro) | ≥ .85 | .222 | **.908** | .908 | **PASS** | |
| AC-4.2 two-bounce faults | ≥ .90 | 14/18 | same | 14/18 | **FAIL** | (b) |
| AC-4.3 final score, 3 full games | ≥ 90 % exact | 0/3 | same | 0/3 (1–0, 9–1, 10–8 vs 11–9, 11–1, 11–9) | **FAIL** | (c) |
| AC-4.3 parity: injected / false alarms | all / ≤ .10 | 4/4, 2/12 | same | 4/4, 2/12 = .17 | **FAIL** | (d) |
| Kitchen faults reported (no pose) | ≥ .90 | 7/9 | same | 8/9 = .889 | **FAIL** by one | (e) |
| Kitchen faults called with pose | ≥ .85, false ≤ .05 | 0/15, 0/126 | same | **13/15 = .867, 0/124** | **PASS** | |
| AC-4.6 simulator hit recall clean / weak | ≥ .92 / .80 | .952 / .826 | same (no event moves) | same | PASS | |

Root causes, traced per case by `sim-diagnose` on the dumps. By its report, its replay of `outcome.py` matched the
product's winners and parity; the replay itself is not saved.

(a) Three true rallies are not paired:
- 84.9 s: the serve was typed `foreign` (its ground point lies beyond the baseline). The decoder opened at the third
  shot, 2.7 s late.
- 159.0 s: the serve and its bounce had no candidate; the rally opened at the return, 1.1 s late.
- 250.5 s: a serve that goes out. Both contacts were candidates, but their emissions (−0.81, +1.04) do not outweigh
  the serve-fault transition cost (2.94).

Of the 3 wrong winners: 1 is downstream of the missing 250.5 rally; 1 has no candidate for its last bounce and an
unseen serve; 1 is downstream of a game that started two rallies late. Layers: contact candidates and the decoder.

(b) Of the 4 two-bounce faults not called:
- the serve's bounce had no candidate, so the return read as a volley and a false fault came first;
- a candidate the decoder did not keep (a missed-contact cost);
- an identity swap made the next serve contradict the fault;
- the serve had no candidate, so the rally opens at the return.

Layers: contact candidates, the decoder, identity.

(c) Seed 201:
- The opening serve fault (4.7 s) is not decoded.
- A's setup is detected mid-rally at 198 s, and the decoder splits that rally into two. The same happens at 234.9 s.
- B1 / B2 tracks are swapped at 451 s.

Net, A is one point ahead and reaches 11–9 one rally early, so the reported final is the next game's 1–0.

Seed 202 (9–1 vs 11–1): A is two points short.
- A1's serve fault at 111.3 s is not decoded, so the next decoded serve (B1, 118.4 s) gives the 94.4 s point to B.
- The last rally (298.9 s) has no winner: its end is `unknown`.

Seed 203 (10–8 vs 11–9):
- The rally at 258.7 s opens at its fifth shot (264.4 s) and reads as A2's service fault, which costs A its point.
- B1's serve fault at 101.2 s is not decoded, so the next decoded serve (B2, 108.2 s) gives the 84.2 s point to A
  (its end is `unknown`). That is B's missing point; it reads the same in every dump this round, `simdump0` included.
- A1's serve fault at 417.8 s is not decoded either; it costs no point.

Layers: the contact layer, the decoder, identity.

(d) Of the 2 false alarms: one comes from a split rally (the decoder turned a third shot into a serve and a service
fault); one from a B1 / B2 swap. Layers: the decoder, identity.

(e) The 9th fault is decoded as shot 2 (the decoder's index), so it reads as a two-bounce fault.

None of (a)–(e) is in the outcome stage.

By `sim-diagnose`'s report (its trial code and outputs are not saved), decoder-side changes tested on the dumps fix
no gate without a cost elsewhere:
- Merging split rallies: winners up in 4 scenes, but parity false alarms 2 → 6/12.
- Starting unseen-serve rallies at their incoming flight: +1 pair, no loss, but 40 → 41 of 43 still fails the
  winner test, and the decoder has 2 lines left under its cap.

These gates are reported to the owner with these causes (D24: no round 4).

## Part A — shot types (AC-4.2)

**What changed (`events/shot_types.py`, new, 212 lines; `pipeline.py`)**
- After the outcome stage, every shot after the serve and the return gets its SPEC 5.7 type. A moves nothing else.
- **The flight is the physics fit** (AGENTS.md: ball 3-D and speed only from the physics fit). `flights()` refits
  exactly the candidate arcs `reconstruct` fits: `physical_arcs` with gravity and drag, on the same ball rows,
  candidates and size model. A decoded hit maps to its candidate through `contact_id`. Only fits `reconstruct`
  keeps count (valid, not off the court, the shot has a `speed_out`).
  - launch: the outgoing fit's vertical velocity at the contact;
  - apex and landing: the outgoing fit integrated to the floor, so a ball taken before it lands, or leaving the
    picture rising, still has both;
  - incoming speed: the incoming fit's speed at the contact, never above the physics bounds:
    - the previous consecutive shot's launch speed plus its fall from its apex (drag and bounces only slow the ball);
    - after a decoded bounce just before the contact, the speed the ball reached that bounce with.
    A bound alone can rule out a fast ball, never prove one.
- **The rules** are SPEC 5.7's, with the existing `shots.*` keys (no new key), in QC's order (`qc/sim/shot_ref.py`):
  overhead, lob, speedup, reset, dink, drop, drive. Each rule is true, false or cannot be told. The first true rule
  types the shot; one that cannot be told before it makes the shot `unknown` (an earlier type might apply).
- Speedup is "cannot tell" when an `unknown` sits among the previous two shots.

**A moves no contact, event or rally.** Events, rallies, contacts, players, ball and the shots' other columns are
identical before / after on all 8 simulator scenarios and the 3 D-PUB clips (`runs/m4r3/same_tables.py`).

**Simulator (A alone).**
- `end_change_match` macro .222 → **.908**: serve 1.0, return 1.0, lob .97, drop .92, dink .89, drive .82,
  overhead .90, reset 1.0, speedup .67 (3 shots).
- Other scenarios:
  - full games .919 / .921 / .925; two_bounce .939; nvz .938; nvz_pose .962;
  - parity_errors .78, where the misses are the decoder's shot indices (an overhead decoded as the return, lobs as
    serves).

**D-PUB type mix (rally shots; LOCO)**

| Clip | Shots | unknown | serve | return | drive | drop | reset | dink | lob | overhead |
|---|---|---|---|---|---|---|---|---|---|---|
| Orlando | 284 | 163 | 55 | 49 | 5 | 7 | 4 | 1 | 0 | 0 |
| Daytona | 310 | 218 | 32 | 34 | 6 | 5 | 5 | 8 | 1 | 1 |
| women | 104 | 65 | 16 | 18 | 3 | 1 | 1 | 0 | 0 | 0 |

- Of the shots A types (those after the return), 163/180, 218/244 and 65/70 are `unknown`: A typed 17, 26 and 5
  shots.
- Most `unknown` shots have no fitted outgoing flight at all: 122, 146 and 53 of them have no `speed_out`.
  - That is the contact layer's 3-D fit on real footage, not the rules. F-v2-36 is the likely cause; it is not
    measured this round.
- The type mix is reported, not gated.

**Iterations (simulator gate, `end_change_match`)**

| Version | Macro | Why it changed |
|---|---|---|
| ball-table path: finite-difference launch and incoming speed, ballistic landing | .902 | review: launch read 0.08 s late (−0.8 m/s bias), window constants not in config, 3-D not from the physics fit |
| refit cut at the decoded events | .863 | a fit spanning an undecoded bounce |
| refit of reconstruct's candidate arcs | .889 | incoming fits across a bounce read too fast |
| + the energy cap on the incoming speed | .893 | the bound was read as a measurement |
| + a bound only rules a fast ball out; the bounce cap | .906 | |
| + only reconstruct's kept fits; the bounce cap only after a decoded bounce (shipped) | **.908** | review 2 |

## Part B — the simulator's point accounting

**What changed (`detect/pose.py`, `events/outcome.py` 427 / 450 lines, `pipeline.py`)**
- **Kitchen with ankles (F-v2-57).**
  - Cause: the product never read the stream's own keypoints (`FrameDetections.pose`, SPEC 4.1). Pose came only
    from a frozen `pose.parquet`, which QC's harness does not pass, so the kitchen rule never had an ankle.
  - Fix: without a frozen pose, the pose table is built from the stream (`stream_pose`). It uses the (frame, player)
    targets `pba pose` chooses (the player's detection box, the ball in his reach), on the 2-D track before the
    contacts.
  - The contacts' pose evidence reads it too. On `nvz_faults_pose`, contacts move (clean pairs 126 → 124). On
    D-PUB the frozen pose still wins, and nothing changes.
  - The ankles, the camera and the rule were right: at the one miss with ankles seen (206.37 s), they read
    0.56–0.68 m inside (truth .58).
- **Answer 38.** Each kitchen-candidate hit records the share of its momentum window that sees both ankles
  (`nvz_seen_frac`, in the hit event's attrs; 104 / 132 / 50 hits on O / D / W). One ankle seen inside calls the
  fault.
- **A shot whose own check cannot be told stays `unknown` when its ball ends the rally.** A kitchen or two-bounce
  fault at contact would come before the ball's end. The rally's end reason and winner are unchanged.
  - On D-PUB: 4 errors (Daytona 1 `error_net`; Orlando 2 `error_net`, 1 `error_out`) and 1 women `winner` become
    `unknown`.
- **Answer 37 (b)**, literally: after an unseen serve, the server is the serving team's one player behind the
  baseline in its setup before the first contact (`point.setups`), his partner in front of it by at least
  `rally.serve_line_m`. The rally is flagged `server_from_position`.
  - The server decides a winner; no point is inferred from him; a seen serve wins.
  - In doubles both serving players usually stand back, so it names 0 servers on the simulator and the roster clips
    and 2 on women. Neither changes a winner, a score or `parity_ok`; there is no measured effect.
  - An extension (both behind → the one diagonal to the returner) was built, measured and taken out, because Answer
    37 (b) does not grant it (Question 42). It names 10 servers on the simulator and 21 on D-PUB.
    - Gains: `end_change_match` winner +1; Daytona winner 21 → 23/41, server 15/22 → 19/26.
    - Costs:
      - `test_nvz_faults_called_with_pose` 13 → 12/15 (< .85), from a misread next serve;
      - AC-4.2 rally count 43 → 42, so `test_ac_4_2_rally_count_exact` fails: the named server removes the inferred
        row at 426.1 s, and Answer 37 says positions never remove a point;
      - women winner −1;
      - Orlando parity false alarms 25 → 37.

**Simulator (A → A + B)**
- `test_nvz_faults_called_with_pose`: called 0/15 → **13/15** (.867), false 0/126 → 0/124.
  - The 2 misses: 154.5 s is not decoded. At 206.37 s a missed bounce makes the third shot a false two-bounce fault,
    which ends the rally before the kitchen fault.
- `test_nvz_faults_reported`: 7/9 → 8/9.
- Everything else as A (the table above).

**D-PUB (A → A + B, LOCO).**
- Contacts, players, ball and rallies are identical on the roster clips. Events differ only in their attrs
  (`nvz_seen_frac`), so no event is added and F-v2-56 cannot grow.
- Daytona winner / server per point 21/41 / 15/22 (round 2's); kitchen faults O / D / W 3 / 1 / 0.
- `pub_score` Daytona .878 / .879 / .05 PASS; dev set 173/216, 22/81.

## Final runs, guards, sample
**Final runs**
- `pba reanalyze` at `166f8ad` (`runs/m4r3/final_all.sh loco`, `runs/m4r3/loco`). The PC was idle, and the clips ran
  one after another.
- Every table is identical to the B trial runs on all three clips.
- Against round 2's final runs (`runs/m4r2/loco`):
  - contacts, players and ball are identical;
  - events are identical except the hits' attrs, which gain `nvz_seen_frac` and nothing else;
  - rallies are identical on the roster clips. On women, rallies 12 and 22 gain the formation-named server (B1, flag
    `server_from_position`), and their winners are unchanged;
  - shots are identical except `shot_type` and `outcome`.

**Guards**

| Guard | Result |
|---|---|
| AC-4.1 | 82/82 |
| AC-4.5 / AC-4.6 never worse | Paired with round 2's build: every sampled false or dead event is emitted there too, and every missed contact is missed there too. No event changed this round, so QC's difference audit (3d) has no changed event. Against round 10's build (AC-4.6's baseline), Orlando's in-play hit precision reads worse by the rule, and 3 of its 4 errors are new. They have been emitted since M4 rounds 1–2, and their difference audit is QC's. Details below. |
| No net dead-time event added on the roster clips (F-v2-56) | 0: the events are round 2's |
| `pub_score` Daytona gate | .878 / .879 / .05, PASS (round 2's values) |
| Players byte-identical | yes, before and after every final run (sha256 458ae1e7…, f764a1ce…, 04a318c5…) |
| Budgets | unchanged (see "Tests, budgets, runtime") |
| Women stage runtime | **113.6 s** (≤ 132 s) |

**D-PUB shortfalls carried to M5 at these values (D24).** No event or rally moved this round on the roster clips,
so each value is round 2's, except the sample's, which come from a fresh draw.
- **AC-4.4, Daytona overlay** (`pub_score`):
  - winner per point 21/41 = .512 (gate .85); server per point 15/22. Round 2's A alone had 25/41.
  - Decoded points (AC-4.4's ±5 % item):
    - Of the overlay's 41 counted points, 30 have a build winner (`pub_score`'s 21/30).
    - Over the whole clip, 39 rows have a winner (38 decoded + 1 inferred), against the overlay's 51 changes.
    - Rows in all: 52 (51 decoded + 1 inferred).
  - Mismatches: the build gets 20 points wrong. 19 of them sit on a flagged row; 1 (642.9 s) has no row, so no flag
    sits there.
    - 18 rows end at the point: 16 flagged `score_mismatch`, 2 `low_identity_conf` only.
    - 1 is the inferred row at 865.0 s (`score_mismatch`, `inferred`).
    - Every Daytona row carries a flag (52/52).
  - End matched .878, one rally per point .879, dead after .05 (the `pub_score` gate, PASS).
- **AC-4.5:**
  - Daytona bounces, dead time false: .657 [.439, .824] on this sample (gate .90). Worse by the sample rule; not this
    round's on the pair.
  - Hits (O / D .933 / .900) and Orlando's bounces (.952) pass their gates (.85 / .90).
  - Dead-time contacts on the dev set: 22/81 (gate ≤ 5).
  - F-v2-56: 3 dead bounces, unchanged.
- **AC-4.6:**
  - recall pooled .775 / .760 (gate .85);
  - retention 173/216 = .801 (gate .95);
  - in-play hit precision .949 / .916 passes (.85).
  - Daytona's hitter .871 and in-play bounce precision .874 read below .90 on this sample; round 2's sample read .923
    and 1.000. The events and players are round 2's, so the difference is the draw.
- **Reported:** women winner per point 16/36; kitchen faults per clip O / D / W 3 / 1 / 0 (round 2's); the shot type mix
  in Part A's table (the final runs carry the same types).

**Runtime** (`run.json › ball_events_seconds`)
- O / D / W: 190.5 / 203.0 / 113.6 s (round 2: 127.1 / 140.4 / 79.4).
- On women, about half of the increase is A's shot-type refit. Orlando's and Daytona's +63 s are not attributed (not
  timed per step).
  - Timed on a copy of the women run (`runs/m4r3/time_stage.py`), with the PC busy with the sample's judges: 164.4 s
    in all, 27.0 s in the refit, 58.0 s in `reconstruct`, 3.2 s in the outcome stage. Its tables are identical to the
    final run's.
  - Scaled to the idle run, the refit is about 19 s of women's +34 s. This measurement does not attribute the rest.
- The refit repeats `reconstruct`'s own candidate fits. Reusing them would remove it, but that needs lines in the
  ball + event code (`track/ball.py`, `physics/*`, `events/hits*`, `events/contact*`), which is at its 1,500-line cap.

**Own sample** (`docs/M4_ROUND3_AUDIT.jsonl`; QC_PROTOCOL 3d, fresh seeds 20261342 / 20261352)
- How it was drawn:
  - on the final LOCO runs (`runs/m4r3/loco`, `166f8ad`);
  - 60 hits and 20 bounces per roster clip, 30 + 10 for women;
  - up to 30 windows inside rallies and 10 outside, per roster clip;
  - only ±15 frames of QC audit events are excluded.
- Seeds: precision 20261342 / 43 / 44, windows 20261352 / 53 / 54 (Orlando / Daytona / women).
- Daytona is 12 inside windows short (18 drawn): that is all its rallies allow with the spacing.
- How it was judged:
  - eight judges (subagents, images only, no tables), round 2's brief;
  - every precision item and window is decided; no precision item is `unclear`;
  - the ledger has 268 rows, sha256 `f4c5298c…`; the export checks the draw against the seeds and the table hashes.

| | Orlando | Daytona | women |
|---|---|---|---|
| hits true / false / dead / unclear | 56 / 3 / 1 / 0 | 54 / 5 / 1 / 0 | 20 / 7 / 3 / 0 |
| in-play hit precision | .949 [.861, .983] | .916 [.817, .964] | .740 [.552, .868] |
| hits, dead time false (AC-4.5) | .933 [.841, .974] | .900 [.799, .954] | .666 [.487, .807] |
| bounces true / false / dead / unclear | 19 / 0 / 1 / 0 | 13 / 2 / 5 / 0 | 10 / 0 / 0 / 0 |
| in-play bounce precision | 1.000 [.831, 1.000] | .874 [.628, .966] | 1.000 [.719, 1.000] |
| bounces, dead time false (AC-4.5) | .952 [.766, .992] | .657 [.439, .824] | 1.000 |
| hitter | 55 / 56 = .982 | 47 / 54 = .871 [.756, .936] | 19 / 20 |
| recall inside (= pooled: every outside window is dead time) | 55 / 71 = .775 [.665, .856] | 38 / 50 = .760 [.626, .857] | — |

**Never worse (3d, paired first).** The baselines are ACCEPTANCE's, as in round 2: AC-4.6 is never worse than M3
round 10, and AC-4.5 is never worse than the M3 closing. `runs/m4r3/paired_check.py` pairs each sampled error with
round 2's final LOCO build (`paired_r2.log`) and with round 10's (`paired_m3r10.log`).

| Measure | Baseline | Round 3 | By the sample rule | Paired |
|---|---|---|---|---|
| AC-4.6 in-play hit precision O / D | .986 / .858 | .949 [.861, .983] / .916 | Orlando worse (upper .983), as in round 2 | Round 2's build emits all 4 (false: P014, P070, P078; dead: P011). Against round 10's build, P014, P070 and P011 are new: they are M4 round 1–2's scorer, not round 3's. |
| AC-4.6 in-play bounce precision O / D | 1.000 / .900 | 1.000 / .874 [.628, .966] | not worse | both false bounces (DA43P012, P043) are emitted by round 2's and round 10's builds |
| AC-4.6 hitter Daytona | .887 | .871 [.756, .936] | not worse | players and hitters identical to round 2's |
| AC-4.6 recall pooled O / D | .766 / .778 | .775 / .760 [.626, .857] | not worse | round 2 missed all 28 too; round 10 found 1 (OR43W12, a bounce at f19379) |
| AC-4.5 hits, dead time false O / D | .965 / .818 | .933 [.841, .974] / .900 | not worse | — |
| AC-4.5 bounces, dead time false O / D | .952 / .849 | .952 / **.657 [.439, .824]** | **Daytona worse** (upper .824) | All 7 (2 false, 5 dead) are emitted by round 2's build and by round 10's: not this round's |

- Round 3 moves no event (events are round 2's except attrs), so every reading above is the build QC accepted in
  round 2, seen on a fresh draw. Daytona's 5 dead bounces are dead-time edges (F-v2-41; none is one of F-v2-56's
  three, and all 5 are emitted by round 10's build too): 2 balls fed
  across (P007, P034), 2 at rest by the net (P011, P056), 1 dribbling after it died in the net (P080).
- Women: of 7 false and 3 dead hits, 2 false (WO43P015, P040) and 2 dead (P010, P011) are new against round 10. All
  10 are emitted by round 2's build.
- In the windows, unclear details (which recall does not count): Orlando 12, Daytona 13.
  - Most are contacts at a window's edge or hidden by a player.
  - One false emission: OR43W08, a hit at f12072, 6 frames after the real return.
  - The judge of OR43W21–40 counted 3 contacts as missed even though they are hidden (off the frame's edge, behind a
    near player), because the ball visibly reverses. Read as unclear, Orlando's recall would be 55 / 68.
- The judges' hardest calls:
  - Orlando: P001 (a smooth path through the ring), P070 (the ring on a back, the ball beside it), W16, W24 / W25
    (hidden contacts);
  - Daytona: P043 (a paddle scoop typed bounce), P050 (contact about 4 frames off), W04 (one event for a bounce and a
    hit 3–4 frames apart), W05;
  - women: P001, P028 (a ring at a player's feet), P040.

## Tests, budgets, runtime
- `ruff check .` and `ruff format --check .`: clean.
- Unit: 522 passed at `166f8ad` (19 min, `runs/m4r3/unit_B.log`); A alone: 519 passed.
- AC-4.1 `test_score.py`: 82 / 82.
- Acceptance (`-n 6 --dist loadfile`, 66 min, at `166f8ad`; `runs/m4r3/acceptance.log`): 251 passed, **5 failed**, 61
  skipped. Round 2 had 249 / 6 / 61; QC added `test_nvz_faults_called_with_pose`.
  - Now passing: AC-4.2 shot type and the kitchen with pose.
  - Failing, all in `test_m4.py`:
    - rally winner (the test first requires all 43 true rallies paired: 40);
    - two-bounce (.778);
    - final scores (0/3);
    - parity (false alarms .167);
    - kitchen reported (.889).
  - Each one's root cause is in the table at the top.
- Budgets (`keys.py`: OK):
  - lines: ball + event + contact 1,500 (cap 1,500); decoder + point 518 (cap 520); scorer 160 (cap 250); outcome 427
    (cap 450);
  - keys: 27 / 28 (ball 14, hits 11, bounces 2); `rally:` 7 / 8, `pose:` 6 / 6, `rules:` 3 / 4, `scorer:` 1 / 4.
  - `events/shot_types.py` (212 lines) is counted in no budget (Question 41).
- Stage runtime: see "Runtime" above.

## Reviews
- **A** (diff-reviewer, three passes).
  - First pass, all fixed: 2 HIGH (the launch slope's 0.8 m/s bias; window constants not in config, and 3-D not from
    the physics fit) and 3 MEDIUM (`apex_z` as a lower bound, speedup's three-valued gap, the budget).
  - Second pass: the fixes resolve them. Its new MEDIUM (use only fits `reconstruct` keeps) and LOW (the bounce cap
    only after a decoded bounce) are fixed.
  - Open:
    - the budget (Question 41);
    - `outcome.py`'s serve/return labels, now redundant for rally shots, are left in place;
    - no unit test pins `contact_id − 1` = the candidate row.
- **B** (diff-reviewer, two passes).
  - First pass, 2 HIGH: the diagonal extension made a gate fail, and Answer 37 (b) does not grant it. It is taken
    out (Question 42).
  - MEDIUM, fixed: stale docstrings, the stream-pose docstring, a tolerance against foot-point noise, the reporting
    above.
  - Not added: end-to-end tests of the `server_from_position` flag and of `_missed` ignoring position-named servers.
  - Second pass: nothing wrong in the code.
- **Docs** (diff-reviewer, two passes). All fixed except the last LOW of the first pass:
  - HIGH: Question 42 left out that the extension breaks the rally count. It is now in the question.
  - MEDIUM:
    - the seed 202 / 203 causes;
    - the log's plain PASS for the rally count;
    - the round-10 pairing;
    - the `unknown` denominators;
    - the full M5 carry list;
    - this line.
  - LOW:
    - the capped group, named as one file;
    - the dink figure;
    - the extension's simulator count;
    - a finding label;
    - the runtime attribution;
    - diagnosis outputs that are not saved, now said so;
    - the redundant serve/return labels, left open as listed under A.
  - Second pass: seed 203's missing point (the 84.2 s rally), the M5 list's decoded-point scope and the inferred row at
    865.0 s, and Question 42's "most". All fixed.

## What is not verified
- Shot types on D-PUB have no truth; the mix is reported only.
- The incoming-speed bounds assume the previous shot is the incoming one (consecutive shot index).
- Answer 37 (b) as written changes nothing measurable this round, so the path where a position-named server decides a
  winner is measured only through the extension (Question 42).
