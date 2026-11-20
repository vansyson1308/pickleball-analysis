# M3 round 9 builder evidence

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

## Measurement inputs and round-8 baseline

The before tables are the round-8 product output in `runs/m3r8/final`. The before stage seconds are from its serial idle replay in `runs/m3r8/final_t`. The builder replayed QC's current probes on those tables. D-PUB reanalysis uses the local saved detections, QC's manual points, QC's Orlando and Daytona rosters, automatic identity on women, and the three frozen pose tables. All public media and local run tables remain under ignored paths.

| Round-8 measurement | Orlando | Daytona | Women |
|---|---:|---:|---:|
| Hits / bounces / rallies | 310/219/62 | 333/220/55 | 187/97/53 |
| Shots with a speed | 95 | 130 | 42 |
| Ball + event seconds on W | 124.04 | 151.68 | 77.70 |
| Crossings explained | 69/74 (.932) | 71/83 (.855) | 10/14 (.714) |
| Score changes with a matching end / exactly one rally per point / dead events per change | â€” | .951/.818/.05 | .432/.400/.08 |
| Hit/bounce events outside rallies | 0 | 0 | 0 |

AC-3.0b/c passed on both labelled clips. AC-3.5a passed on all three. The round-8 complexity probe counted 27 ball/contact keys including 14 ball keys, 1,398 ball and event lines including 148 in the 2-D tracker, 490 point and decoder lines, eight rally keys and six pose keys. Baseline probe text and hash snapshots are under `runs/m3r9/baseline/`.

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

The round-9 cutoff is 207/217. Before the changes, the build retained 65/87 verified bounces and attributed 177/185 retained hits to the decidable hitter. It emitted 34/81 audited dead-time contacts and 26/52 other false events of their audited type. The before key-by-key sheet is `runs/m3r9/baseline-dev.csv`.

## Builder verification sample

Frozen seeds were chosen before judging. Orlando, Daytona and women use independent NumPy generators seeded 73190411, 73190412 and 73190413 for precision. On each roster clip the sample has 60 hits and 20 bounces, and on women 30 hits and 10 bounces. Hits and bounces are stratified separately into confidence tertiles with ranking ties broken in frame order. Candidates within the first 20 seconds, published overlays, inserts, end changes and outros, or within one second of a cut are ineligible. Every selected event is at least 15 frames from each earlier QC event (including already released rechecks) and earlier builder precision events. Seeded selections, eligible tier populations, frame numbers, build table hashes and per-item verdicts are retained with the sample.

The event strobe superimposes raw moving ball-coloured pixels from eight frames on either side of the candidate clock, independently of the tracked ball coordinates. It rings the event pixel and labels the projected player IDs. Each precision item also has a source-frame context strip at âˆ’1, âˆ’â…“, 0, +â…“ and +1 s. A timed paddle/ground contact within Â±3 frames is true only if its type matches and it was in play. Dead time is recorded separately, and undecidable items are counted explicitly. For in-play precision the denominator contains true plus false-in-play events. For all-event precision it also contains dead-time false events. Both estimates weight decided rows by the eligible population divided by the sample size of their tertile. Wilson 95% intervals use the effective decided sample size, with raw counts printed alongside.

Recall uses seeds 96735289 and 96735290 for Orlando and Daytona. Each draw uses 30 disjoint two-second windows wholly within a decoded rally and 10 wholly outside. The entire interval avoids the non-play spans and stays at least 15 frames from earlier QC-audited frames. Each window has a source-pixel strobe of the full interval, event rings and signed offsets from the centre frame, and chronological unmarked source images at 13 instants. A visible in-play contact contributes once to found or missed (a documented hit or bounce within Â±3 frames, regardless of the emitted type for recall). Report inside and outside separately, also pooled, with Wilson intervals. QC's fresh full-size sample remains its own verdict.

Each measurement driver logs foreground subprocess IDs and exits under `runs/m3r9/<tag>/pids.jsonl`. Final reanalysis copies mutable metadata and pose, reads the saved detection file and may reuse the review page's source-stamped thumbnail cache. All stages and the normal CLI serialization run. G.4 compares each resulting output Parquet and CSV table to a separately initialized second CLI run. The builder's generated sample media and intermediate trial folders are local; cleanup targets are restricted to paths resolved beneath `runs/m3r9`, with relevant logs retained and no process selected by name.

The independent own1 probe on the fixed detection stream measured L0 1.000/1.000, L1 .682/.771, L2 .668/.768, L3 .664/.763, L4 .638/.749, and L5 .705/.812. It reported no assignment warnings. Applying the identity referees to the frozen public tables gave Orlando 129/130 and Daytona 55/55 correct IDs, with zero missing rows. All four IDs were present in .852/.904 of eligible frames, at least three in .988/.995. The M2 budget probe counted 25 keys and 1,023 lines. See the local m3r9 own1-ledger, identity, coverage and m2-keys logs.
