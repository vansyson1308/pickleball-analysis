> **RETIRED 2026-11-08** (DECISIONS D2, SPEC §5.4 v2): the global L2–L4 design below is no longer the target. Only its L1 tracklets, cut-box foot points, local appearance blocks and the invariants I1–I5 survive. Kept for history.

# M2 identity — design (builder, Phase A, 2026-11-07)

This note implements `docs/prompts/M2_identity.md` against SPEC §5.4. There are four layers. Each makes one kind of decision, once. L2 and L3 are pure functions of their inputs. After L2 nothing cuts, drops, releases or re-assigns a sample; L3 and L4 only label.

```
FrameDetections ─► candidates (kept: area filter, cut-box feet, covariances)
                 ─► L1 tracklets (online, pure, short)          tracklets.py   (~300 lines)
                 ─► L2 persons   (offline min-cost path cover)  persons.py     (~250 lines)
                 ─► L3 roles     (per-person HMM + side cap)    roles.py       (~200 lines)
                 ─► L4 ids       (team convention, substitutes) ids.py         (~120 lines)
                 ─► rows (RTS smoothing, interpolation, speed)  players.py     (kept)
```

`roster.py` and its special rules are deleted, together with their `players:` keys and unit tests. The following are kept or re-used:
- the candidate filter, cut-box foot points and ground covariances (`candidates.py`);
- the CV Kalman in metres;
- `person_descriptor` + Hellinger distance;
- the RTS output smoother and segment planning;
- the team convention;
- `tracking.warnings`;
- the adaptive pixel-noise estimate (`foot_noise_px`);
- the kinematic reach (`m2-wip-r6`) and the noise-aware net test (`m2-wip-r6` F-M2-31).

Notation: a sample is (t, p, Σ), with p = foot point in metres and Σ its 2×2 ground covariance (pixel part + floor + cut-ray part). σ(Σ) = √λmax(Σ). v̄ = `max_speed_mps`. N = net line y = 6.7056.

---

## Phase B — as built (QC review R1–R9 and what measurement changed)

Code: `track/tracklets.py` (L1), `track/persons.py` (L2), `track/roles.py` (L3), `track/ids.py` (L4), `track/players.py`
(orchestration, rows, `invariant_counts`). `track/roster.py` is a 5-line alias kept only because QC's
`qc/probes/m2/probe_scaling.py` imports it and times `link_identities`.

**R1 base.** `origin/m2` (4dbe77d) merged. Deleted:
- the roster (1084 lines) and its ~60 `players:` keys;
- the stage-1 net rule;
- the appearance-gap sample dropping;
- the unit tests of those mechanisms: `test_players_m2_fixes`, `_round2`…`_round5`, and three roster tests in `test_players_m2` (tail trim, net refusal, fragment preempt).

The linking tests of SPEC behaviour (referee, re-ID after occlusion, team naming) were adapted to the new API. From `m2-wip-r6`, only the kinematic reach and the noise-aware net test were taken, rewritten in `persons.py`.

**L1 (changes).**
- `l1_max_coast_s` = 0.2 s, applied as max(0.2 s, 2 processed-frame intervals) (R3).
- **Ambiguity hold.** Two confirmed tracklets whose swapped assignment costs < `l1_ambiguity_chi2` more both end and are *suspended*. A box that two suspended tracklets both still gate starts nothing until the people separate (≤ 1 s, `SUSPEND_S`); L2 then links the clean tracklets on both sides.
  - Measured: without the hold, the restarted 3-frame fragments had too noisy velocities for L2. QC crossings IDF1 was 0.77 with `l1_ambiguity_chi2` 4 and 0.90 with 1; with the hold it is ≥ 0.95 at 4.
- Foot noise is measured on the first `l2_window_s` only, from tracklets ≥ 2 s; the variance scale is quantised to quarter octaves. This way strays and later frames never rescale every covariance (I4/I5).
- `track_margin_m` was not needed and is dropped.

**L2 (changes).**
- **Windows** are indexed by the successor's start time (W = 60 s, step 30 s), so the I4 horizon is 60 s and gaps up to 120 s still link.
- **Cost** adds velocity continuity: (|v0(b) − v1(a)| / (0.5 + √2 σ / 0.5 s + a_max (g + 0.5 s)))², used when both tracklets are ≥ 0.5 s. This decides crossings at 4 px.
- **C3 and C4 on the whole path, as lazy constraints.** After each window solve, every link is checked against the nearest appearance evidence along the solved path, across nodes without descriptors. Violating links are removed and the window is re-solved (≤ 20 rounds).
  - A blind link (gap > `l2_blind_gap_s`) is admitted only if the path has matching evidence on both sides of it.
  - Needed for the same-lane end change (partners re-linked through descriptor-less fragments) and the rotation (the return begins with a 0.4 s tracklet with 9 descriptors).
- **R2.** An overlap ≤ `l1_dup_min_s` is allowed only if every overlapping sample pair agrees within noise (noise + k σ) and the mean offset is ≤ half of that. Generator family `dup_overlap`.

**L3 (changes).**
- **Edges.** The play weight uses logistic edges instead of the linear decay: w = σ((1.3 − d_back) / 0.05) · σ((0.15 − d_side) / 0.05).
- **Activity** = bin-to-bin displacement of the bin medians minus 2 combined σ_med, over `l3_active_mps`.
- **Switching cost** = min(`l3_min_stint_s`, session / 2) · (1 − θ) / 2. Clips shorter than 20 s still have players; for any session ≥ 20 s the cost is constant (I4).
- **Side cap (R6):** the latest stint end (clipped to the window) keeps the slot, then the stint emission, then the smaller pid. At output the same rank enforces ≤ `per_side` rows per side per frame (while walking round a post at an end change).

Expected emission per bin (σ_med → 0):

| behaviour | rally | dead ball |
|---|---|---|
| standing in court | +0.70 | +0.70 |
| drill / serve, active, 0.3–1.1 m behind | +0.68 … +0.70 | +0.19 … +0.20 |
| active, 1.2 m behind | +0.58 | +0.14 |
| coach pacing 1.5 m behind | −0.28 | −0.29 |
| coach 0.3–0.5 m beside (pacing or static) | −0.25 … −0.30 | −0.30 |
| still in the margin | −0.30 | −0.30 |

The rally zero-crossing is at 1.34 m behind the baseline, and the dead-ball one at 1.28 m. The sweep reports the weakest stint emission per family (R8, STATUS › Builder log).

**L4 (R7).**
- The 2 × `per_side` persons with the most player bins are A1/A2/B1/B2.
- Teams come from the first rally start where all of them play.
- Other players get A3/B3… by the side owner when they first play; one person keeps one id.
- Per team ≤ `per_side` per bin (same rank as the side cap).
- Warning "possible returning player" for a new id starting > `l2_blind_gap_s` after a teammate's last bin.
- `metrics.json › meta.teams` / `players` list the substitute ids; the schema's id pattern is `^[AB][0-9]+$`; `checks.py` counts ids per team per frame.

**Runtime self-check.**
- `metrics.json › tracking.invariants` = I1–I3 counts on the final table.
- `tracking.role_margins` = per id, the mean emission of the weakest stint and its standard error.

**I4 test (R4).** Both runs use the same fixed camera (`builder_camera`, exact calibration points), and positions are compared to ≤ 1e-6. Ids are compared up to naming, because R7 names the main players by total playing time, which later frames may change; L2 persons and L3 roles are what I4 guarantees.

**I5 test (R5).** Stray tracklets of 6–30 frames: 20 placed ≥ 4 m from everybody and 20 placed 1.5–3 m from a player.

**Generator.**
- Families added: `dup_overlap`, `stacking`, `fetch_break`, `drink_break`, `handover`, `singles`, plus the low camera (bottom row Y ∈ [−0.3, 2.0]).
- In `bystander`, the late player may first wait 0.2–1 m outside the sideline.
- 8 px box noise is drawn only on the standard / high camera. On the low camera, 8 px puts the far players' foot noise at ~1.8 m along depth (0.22 m/px), where a box 1.5 m away is physically indistinguishable. QC's low-camera σ_y of 0.3–0.6 m corresponds to 2 px.

## L1 — tracklets: pure, short

**Data.** `Tracklet(tid, samples[(frame, t, p, Σ, uv, conf, app|None, cut, width, ray)], app_sum, app_n, dup_of: set[tid])` — as now, minus every roster field.

**Online step (per frame).** Candidates are first put in a canonical order, (−conf, x, y), so that box order never matters (I5). Then a CV Kalman predicts each active track, and Hungarian assignment solves on the cost

  c(i,j) = d²_M(z_j; ẑ_i, S_i) + w_app · H(app_i, app_j)   [only when d²_M ≤ χ²_gate and |z_j − ẑ_i| ≤ v̄·Δt + g₀ + k·σ_j]

where g₀ is the noise slack and k the sigma multiplier.

**Termination: a tracklet ends instead of guessing.**
1. **Coast.** No detection for more than `l1_max_coast_s` (≈ 3 frames). No longer coasts are allowed; L2 re-joins.
2. **Ambiguity.** Detection j is gated by two tracks i, i′ with |c(i,j) − c(i′,j)| < `l1_ambiguity_chi2`, and appearance cannot separate them (either side has no descriptor, or |H(app_i, app_j) − H(app_i′, app_j)| < 0.1). Both tracks end, and new tracklets start from that frame. Crossings, stacking and passing on one lane therefore never produce a swapped tracklet; they produce short tracklets that L2 re-joins globally.
3. **Appearance change point.** As now (window means), with the split at the change. Samples are **never dropped**: a stretch without descriptors around the change becomes its own tracklet.

**Duplicates (the only place they are merged).** Two concurrent tracklets a, b are one person if, over at least `l1_dup_min_s` of common time:
- their foot points agree within noise, i.e. |p_a − p_b| ≤ g₀ + k·√(σ_a² + σ_b²) on ≥ 90 % of samples;
- they have **no consistent offset**: |mean(p_a − p_b)| ≤ 2·std(p_a − p_b) / √n + g₀/2.

The two are then merged into one tracklet (per frame: the sample with the smaller σ). A person standing 0.3 m beside another fails the offset test, because his offset is consistent.

**No semantic rules here.** No net rule, no court rule, no roles. Tracklets are not restricted to the candidate area: a tracklet may continue up to `track_margin_m` beyond it (never start there), so a person walking off stays visible while someone else walks on.

---

## L2 — persons: one global min-cost path cover

**Graph.** One node per L1 tracklet. There is a directed edge a → b only if
- (C1, time) t₀(b) > t₁(a). No overlap; duplicates are already merged in L1, so two concurrent tracklets are two people. Gap g = t₀(b) − t₁(a) ≤ `l2_max_gap_s`.
- (C2, physics) the real end sample of a (no trimmed tail, no extrapolation) can reach the real start of b:

  D(a,b) ≤ R(g) + k·√(σ_a² + σ_b²) + g₀,  where R(g) = min(v₀·g + ½·ā·g², v̄·g), v₀ = max(speed of a over its last 0.5 s, speed of b over its first 0.5 s), ā = `l2_max_accel_mps2`.

  D is the walking distance:
  - D = |p_b − p_a| on the same side of the net, or when both points are within k·σ of the net (noise, a player picking balls);
  - otherwise D is the shortest path round a post, at (−0.6, N) or (W + 0.6, N) — nobody walks through the net.

  At least half of b's samples within its first 0.5 s must satisfy C2 at their own gap, so one bad first foot point is tolerated but a real start is not.
- (C3, appearance) if both a and b have ≥ `l2_app_min_n` descriptors: H(a,b) ≤ `l2_app_max`.
- (C4, blind gap) if either side lacks descriptors: g ≤ `l2_blind_gap_s`.

**Edge cost** (dimensionless; one constant link reward K = `l2_link_reward`):

  c(a,b) = (D / (g₀ + k·σ_ab + v_w·g))² + w_g · g / τ_g + w_a · H(a,b)/H₀ · [both have app] + c_miss · [exactly one has app] + c_net · [sides differ ∧ ¬(both beside the court ∨ g ≥ τ_break)]

Here v_w = 2.5 m/s is the walking-speed normaliser, τ_g = 5 s, H₀ = `l2_app_max`, and c_net is a cost, not a refusal.

**Objective.** Choose a set of edges L in which every node has at most one successor and one predecessor:

  minimise Σ_{(a,b)∈L} (c(a,b) − K)

This is a maximum-weight bipartite matching (outs × ins, weight K − c > 0). It is solved exactly with `scipy.sparse.csgraph.min_weight_full_bipartite_matching` (LAPJVsp) on the standard augmented sparse graph: dummy in/out nodes give every node a 0-cost "no successor" and "no predecessor" option, and each real edge (a,b) gets a matching dummy edge. Every node is on exactly one path (C5). A path is a person: by C1 his tracklets are disjoint in time, so he is never in two places (I2), and by C2 he never moves faster than v̄ (I1).

**Sparsity and windows (scaling, I4).**
- Each node keeps at most `l2_max_edges` (8) cheapest outgoing and incoming edges, so E = O(n). Candidate edges come from a time-sorted sweep with a spatial bin index, so building them is O(n log n).
- Windows are indexed by the **successor's start time**. Window k (W = `l2_window_s` = 60 s, step S = W/2, aligned to absolute time) decides the predecessor of every tracklet b with t0(b) ∈ [kS, kS + W). The predecessor candidates are all open chain ends (tracklets, or chains frozen by earlier windows, entering as single nodes with their real end sample) with t1 ≥ t0(b) − `l2_max_gap_s`. So gaps up to 120 s are still linkable, while the look-ahead is only W.
- After window k, links into tracklets with t0(b) < (k + 1)S are frozen. A link into b is therefore final once data reach t0(b) + W. Running on 0..T and on 0..T + Δ gives identical links, hence identical persons, for t < T − W = T − 60 s (I4, the brief's horizon).
- The matching is exact inside each window. Cost is ~linear in session length.

**Uncertain links → warnings.** A link with g ≥ `l2_long_gap_s` where one side has no descriptors is kept and reported (`identity not verified`), as SPEC allows.

**Output.** `Person(pid, tracklets[], links[(a, b, cost, warned)])`. pid is canonical (the start time and position of the person's first tracklet), so it does not depend on box or processing order. Everyone is somebody: coaches, strays, referees, ball-pickers.

---

## L3 — roles: who is a player, when

**Per person, per bin b** (1 s, fixed), from the person's own samples only:
- **Court presence.** p_in = mean over samples of Φ(s_in / σ_⊥), where s_in is the signed distance into the court (positive inside) and σ_⊥ the foot-point sigma across that boundary. This is graded and noise-aware: depth noise at the far baseline is larger, so the score is softer there.
- **Near-court weight.**
  - Behind a baseline: w_back = max(0, 1 − max(0, d_back − k_r·σ_y) / λ_b), within the sideline extensions (x ∈ [−0.3, W + 0.3]).
  - Beside a sideline: w_side = max(0, 1 − max(0, d_side − k_r·σ_x) / λ_s).
  - w_near = max(w_back, w_side).
- **Activity.** a = min(1, v̄_bin / v_act), with v̄_bin the RTS-smoothed speed in the bin minus the noise speed.
- **Rally synchronisation.** r = 1 if the bin overlaps a provisional rally. Over a ±10 s neighbourhood with rallies, ρ = mean speed in rally bins − mean speed in dead bins (positive for players), else 0.

Emission (log-odds of "player"), with k_r = `l3_noise_k` (1σ) subtracted from distances (`w_back`, `w_side` above use k_r):

  e_b = p_in + w_near · a · (1 + r) / 2 + γ · clip(ρ / v_act, −1, 1) − θ,   γ = 0.25

Calibration targets from SPEC, with θ = `l3_threshold` = 0.3, λ_b = 1.4 m, λ_s = 0.4 m, σ_y ≈ 0.15 m at the far baseline and ρ = 0. QC's simulator has no motion–rally correlation, so ρ is a bonus on real footage and never needed below:

| behaviour | rally bin e | dead bin e | stint (≈ 2/3 rally bins) |
|---|---|---|---|
| standing in the court | +0.70 | +0.70 | player |
| drill 0.6 m behind (d − σ = 0.45 → w = 0.68), moving | +0.38 | +0.04 | player |
| drill 0.9 m behind (w = 0.46), moving | +0.16 | −0.07 | player (mean +0.08) |
| coach pacing 1.2 m behind (w = 0.25) | −0.05 | −0.18 | non-player |
| coach pacing 1.5 m behind (w = 0.04) | −0.26 | −0.28 | non-player |
| coach pacing 0.5 m beside (w = 0.13) | −0.17 | −0.24 | non-player |
| standing still in the margin (a = 0) | −0.30 | −0.30 | non-player |

λ_b, λ_s, θ and `l3_min_stint_s` are tuned once on the generator families (sweep), never on a single test. The boundary for players drilling behind a baseline with rallies is ≈ 1.0–1.1 m (SPEC: 0.3–0.9 m → player, 1.5 m → coach). It is graded, so neighbouring depths change the score smoothly instead of flipping a rule.

**Per-person smoothing.** Two-state HMM (player / not), Viterbi over bins, with switching cost C = `l3_min_stint_s` · |mean emission| in each direction. A stint shorter than ~`l3_min_stint_s` (10 s) is not worth entering or leaving:
- a demonstration in the court or a walk through the court is not a stint;
- a 6 s ball fetch does not end one;
- a warm-up hitter's 20 s drill is a stint, and it ends when he stops (F-M2-27).

The emission never looks at other people, so a free slot never makes a non-player a player (F-M2-33).

**Joint side cap (≤ 2 per side per bin).** After the individual Viterbi, for every bin and side where more than 2 persons are "player", rank them by
1. the end time of the current stint (the one who goes on playing first);
2. the stint's total emission;
3. canonical pid.

The top 2 keep the role; the others are not players in that bin. This is one pure function of the Viterbi output.

**Bounded look-ahead (I4).** L3 is decoded in the same absolute windows as L2: bins in [kS, (k + 1)S) are decoded with the Viterbi over [kS, kS + W), starting from the frozen state of the last bin before kS. The stint end used in the cap ranking is clipped to kS + W. Roles for t < T − W therefore do not change when later frames arrive. It realises the brief's rule "the person who goes on playing takes the slot from the moment both play" without reference to processing order. The side of a person in a bin is the side of his median position.

---

## L4 — ids

- **Reference frame:** the first rally start with exactly 2 players per side, else the first such bin. The players there → A1/A2 (near), B1/B2 (far), with the right-hand court of each team = 1 (as now).
- **Team side over time** = the side of A1/A2's median position per bin, which flips at end changes.
- **Others.** Every other person who is a player in some bin gets the next number of the team that owns his side at his first player bin (A3, A4, …), in order of first play.
- **Continuity.** One person keeps one id for all stints.
- **Rows** are emitted only for a person's player bins, plus the existing ≤ `max_gap_frames` interpolation and occlusion bridging inside a stint. RTS smoothing and speed run per stint segment. The speed cap stays absolute.
- **`metrics.json › tracking`:**
  - `warnings` (L2 uncertain links, with player_id);
  - `invariants: {"I1_speed": n, "I2_two_places": n, "I3_per_side": n, "I3_per_team": n}`, all computed on the final table and required to be 0.

---

## Invariants and how they hold

| | Invariant | By construction | Checked |
|---|---|---|---|
| I1 | consecutive rows of an id ≤ v̄ + noise | L2 C2 on every link; L1 gating v̄·Δt; RTS smoothing with an absolute cap | runtime counter + property test |
| I2 | an id is never in two places; its rows come from one person | L2 C1 + path cover (each tracklet on one path, paths time-disjoint); L4 maps one person → one id | counter + property test (one row per (frame, id); purity vs GT ≥ 95 %) |
| I3 | ≤ 2 players per side and ≤ 2 per team per frame | L3 side cap per bin; team = side owner; rows only in player bins | counter + property test |
| I4 | the prefix is stable (0..T vs 0..T + Δ, t < T − 60 s) | L1 online and causal (the change-point split looks ≤ 40 descriptors ahead); L2 windows by successor start, frozen, aligned to absolute time; L3 Viterbi and side cap decoded in the same windows; L4 numbering in order of first play | property test: identical (frame, id) rows; positions to 5 cm, because the session calibration refit moves foot points by ~0.1 mm |
| I5 | box order and strays don't matter | canonical candidate order; strays are their own persons (C2 makes them unreachable or costlier than the direct link); L3 judges each person alone | property test (shuffle + inject strays) |

---

## Findings F-M2-1..33 — handled by construction

| # | case | handled by |
|---|---|---|
| 1 | cut-box bystander behind the near baseline | candidate filter (head-consistent cut-box feet); if a person is left, L3: static, no court presence → never a player |
| 2 | static sideline coach / coach before warm-up | L3 emission (no p_in, a = 0) → non-player; coach and players are separate L2 persons (C1) |
| 3 | long-gap re-link without appearance | L2 C4 + warning on links with g ≥ `l2_long_gap_s` and missing descriptors |
| 4 | noisy foot points split segments | L1 gates scaled by measured noise (`foot_noise_px`); output RTS smoothing per stint, unchanged |
| 5 | speed cap | absolute cap in output + I1 counter |
| 6 | thresholds in config | ≤ 25 `players:` identity/role keys (list below) |
| 7 | trim restore / stale appearance / NaN descriptors | no trims exist; appearance per tracklet from its own samples; `sanitize` kept |
| 8 | bridged rows flagged | unchanged (`interpolated`) |
| 9 | player starts outside the lines | L3 per bin: non-player while waiting, player from entering (+ Viterbi delay ≤ 1 s) |
| 10 | lone static coach, nobody to compete with | L3 emission is independent of competition |
| 11 | cut box without a 3-D camera starts a tracklet | L1: may continue, never start (candidate flag, kept) |
| 12 | cut-box depth on a low camera | candidates (width × depth per person moves to L2 persons: learnt per person after L2) |
| 13 | adaptive noise rescales the pixel part only | kept in candidates |
| 14 | end-change lane at the area edge | no area-edge rule; L1 continues up to `track_margin_m`; L2 re-joins |
| 15 | warm-up coach leaves, partner arrives | coach and partner are separate persons (C1/C2); L3 side cap: the one who goes on playing holds the slot from the moment both play |
| 16 | static non-player passes with rallies | rally term is multiplied by activity and proximity (w_near·a); ρ needs movement correlated with rallies |
| 17 | O(n²) gallery / memory | per-tracklet descriptors only; L2 sparse O(n) edges |
| 18 | width depth on side-cut boxes | candidates (kept, round 5) |
| 19 | same-lane end change | L1 ends tracklets at the ambiguous pass; L2 re-joins by appearance + walking distance round the post |
| 20 | player hidden behind a static bystander | L1 never coasts into the bystander; L2: the player's continuation is reachable from his end, while the bystander's tracklet overlaps the player's (C1 → different person) |
| 21 | drink break, pacing coach | the player's two stints are one L2 person (appearance link); the coach's L3 emission → non-player |
| 22 | non-player close to the court / box order | L3 emission graded per person; canonical order (I5) |
| 23 | n³ pending cost | no pending state; L2 windowed sparse matching |
| 24 | drill from behind the baseline | L3 w_back + rally synchronisation → player, no competitor needed |
| 25 | same shirt, seen apart at once | C1: overlapping tracklets are two people; C2 refuses the jump |
| 26 | player beside a coach, then hidden | L1 duplicate test refuses a consistent offset; L2: the coach's tracklet overlaps the player's → different person |
| 27 | warm-up coach stays to watch | L3 Viterbi: player while drilling, not after he stops |
| 28 | track jumps across the net at the post | L1 coast ≤ 3 frames; L2 C2 with D round the post |
| 29 | short overlap / short gap handover | C1 (overlap → two people); C2 kinematic reach from the real end sample (2.7 m in 0.2 s is unreachable) |
| 30 | ball fetch during a coach demo | nothing is cut: the player is one L2 person and his fetch is shorter than a stint change or a new stint; the demo (< `l3_min_stint_s`) is not a stint |
| 31 | picking balls out of the net | no net rule in L1; L2 D treats points within noise of the net as the same side |
| 32 | quick end change | L2: the link across the net is a cost (c_net) plus the round-the-post walking distance, not a 5 s gap requirement |
| 33 | coach pacing in a 3-player drill | L3: the emission is the person's own behaviour; the free slot is irrelevant |
| sub | substitution / rotation | separate L2 persons by appearance (C3), so S gets A3; nR's stints are linked across the break → same id; side cap per bin keeps ≤ 2 per team |

Physically undecidable (to be reported, not patched): two people in identical clothes who really cross with no motion difference (equal speeds, simultaneous occlusion over the whole crossing), and a re-entry after a long blind gap without descriptors (kept with a warning).

---

## Parameters (`players:` identity/role keys — 25)

| key | default | unit | layer |
|---|---|---|---|
| `max_speed_mps` | 8.0 | m/s | L1/L2/out |
| `gate_noise_m` | 0.35 | m | L1/L2 |
| `gate_sigma_k` | 3.0 | σ | L1/L2/L3 |
| `gate_chi2` | 16.0 | χ² | L1 |
| `l1_max_coast_s` | 0.1 | s | L1 |
| `l1_ambiguity_chi2` | 4.0 | χ² | L1 |
| `l1_dup_min_s` | 0.5 | s | L1 |
| `track_margin_m` | 1.5 | m | L1 |
| `appearance_change_window` | 20 | descriptors | L1 |
| `appearance_change_max` | 0.45 | Hellinger | L1 |
| `l2_max_accel_mps2` | 5.0 | m/s² | L2 |
| `l2_max_gap_s` | 120 | s | L2 |
| `l2_blind_gap_s` | 30 | s | L2 |
| `l2_long_gap_s` | 5.0 | s | L2 (warning) |
| `l2_app_max` | 0.35 | Hellinger | L2 |
| `l2_app_min_n` | 10 | descriptors | L2 |
| `l2_link_reward` | 4.0 | cost | L2 |
| `l2_net_cost` | 1.0 | cost | L2 |
| `l2_window_s` | 60 | s | L2/L3/I4 |
| `l3_back_decay_m` | 1.4 | m | L3 |
| `l3_side_decay_m` | 0.4 | m | L3 |
| `l3_active_mps` | 0.5 | m/s | L3 |
| `l3_threshold` | 0.3 | score | L3 |
| `l3_noise_k` | 1.0 | σ | L3 |
| `l3_min_stint_s` | 10 | s | L3 |

Not identity/role keys and kept as they are: candidate area, cut-box, noise-adaptation and output-smoothing keys. Deleted: all roster keys (≈ 60: slot_*, takeover_*, evidence_*, revalidate_*, identity_*, roster_*, link_* except the ones renamed above, select_*, rank_*, create_*, net_sigma_k, …).

---

## Scenario generator (`tests/unit/scenegen.py`) — families and ranges

**Data.**
- `Person(path (n, 2) m | NaN = out of view, shirt: colour | None, player: bool[n], may_play: bool[n] | None, miss: bool[n] | None)`.
  - `player` marks the frames SPEC says must be covered.
  - `may_play` marks the frames where holding an id is allowed (default `player`). For example, a warm-up hitter may hold his own id while he drills, plus 10 s.
  - `miss` marks detector misses (hidden, net).
- `Scene(family, persons, rallies, box_sigma_px, camera_height, seed, strays[(frame, x, y)], params)`.
- Every path passes `assert_physical` (≤ 8 m/s). Walk-ons, walk-offs and splices go through `walk`, `rejoin` and `leave`, which never teleport. The generator caught two of its own teleports this way.

**Rendering** (`render(scene, shuffle, extra_strays)`):
- feet are projected through `qc.sim.camera`, with box noise σ;
- every 30 frames, court keypoints;
- in rallies, a ball (8 s rally / 4 s dead);
- descriptors from rendered shirt/shorts patches through `person_descriptor`, set to None where boxes overlap > 25 % (the API is absent on origin/main → no descriptors, which is what the Phase A baseline sees).

People, strays, box order and descriptors use separate random streams, so `shuffle` and `extra_strays` do not change the real people's noise (I5).

**Randomised in every scene:**
- seed;
- shirts: distinct 50 % / team kits 25 % / none 25 %;
- box noise: 2 px 75 % / 8 px 25 %;
- camera height: 2.5 / 4.5 m;
- stray boxes behind either baseline every 1–5 s (30 %).

| family | randomised (ranges) | Phase |
|---|---|---|
| `match` | 4 players, 60–120 s, rallies 60 % | A |
| `end_change` | 40–60 s per game, lanes 0.5–2.5 m outside the left sideline (30 % same lane for both teams), handshake hold 0–3 s, then the other ends | A |
| `warmup_coach` | coach drills 10–30 s in the right court, then leave_side / leave_back / stay_beside (0.3–1.0 m) / stay_behind (1.0–2.0 m); partner arrives 5–20 s | A |
| `bystander` | static or pacing (amplitude 1–3 m, period 6–20 s): beside 0.25–1.0 m / behind either baseline (static 0.5–2.5 m, pacing 1.2–2.5 m) / at the net post; late 4th player at 20–60 s (50 %) | A |
| `drill_behind` | deep pair 0.3–0.9 m behind the far or near baseline, rallies; 3-player variant with a coach pacing 1.2–2.0 m behind (50 %) | A |
| `hidden` | player goes to a static coach 0.5 m beside the court, at 0.3–0.8 m, talks 0–5 s, hidden behind him 0.5–3 s (no boxes), plays on | A |
| `net_pick` | every 15 s: 0.1–0.4 m from the net for 1.5–4 s, 20–50 % missed boxes | A |
| `substitution` | nR walks off at 40–60 s, S walks on with 0–2 s overlap and plays; rotation back after 30–60 s (60 %); never "none" shirts for both (50 % forced distinct) | A |
| `fetch_break` | ball fetch 5–30 s (fence / sideline / back), drink break 20–60 s (exit right / left / back), coach demo 5–10 s in the court | B |
| `handover` | coach walks off while a player walks on, 0–3 s together, same shirt / no descriptors | B |
| `duplicates` | second box (0–30 px shift, constant offset 0.1–0.3 m), sometimes the only box later; strays anywhere every 1–5 s | B |
| `stacking` | partners switch sides after the serve, distinct / team shirts | B |
| `singles` | 2 players, coach variants | B |
| low camera | camera bottom row Y ∈ [−0.3, 2.0] added to the common draw | B |

**Scene pass criteria** (`evaluate`):
- every player-person is covered ≥ 90 % in his player frames (±1 s at stint edges excluded, 0.5 m match radius);
- a person's rows outside his `may_play` frames are ≤ 2 % of the frames;
- every id follows one person on ≥ 95 % of its rows;
- one person has one id (ids holding > 1 % of the frames);
- I1–I3 are all 0.

**Sweep:** `PYTHONPATH=. python tests/unit/scenegen.py <scenes per family> [family …]` prints the pass rate per family and the failures. Before every Phase B hand-back: ≥ 40 per family, ≥ 300 total.

**Property tests** (`tests/unit/test_m2_invariants.py`):
- I1–I3 on every family × 2 seeds;
- I4: full run vs a run cut 20 s before the end, rows before the cut − 60 s;
- I5: in-frame box shuffle and 40 single strays ≥ 4 m from everybody, table identical.

Phase A baseline (origin/main 1ebd7bd, M1 tracker): 16 pass / 6 fail.
- I1 fails: drill_behind ×2, hidden.
- I5 fails ×3: box order swaps A1/A2.
- I4 passes: M1 has no global decisions.
