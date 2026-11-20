# M3 round 9 builder evidence

**The round 9 build misses the D22 closure criteria.** The frozen public audits retain 188/217 verified hits (.866, target .95). On the fresh builder sample, recall is .803 on Orlando and .687 on Daytona (target .85). In-play hit precision is .853 and .804 respectively (target .85). Bounce precision and hitter accuracy meet their thresholds on both roster clips. QC owns the independent fresh-sample verdict.

## Part A. One rally per point

The existing decoder supplies candidate boundaries from player setup and ball activity. A receiving-side landing and return, a return to the other side, or two alternating crossings can recover an opening while the formation still explains the exchange. An observed second serve with a receiving-side landing splits an ongoing rally. An unreturned serve can supply this boundary after a full dead-ball gap. Keeping the side of an out landing distinguishes a return-side fault from a pre-serve tap behind the server.

For an affected interval the same sequence decoder evaluates the candidate labels between its opening and the next one. Recovering an unseen serve costs one unit and competes with leaving the interval empty. After the third shot the players' relaxed cue makes ending free, including when the decoder observes the terminal fault. A fixed visible serve's posterior is conditional on the chosen boundary. Consumers should interpret this value as a model probability under that condition.

The 31 decoder unit tests exercise unseen serves, repeated receiver taps, expired formations, a point already in progress and observed second serves with and without a return. The ball and identity stages receive the same inputs in part A.

| Published audits / score referee | Round 8 output | Part A |
|---|---:|---:|
| Verified hits retained (gate 207/217) | 189/217 | 192/217 |
| Verified bounces retained | 65/87 | 65/87 |
| Correct hitter among decidable retained hits | 177/185 | 180/188 |
| Dead-time contacts emitted, including documented legacy handling | 34/81 | 33/81 |
| Explicit QC dead-time flags alone | 22/38 | 22/38 |
| Other false events still emitted as their audited type | 26/52 | 26/52 |
| Daytona end / one rally / dead events per change | .951/.818/.05 | .951/.818/.05 |
| Women end / one rally / dead events per change | .432/.400/.08 | .405/.400/.14 |

Part A retained 23/28, 31/36, 9/13, 16/18, 29/33, 37/42 and 47/47 by audit. Daytona passed all three score thresholds. The decoder used 520/520 measured lines, eight rally keys and six pose keys. Local output and probe logs are in `runs/m3r9/point/`.

## Part B. Resolve two nearby changes of velocity

`events/contact_turns.py` compares a local quadratic flight with one or two changes of velocity. Each additional change must improve the fit to **observed** ball positions, exceed the estimated image noise and pass the configured minimum turn. In a pair there must be an observation between the proposed contacts. A new floor candidate needs a downward approach, an upward change and a landing the nearby hitter can reach in the available time. The fit window is 0.20 s on both 30 and 60 fps video.

For net strokes the frozen elbow and wrist define the paddle direction. The ball at the fitted contact clock must meet the front of the paddle face at the player's local camera scale. An observed outgoing position must clear one paddle radius within the fit window. During a brief occlusion the chord between two observed positions can be several centimetres from the fitted contact. Without pose the paired floor search still runs. The broad first-stage player proximity search uses the interpolated path and can miss a fully hidden turn whose chord lies outside every player's reach.

The six focused unit cases include the positive and negative occluded-paddle examples, a reversal that stays inside the paddle face, a one-impulse control and observed floor/paddle pairs four frames apart at 60 fps and five at 30 fps. The new stage reuses existing physical thresholds. Local regression sample counts are the minimum to estimate coefficients and residual variance. End-to-end results below use the public CLI, with the original detection files and pose tables.

The first full CLI build extended a point through a cluster of slow wrist contacts. On the public Daytona score referee it emitted five contacts in the dead interval after 41 changes (part A, two). It missed the 0.10 gate. Two of the three added tail events already existed as candidates and entered the emitted events when the new wrist candidates extended those rallies. The added hits at frames 15679 and 25143 had observed departures of 0.42 and 0.52 paddle radii. The final candidate rule requires observed departure, including during occlusion. The builder stopped the first sampling run before assigning verdicts. Two exposed Daytona frames were excluded from the independent replacement sample.

## Measurement inputs and round-8 baseline

The before tables are the round-8 product output in `runs/m3r8/final`. The before stage seconds are from its serial idle replay in `runs/m3r8/final_t`. The builder replayed QC's current probes on those tables. D-PUB reanalysis uses the local saved detections, QC's manual points, QC's Orlando and Daytona rosters, automatic identity on women, and the three frozen pose tables. All public media and local run tables remain under ignored paths.

| D-PUB input / table, SHA256 | Orlando | Daytona | Women |
|---|---|---|---|
| detections.jsonl.gz | `343fbe9f7c515470325083c738e38e5246c49f59ed656799b74c0a59ddb3f70d` | `efee7f7bc9b1a6406e03efff725ccc6e120b1823ef3e3604815b63fd18a8ded4` | `835ea592bf855d1dcb26a9c373951b437f65d621e923325ae96b30c66b4e01b6` |
| players.parquet | `458ae1e7fbf0419f2fc1b4d73e81e25e951c94862d90378c59e7315af875314b` | `f764a1ce5f65dda2485f5ea27967e5f7d4f4a05db98287046646a83d043c2a9b` | `04a318c522b816a3b8d82d9690a051cfb95c01ddb92e6bc3c230a2cca624c12a` |
| pose.parquet | `5afc6441b8403a18d5ba6bb854d677a17c13ea0ba899ba0c15659a10197264c8` | `b24a5c9c59df857bd24d7bb1121e90aaabc291cb5681661bb99f64c16c965737` | `5041366c76d1a15f4f8147bc452a6eafa7f3a95abfe3d984a5d48f1e7450fc17` |

## Retention and the M4 dead-time measurement

`python tools/dev_eval.py RUN_ROOT --csv per-key.csv` scores `events` from the seven published QC event audits (rounds 3, 4, 4b, 5, 6, 7 and 8). E11 carries QC's revised false/dead-time verdict. The verification pool excludes unclear and dead-time events from the true-hit denominator. The hit must have a matching type within Â±3 frames. Correct hitter ID has a separate denominator of hits whose hitter can be identified. Blinded rechecks of earlier builder samples are excluded from the pool. Historical dead-time flags are supplemented by round 8's existing note classification on older audits. Under this definition there are 81 audited dead-time contacts including E11. Dead time counts any hit or bounce within Â±3 frames.

| Before, revised pool | R3 | R4 | R4b | R5 | R6 | R7 | R8 | Pooled |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| True hits retained | 23/28 | 31/36 | 9/13 | 16/18 | 28/33 | 35/42 | 47/47 | 189/217 (.871) |

The before key-by-key sheet is `runs/m3r9/baseline-dev.csv`.

## Builder verification sample

Frozen seeds were chosen before judging. Orlando, Daytona and women use independent NumPy generators seeded 73191041, 73191042 and 73191043 for precision. On each roster clip the sample has 60 hits and 20 bounces, and on women 30 hits and 10 bounces. Hits and bounces are stratified separately into confidence tertiles with ranking ties broken in frame order. Candidates within the first 20 seconds, published overlays, inserts, end changes and outros, or within one second of a cut are ineligible. Every selected event is at least 15 frames from each earlier QC event (including already released rechecks) and earlier builder precision events. Seeded selections, eligible tier populations, frame numbers, build table hashes and per-item verdicts are retained with the sample.

The event strobe superimposes raw moving ball-coloured pixels from eight frames on either side of the candidate clock, independently of the tracked ball coordinates. It rings the event pixel and labels the projected player IDs. Each precision item also has a source-frame context strip at âˆ’1, âˆ’â…“, 0, +â…“ and +1 s. A timed paddle/ground contact within Â±3 frames is true only if its type matches and it was in play. Dead time is recorded separately, and undecidable items are counted explicitly. For in-play precision the denominator contains true plus false-in-play events. For all-event precision it also contains dead-time false events. Both estimates weight decided rows by the eligible population divided by the sample size of their tertile. Wilson 95% intervals use the effective decided sample size, with raw counts printed alongside.

Recall uses seeds 96735931 and 96735932 for Orlando and Daytona. Each draw uses 30 disjoint two-second windows wholly within a decoded rally and 10 wholly outside. The entire interval avoids the non-play spans and stays at least 15 frames from earlier QC-audited frames. Each window has a source-pixel strobe of the full interval, event rings and signed offsets from the centre frame, and chronological unmarked source images at 13 instants. A visible in-play contact contributes once to found or missed (a documented hit or bounce within Â±3 frames, regardless of the emitted type for recall). Report inside and outside separately, also pooled, with Wilson intervals. QC's fresh full-size sample remains its own verdict.

Each measurement driver logs foreground subprocess IDs and exits under `runs/m3r9/<tag>/pids.jsonl`. Final reanalysis copies mutable metadata and pose, reads the saved detection file and may reuse the review page's source-stamped thumbnail cache. All stages and the normal CLI serialization run. G.4 compares each resulting output Parquet and CSV table to a separately initialized second CLI run. The builder's generated sample media and intermediate trial folders are local. Cleanup targets are restricted to paths resolved beneath `runs/m3r9`, with relevant logs retained and no process selected by name.

The independent own1 probe on the fixed detection stream measured L0 1.000/1.000, L1 .682/.771, L2 .668/.768, L3 .664/.763, L4 .638/.749, and L5 .705/.812. It reported no assignment warnings. Applying the identity referees to the frozen public tables gave Orlando 129/130 and Daytona 55/55 correct IDs, with zero missing rows. All four IDs were present in .852/.904 of eligible frames, at least three in .988/.995. The M2 budget probe counted 25 keys and 1,023 lines. See the local m3r9 own1-ledger, identity, coverage and m2-keys logs.

The final identity replay wrote all 33,620 own1 rows with SHA256 `71b13a7c60294bb330bd7038b3cd6b5b6394668f24bee0178b6010f2a2542f6a`, identical to the frozen reference. The input detection SHA256 was `283ac61d21e20f85e5138e8218ae53d380ca79a5d3a863e3e920cd9fc84319ab`. All three public replays also reproduced the player-table hashes printed above.

## Final public replay

Each arrow compares the accepted round 8 output with round 9. The second CLI replay is reserved for the byte comparison. Time budgets apply to the ball and event stage on the first, serial replay.

| Measurement | Orlando | Daytona | Women |
|---|---|---|---|
| Emitted hits / bounces / rallies | 310/219/62 → 325/229/65 | 333/220/55 → 350/220/56 | 187/97/53 → 195/100/53 |
| Paddle / floor candidates | 600/386 → 625/390 | 499/331 → 526/333 | 416/202 → 418/205 |
| Foreign / hand / no turn | 6/1/39 → 6/1/43 | 6/1/31 → 6/1/36 | 283/0/22 → 283/0/22 |
| Shots with speed | 95 → 101 | 130 → 138 | 42 → 44 |
| Explained crossings | 69/74 → 69/74 (.932) | 71/83 → 72/81 (.889) | 10/14 → 11/15 (.733) |
| Wrong side / unexplained crossings | 0/5 → 0/5 | 0/12 → 0/9 | 1/3 → 1/3 |
| Hits and bounces outside all rallies | 0 → 0 | 0 → 0 | 0 → 0 |
| Score end matched, exactly one rally, dead events/change | No score labels | .951/.818/.05 → .927/.818/.07 | .432/.400/.08 → .405/.400/.14 |
| Ball + event seconds / W budget | 124.04 → 145.02 / 185 | 151.68 → 154.18 / 305 | 77.70 → 93.33 / 132 |
| Reanalysis pipeline seconds | 169.71 → 193.11 | 193.12 → 192.23 | 101.86 → 119.46 |

AC-3.0b/c passed on Orlando and Daytona. AC-3.5a passed on all three clips. Daytona matched 38/41 point ends, had exactly one decoded start in 27/33 eligible intervals, and emitted three dead-time events in the 41 score-change windows. Women matched 15/37 ends and 14/35 single-rally intervals, with five dead-time events in 37 windows. The crossing denominator changes when either crossing endpoint or the player visibility eligibility changes. Women has no published labelled ball centres for AC-3.0b/c.

The unexplained crossing frame pairs are Orlando 6295–6384, 28311–28421, 38878–38982, 49735–49825 and 52688–52751. Daytona had 13813–14004, 16624–16692, 27194–27249, 32254–32330, 34314–34410, 39183–39269, 41529–41617, 45258–45465 and 49042–49119. Women had 3557–3592, 6327–6372 and 22370–22409. Women has one wrong-side crossing, 17074–17178.

| Published retention pool | Round 8 | Part A | Final A+B |
|---|---:|---:|---:|
| Retained true hits | 189/217 | 192/217 | **188/217 (.866), below 207/217** |
| Retained true bounces | 65/87 | 65/87 | 64/87 |
| Correct hitter among decidable retained hits | 177/185 | 180/188 | 176/184 |
| Dead-time contacts emitted (explicit QC flags alone) | 34/81 (22/38) | 33/81 (22/38) | **33/81 (22/38)** |
| Other false events still emitted as their audited type | 26/52 | 26/52 | 26/52 |

Final retained hits by audit are 22/28, 31/36, 9/13, 15/18, 29/33, 37/42 and 45/47. Increasing the candidate count improved crossing coverage on Daytona but did not recover the audited hits lost at decoding. Compared with part A, one retained hit was lost from each of rounds 3 and 5 and two from round 8. The final product falls 19 retained hits short of the D22 gate.


The ball referee placed the track correctly / at a wrong location in .993/.000 of Orlando's 441 flight frames and .974/.013 of Daytona's 461. Including Daytona's 58 second-ball frames gave .960/.012. The reported Orlando near-camera subset remains difficult (.111 correct of 36 frames). Each emitted hit had a player ID. Hit counts in A1/A2/B1/B2 order were 102/74/73/76, 100/82/82/86 and 42/86/27/40.

The historical round-7 serve-position probe still prints FAIL on Orlando and Daytona. Of 59/51/52 eligible rallies, 52/36/29 started with an observed hit behind the baseline and 43/29/8 had a serve landing beyond the opposite kitchen. D22 allows starts with a missed serve. The current gates use Daytona's score referee and zero events outside decoded rallies.
Of those 29 final missing audit hits, 17 have a paddle candidate within three frames but are outside a decoded rally, eight have a paddle candidate inside a rally, three have only other candidate types and one has no nearby candidate. The four part-A hits lost after adding candidates all still have a paddle candidate inside a rally. They are Daytona E44 (35825), G533 (32742), K8D24 (25043) and Orlando K8O40 (29703). The decoder's choice among candidates is consequential even when the true contact is offered.

## Fresh video audit and M4 baseline

The following are builder measurements. Each cell gives the raw fraction, the confidence-tertile-weighted estimate and its 95% Wilson interval. A hitter is decidable for 11 of the 12 true women's hits. The sample ledger includes each source-frame reference, emitted type, decision and reason. [280 sampled items](M3_ROUND9_AUDIT.jsonl)

The UTF-8 ledger with LF line endings has SHA256 `4c1ec96fc6098260edfabcace321abdcdcc217e2a3b6f00578e4ddd27ab7e1f7`. It contains 200 precision cases and 80 windows, including their seeds, confidence strata and recorded miss-clock evidence. The builder regenerated both seeded draws against the final public tables and checked the four source table hashes on all three clips.

| Clip / contact | True / false in play / dead / unclear | In-play precision | Precision counting dead as false | Hitter |
|---|---:|---|---|---|
| Orlando hit | 46 / 8 / 6 / 0 | 46/54 .853 [.736, .924] | 46/60 .768 [.648, .857] | 45/46 .978 [.886, .996] |
| Orlando bounce | 14 / 1 / 3 / 2 | 14/15 .938 [.707, .990] | 14/18 .791 [.561, .918] | — |
| Daytona hit | 45 / 11 / 4 / 0 | 45/56 .804 [.682, .887] | 45/60 .750 [.628, .842] | 41/45 .911 [.793, .965] |
| Daytona bounce | 17 / 0 / 2 / 1 | 17/17 1.000 [.814, 1.000] | 17/19 .901 [.693, .974] | — |
| Women hit | 12 / 13 / 3 / 2 | 12/25 .478 [.298, .663] | 12/28 .427 [.264, .608] | 9/11 .817 [.522, .948] |
| Women bounce | 4 / 1 / 4 / 1 | 4/5 .838 [.403, .975] | 4/9 .473 [.206, .757] | — |

| Clip | 30 inside windows | 10 outside windows | All 40 windows |
|---|---|---|---|
| Orlando | 61 found, 13 missed. .824 [.722, .894] | 0 found, 2 missed. .000 [.000, .658] | 61 found, 15 missed. .803 [.700, .877] |
| Daytona | 57 found, 26 missed. .687 [.581, .776] | No visible contacts | 57 found, 26 missed. .687 [.581, .776] |


Orlando meets the in-play precision and hitter thresholds on this sample. Daytona meets the bounce and hitter thresholds but misses the .85 hit threshold. Both clips miss the .85 recall threshold. The previous builder sampled different windows and measured .816 on Orlando and .805 on Daytona. The new estimates are not paired changes. On Orlando, W40 captured a serve and its landing outside the decoded rally. On Daytona, W19 had a near bounce, a return by grey and a far bounce with no emitted event. W16 contained two correctly timed floor contacts but neither intervening stroke was emitted.

Counting dead-time contacts as false gives the M4 AC-4.5 baseline in the precision table. The 33/81 previously audited dead-time contacts still emitted exceed M4's target of five. The published QC round-8 half sample measured in-play hit precision .833/.964, bounce precision 9/9 and 5/5, and hitter 19/20 and 25/27 on Orlando/Daytona. The final round-9 builder sample is independent and full size. Women's precision is reported separately. That sample includes two false hits on another court and several events visibly early or late.

The Orlando reviewer inspected all 80 context strips and used consecutive source frames to check paddle or net contact during occlusions. Four of five independently blind-rechecked decisions agreed. In the fifth case, OR9P003, a floor turn at frame 1741 follows a low reaching attempt. The wider context cannot resolve whether this is the terminal landing or a subsequent hop. Its final verdict is unclear. Other identifiable failure modes include net contact labelled a paddle (near frame 37400), ongoing free flight labelled a hit (12072), and a true serve assigned to the server's stationary partner (21671). All physical model and decoder choices were frozen before these judgments.

To distinguish a missed candidate from a decoder decision, reviewers compared the visible miss clocks to every final candidate of any type within six frames. On Orlando, five of 15 had a candidate, nine had none and one near-camera contact was too occluded to time that precisely. One of the five was marked foreign. On Daytona, seven of 26 misses have a recorded exact clock. Two have a nearby candidate (a paddle at 42348 and a no-turn candidate at 50384), five have none and the other 19 have no exact recorded clock.

## Reproducibility and verification

The independent second CLI replay compared eight CSVs, eight Parquets and the saved detections for each public clip. All 51 SHA256 comparisons matched, including all 48 output tables. The timed public replay used driver PID 12676 and CLI launcher PIDs 39652/5384/17052 (Daytona/Orlando/women). The independent replay used 26088/25692/2388 (Orlando/Daytona/women). The disjoint audit workers used 33424/19348/16108/31616 under driver 18088. Local manifests record commands, exit status and source stamps. The full pytest drivers and child PIDs are listed with their results below.

Ball and contact code grew from 1,398 to its cap of 1,500 measured lines. The point and rally decoder grew from 490 lines to its cap of 520. The 2-D tracker uses 148/350 lines. Config counts stayed at 14 ball, 11 hit, two bounce, eight rally and six pose keys. The two implementation commits touch the decoder, contact generation, pipeline wiring, builder tests, audit tooling and hand-back documentation.

## Simulator

Each AC-3.1 and AC-3.1b cell compares a replay of the round-8 source with the final normal acceptance run. A single value applies to both. The clean end-change case has 293 true hits and 239 true bounces. It gained one true hit and six true bounces, while the number of extra hits fell by one. In the weak-detector case the number of true bounces rose from 183 to 187 with four extra bounces on both builds.

| Stream and identity mode | Hit precision / recall / F1 | Hitter correct / matched | Bounce F1 | Median landing error (m) | Rallies |
|---|---|---:|---|---|---|
| end_change_match-auto | 0.943/0.952/0.947 → 0.946/0.956/0.951 | 277/279 → 278/280 | 0.897 → 0.912 | 0.033 → 0.034 | 43 |
| end_change_match-roster | 0.943/0.952/0.947 → 0.946/0.956/0.951 | 277/279 → 278/280 | 0.897 → 0.912 | 0.033 → 0.034 | 43 |
| high_fps-auto | 0.933/0.955/0.944 | 42/42 | 0.944 → 0.946 | 0.030 → 0.034 | 8 |
| high_fps-roster | 0.933/0.955/0.944 | 42/42 | 0.944 → 0.946 | 0.030 → 0.034 | 8 |
| weak_detector | 0.910/0.863/0.886 | 250/253 | 0.859 → 0.870 | 0.040 | 44 → 43 |

The other M3 simulator checks also passed on the round-8 reference. The values below were captured from the final acceptance assertions. The before replay captured paired numbers for the contact gates above. It did not capture the auxiliary ball and 3-D error values.

| Ball simulator case | Recall / wrong place / stray |
|---|---|
| graphic | 0.956 / 0.002 / 0.003 |
| second_ball | 0.956 / 0.002 / 0.003 |
| static | 0.954 / 0.002 / 0.003 |
| end_change_match | 0.978 / 0.003 / 0.000 |
| high_fps | 0.956 / 0.002 / 0.003 |
| Nine games, min–max | 0.962–0.987 / 0.001–0.003 / 0.000–0.000 |
| Faint candidates | 0.936 / 0.020 / 0.004 |

| Flight simulator case | Speed relative / apex (m) / net clearance (m), median errors | Airborne Z / XY median errors (m) | Max fitted speed (m/s) |
|---|---|---|---:|
| end_change_match-auto | 0.011 / 0.019 / 0.018 | 0.018 / 0.060 | 23.89 |
| end_change_match-roster | 0.011 / 0.019 / 0.018 | 0.018 / 0.060 | 23.89 |
| high_fps-auto | 0.006 / 0.012 / 0.011 | 0.012 / 0.037 | 22.58 |
| high_fps-roster | 0.006 / 0.012 / 0.011 | 0.012 / 0.037 | 22.58 |


## Test results and cleanup

| Suite or referee | Round 8 | Final round 9 |
|---|---|---|
| Unit | 472 passed in 13m 35s | 483 passed in 40m 35s |
| Full acceptance, six workers by file | 163 passed, 151 skipped in 30m 03s | 163 passed, 151 skipped in 48m 13s |
| Smoke set, 60 collected case IDs | 57 passed, 3 skipped | 57 passed, 3 skipped |
| R15 / R15b | Both passed | Both passed |
| M3 event and ball files | Green | 18 event and 11 ball cases passed, no xfails |
| Ruff lint and format | Green | Both passed, 195 files formatted correctly |

The unit and acceptance drivers ran concurrently with the visual audit and independent G.4 replay after the official product timing. Their launcher/driver pairs were 1944/4596 and 10568/5728. Driver wall times were 2,437.63 s and 2,895.07 s. The table uses pytest's own timers. QC-controlled skips include future milestones, unavailable training and external footage gates. The smoke result was matched by all 60 complete case IDs in the full-suite XML.

Cleanup removed eight early trial folders (497 file entries), 88 subsequent trial paths (5,835 file entries), two completed pytest scratch directories (98 and 444 files), and 11 temporary source crops/helpers from the independent reviewer. These are directory entries, including hard links. They do not measure reclaimed disk space. The first-B and interrupted-repeat trees were among the removed paths. The frozen baseline, part-A reference, final/repeat proof, audit and compact measurement logs were retained.

The original rejected-B audit/repeat process tree was stopped by verified PID (41720, 17124, 3600, 24804, 6072, 20900, 11140, 18124, 19464, 39648). The transition to disjoint renderers stopped 16660, 13284, 41456, 5080, 41148 and 13672. The interrupted pytest trees used 30876, 9408, 716, 18156, 5288, 34016, 24700, 4132, 3884, 17948, 18088, 17436, 2124, 28688, 12448, 2984, 8908 and 36980. The final process scan found zero remaining Python jobs with this round's driver paths. Full PID/command records and inventories are under `runs/m3r9/records` and `probe-history`.

No QC-owned file was changed and no source frame was committed. Independent QC sampling on L and the owner's milestone review remain unverified by the builder. D22 assigns the next step to QC's verdict.
