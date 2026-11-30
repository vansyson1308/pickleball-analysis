# M3 round 4b — Builder evidence

## Part A — copy-on-write and runtime

Baseline: `e278744`, QC instructions `574eba6`. W: Python 3.10, numpy 2.2.6, pandas 2.3.3, scipy 1.15.3, numba 0.63.1. Saved detections only. BLAS/OMP/MKL threads = 1. No inference or downloads.

The only direct write into a pandas-backed NumPy view found by the read/write audit was the flight mask; it now requests an owned copy. The new QC environment test failed before the change (83.78 s); after, it and the physics/reference/Jacobian unit tests pass: 22 passed in 113.20 s. Actual pandas 3 on L: not verified by builder.

Profiling the same 120-second Orlando input placed 81.24 of 96.90 s in trajectory evaluation. The numerical implementation now compiles the existing DOP853 equations, controller and tolerances, and integrates the six-state sensitivity matrix for an analytic residual Jacobian. Tests compare with SciPy dense output (including backwards/unsorted/read-only inputs), and independently central-difference the Jacobian. The optimizer still uses the same bounds, loss, priors and stopping limits. Constant contact significance is computed once per path; unused contact-strength calculations were removed. Shared fit-quality/court checks and initializer assembly remove duplication.

### Actual CLI replays

| Run | Stage before → A (s) | Budget W | Hit / bounce / rally before → A |
|---|---:|---:|---|
| pirates-orlando-men | 1001.43 → 123.42 | 185 | 186/372/41 → 186/372/41 |
| pirates-daytona | 783.42 → 128.63 | 305 | 203/348/52 → 203/348/52 |
| pirates-women | 615.51 → 74.23 | 132 | 56/193/55 → 56/192/55 |
| own1 | 160.59 → 17.51 | reported | 41/67/23 → 41/66/23 |

### Output differences — not byte-identical to the old numerical implementation

All hit frames, hitter ids and shot row keys remain unchanged in all four runs. Orlando and Daytona also keep every ball row key and contact type/frame. The numerical Jacobian replacement changes fitted values and covariance near observability boundaries; no contact threshold or decision rule was changed in A. In particular, the old `no supported metric flight` veto loses women bounce 20578 and own1 bounce 6645; their decision records explicitly change from supported to unsupported. Women ball frames 3809–3814 are additionally removed by the fitted outside-court decision. The final contact decision is the subject of part B.

| Run / table | Added keys | Removed keys | Max coordinate difference (m) | Max u/v difference (px; interpolation only) | Max confidence difference |
|---|---|---|---:|---:|---:|
| pirates-orlando-men / events | none | none | 0.004307 | 0.000000 | 0.514940 |
| pirates-orlando-men / shots | none | none | 0.004307 | 0.000000 | 0.015392 |
| pirates-orlando-men / ball | none | none | 0.184463 | 5.921666 | 0.000000 |
| pirates-daytona / events | none | none | 0.000579 | 0.000000 | 0.000131 |
| pirates-daytona / shots | none | none | 0.000579 | 0.000000 | 0.000101 |
| pirates-daytona / ball | none | none | 0.028911 | 1.801386 | 0.000000 |
| pirates-women / events | none | 20578 | 0.000753 | 0.000000 | 0.312715 |
| pirates-women / shots | none | none | 0.000753 | 0.000000 | 0.000276 |
| pirates-women / ball | none | 3809, 3810, 3811, 3812, 3813, 3814 | 0.309270 | 4.326358 | 0.000000 |
| own1 / events | none | 6645 | 0.001787 | 0.000000 | 0.001259 |
| own1 / shots | none | none | 0.001787 | 0.000000 | 0.001259 |
| own1 / ball | none | none | 0.007503 | 6.200195 | 0.000000 |

Largest shot-speed differences: Orlando/Daytona < 0.001 m/s; women 0.027539 m/s; own1 0.006103 m/s. Metric null masks can also change: Daytona one ball row, own1 twelve ball rows, women eighteen common ball rows (plus the six removed rows). Exact per-column maximum differences/null changes: local `runs/m3r4b/a-output-differences.json`; actual CLI logs `runs/m3r4b/*-a.log`.

### SHA256, before → A

| Run / table | Before | A |
|---|---|---|
| pirates-orlando-men / events | `11000b291d3399065814b5cefa23734ae72cddb98e902dfaf36ab72be36528fa` | `9881891773fd798f5ddf469d3efa20724bd29a8181462873c17beb9ae6b84f7b` |
| pirates-orlando-men / shots | `c6ba702826669e73a0e024e8217022cd0a870d8b460e3381a8d612019eb37cb0` | `682189d3444447cbe9d3be3bfbf7420cd82cfa683525d947d9b7bcff7a96d271` |
| pirates-orlando-men / ball | `4fe4368fe585f33de867fb6ff347bfa3c3e2ee842e9be5e02f01b46eb458a097` | `4a216ad9064456ec43de4d1346a92f7300b0625fcbe7b184e3107c07ef70b8d6` |
| pirates-daytona / events | `29a5ff9bdf1c9e7accea0d9914808f15f712299fd9ee4bb877cece6f349d26fa` | `98a4e571c1d51c307e08b139c4281215ac8d46c6a17ac49b3014e1ffc4b74e7c` |
| pirates-daytona / shots | `fbc38d2cb13081d35cf263632a7e0c3533952cedcae48ec12242e0dc759aee9b` | `ea38eb26edfc417418a0d6c5e3084e70f0fccb4d7c243a297bb76e0bdd4338ac` |
| pirates-daytona / ball | `f169032ebe8b4f2215617e13f6f52fe3a455c5480b8a31ec512154ee1b0d062c` | `1714f98c3279d69924fdd19b8c280b123b8342ef52377801e019d74cea401b06` |
| pirates-women / events | `c796655b93aa292e30d4772051ed9ab415816381972e652d94d3744d399892ab` | `28d30110747394f04cd1709062a642321a31e1d8d322f54258ef778c1ff115cf` |
| pirates-women / shots | `81cc84c04c606f2c495136bb8d20958bbf19ba5c842b3620f965f0c62a74fd2a` | `4d9a1cf775b6a38ff998e4733667ce4684d9dfde9fccd9df5a87eae9ec11569d` |
| pirates-women / ball | `b0127f60db280f1dce752004bb15c7ae9e4b37cd192183e2ab14fea038c2d267` | `29ce4bd612c7a7e0c07f7c65f56510f72a1818b2afbe37225e1ec81d6355deb3` |
| own1 / events | `952a4bae64b432de7e8a951d2ee756f0aa9eeec7ba7150cf9793a4e28709274a` | `3321ec604a76a7d6e39536eb0ab65affa5d88fc1b0ef271ba2ba1d31f3b771a2` |
| own1 / shots | `dd5496e475313e6d882393857d1f0ec52ef1de951de274fe9f58753662d9f090` | `2853e607f8f82e6a2e350fc1c8dd8dcd42b3b92136ce25b0471b35f9fae15d43` |
| own1 / ball | `cdad5464c3af8a7443e6bbee1ca6736af15951544965a27be0dfe4cb37e4bdb1` | `c182b0199caa9f42add87d3c50f9d3d9644cf963499688ed6aacbbe6c4af7694` |

### Inputs and identity — unchanged

| Run | players.parquet SHA256 (before = A) | detections.jsonl.gz SHA256 (before = A) |
|---|---|---|
| pirates-orlando-men | `458ae1e7fbf0419f2fc1b4d73e81e25e951c94862d90378c59e7315af875314b` | `343fbe9f7c515470325083c738e38e5246c49f59ed656799b74c0a59ddb3f70d` |
| pirates-daytona | `f764a1ce5f65dda2485f5ea27967e5f7d4f4a05db98287046646a83d043c2a9b` | `efee7f7bc9b1a6406e03efff725ccc6e120b1823ef3e3604815b63fd18a8ded4` |
| pirates-women | `04a318c522b816a3b8d82d9690a051cfb95c01ddb92e6bc3c230a2cca624c12a` | `835ea592bf855d1dcb26a9c373951b437f65d621e923325ae96b30c66b4e01b6` |
| own1 | `71b13a7c60294bb330bd7038b3cd6b5b6394668f24bee0178b6010f2a2542f6a` | `283ac61d21e20f85e5138e8218ae53d380ca79a5d3a863e3e920cd9fc84319ab` |

A checks: ruff check/format pass; M3 budget 28 keys (ball 14), 1,200 lines (2-D 148); M2 budget 25 / 1,023. The initial compiled-kernel acceptance run had 36 passed / 2 skipped and only the two expected new AC-3.1b failures (clean recall/precision .856655/.976654; weak .699659/.976190), 1,039.93 s. Final analytic-kernel AC-3.1-3.3 replay: 16 passed, 2 skipped, 2 deselected in 784.48 s (`a-m3-final.log`).

## Part B - contacts and their depth evidence

Hypothesis: missing metric depth cannot veto a supported 2-D contact. A reliable depth contradiction can veto or reclassify it; unsupported hit coordinates and flight quantities remain null with low confidence. Ball handling is not a paddle hit. This hand-back does **not** claim that the real-footage recall/hand-handling gates are closed.

The final implementation removes the unsupported-depth veto and obsolete gap-intersection heuristic; fits the paddle-contact clock jointly with the observed path; retains stationary-paddle blocks with a ball-velocity impulse; and compares continuous velocity, player-attached motion and one-versus-two impulses before retaining a hit. Box-padding uncertainty is shared across a flight instead of being counted as independent depth evidence for every frame. A well-measured contact can correct an overlapping 2-D hitter only when the original player is excluded and another tracked player is demonstrably in reach. No players rows, rally logic, detector or QC files changed. The unused paddle-motion threshold was removed.

| Run | Hits / bounces before → B | Shots with speed | Rallies | Ball + events seconds W |
|---|---|---|---|---|
| pirates-orlando-men | 186/372 → 503/380 | 132/186 → 94/503 | 41 → 41 | 1001.43 → 119.51 |
| pirates-daytona | 203/348 → 406/350 | 151/203 → 114/406 | 52 → 52 | 783.42 → 137.98 |
| pirates-women | 56/193 → 363/205 | 33/56 → 40/363 | 55 → 53 | 615.51 → 71.68 |
| own1 | 41/67 → 83/77 | 20/41 → 16/83 | 23 → 23 | 160.59 → 18.56 |

First final CLI passes ran serially, before the full suite and probes. Detailed CLI logs: `runs/m3r4b/*-b.log`; snapshot metrics: `b-results.json`. No output table from a diagnostic experiment is used for this final report.

| Crossings explained | Before | Final | Gate |
|---|---|---|---|
| Orlando | 36/110 (.327) | 86/102 (.843) | FAIL >= .85 |
| Daytona | 51/120 (.425) | 72/115 (.626) | FAIL >= .85 |
| Women | 5/31 (.161) | 18/33 (.545) | FAIL >= .70 |

### Gates and invariant checks

| AC-3.1b stream | Before R/P | Final R/P | TP / FP / FN |
|---|---|---|---|
| clean | .856655/.976654 | 0.955631/0.965517 | 280/10/13 |
| weak_detector | .699659/.976190 | 0.880546/0.908451 | 258/26/35 |

Full pytest on W: **576 passed / 151 skipped / 0 failed**, 4361.38 s (72.69 min). Log: `runs/m3r4b/b-full-final.log`. Read-only probes and later replay checks overlapped this suite; its wall time includes that host load.

| Acceptance module in full suite | Passed | Skipped | Failed |
|---|---|---|---|
| tests.acceptance.test_env | 1 | 0 | 0 |
| tests.acceptance.test_m2 | 35 | 3 | 0 |
| tests.acceptance.test_m2_regression | 22 | 0 | 0 |
| tests.acceptance.test_m3 | 18 | 2 | 0 |
| tests.acceptance.test_m3_ball | 11 | 0 | 0 |


M3 budget: 27 keys (ball 14), 1,200 ball/event lines (2-D 148). M2: 25 keys / 1,023 lines. Ruff check and format pass. All four players and detection hashes in part A also match part B. No QC-owned file changed. No image, clip or thumbnail is committed.

G.4: {'pirates-orlando-men': True, 'pirates-daytona': True, 'pirates-women': True, 'own1': True}. Every Parquet and CSV table is compared byte-for-byte on the repeat, not only event keys; hashes are in `runs/m3r4b/g4-final.json`.

Ball-track flight correct/wrong: Orlando .991/.002 → .993/.000; Daytona .978/.009 → .974/.013. Daytona flight+second .963/.008 → .960/.012; AC-3.0b/c remain PASS. Baseline full window logs: `runs/m3r4b/*-pub_ball-before.log`. These sparse ball labels do not excuse the foreign-event regression documented below.

Restored round-3 hits that were previously missing include seven verified true contacts and nine known-false contacts with no metric depth. Both groups carry the same low confidence; a confidence cutoff alone does not separate them. Five further true and two false contacts return with metric support.

### Audit retention, ±3 frames

| Audit | Type | True keys | Before | After |
|---|---|---|---|---|
| m3_round3_events_audit | hit | 30 | {'found': 13, 'missed': 14, 'found (hitter unresolved)': 1, 'wrong type': 2} | {'found': 23, 'missed': 4, 'wrong player': 1, 'found (hitter unresolved)': 1, 'wrong type': 1} |
| m3_round3_events_audit | bounce | 17 | {'found': 15, 'missed': 2} | {'found': 15, 'missed': 2} |
| m3_round4_events_audit | hit | 37 | {'found': 37} | {'found': 36, 'missed': 1} |
| m3_round4_events_audit | bounce | 21 | {'found': 21} | {'found': 21} |

“Found” is retention at the labelled frame/type/id, not a new precision estimate. E41 has no decidable hitter in QC’s note and is marked hitter unresolved in both runs. E71’s round-3 label explicitly names a wrong near-side hitter; the e278744 baseline emits a bounce there (wrong type), and the final run misses its ±3-frame window. That listed hitter is not treated as verified truth. Frame/type retention of true round-3 hits is 14 → 25/30; of the final 25, 23 have the labelled id, one is wrong and one is undecidable. The fresh QC audit is **not verified by builder**.

| Key | Clip/frame | QC verdict | Before | After | Emitted within ±3 |
|---|---|---|---|---|---|
| E1 | O/3661 | correct | found | found | 3661:hit:B1 |
| E2 | O/6961 | false | missed | found | 6961:hit:A2 |
| E3 | O/9421 | correct | missed | found | 9421:hit:B2 |
| E4 | O/11198 | correct | found | found | 11198:hit:B1 |
| E5 | O/14520 | correct | found | found | 14520:hit:A1 |
| E6 | O/17086 | correct | found | found | 17086:hit:A1 |
| E7 | O/20183 | correct | missed | found | 20184:hit:B2 |
| E8 | O/22196 | unclear | missed | found | 22196:hit:B1 |
| E9 | O/24463 | correct | missed | found | 24463:hit:A2 |
| E10 | O/26691 | correct | missed | found | 26691:hit:B2 |
| E11 | O/28990 | correct | missed | found | 28990:hit:B1 |
| E12 | O/31734 | false | missed | found | 31734:hit:A1 |
| E13 | O/33981 | false | missed | found | 33980:hit:A2 |
| E14 | O/37306 | correct | found | found | 37306:hit:A1 |
| E15 | O/39858 | correct | missed | found | 39858:hit:B2 |
| E16 | O/42703 | correct | missed | found | 42703:hit:B2 |
| E17 | O/43994 | correct | missed | found | 43994:hit:A1 |
| E18 | O/47706 | correct | found | found | 47706:hit:A2 |
| E19 | O/51023 | correct | missed | found | 51023:hit:B1 |
| E20 | O/53642 | correct | missed | missed | none |
| E21 | O/5955 | correct | found | found | 5955:bounce:- |
| E22 | O/11175 | correct | found | found | 11175:bounce:- |
| E23 | O/17287 | unclear | found | found | 17287:bounce:- |
| E24 | O/22526 | correct | missed | found | 22526:bounce:- |
| E25 | O/25908 | correct | found | found | 25908:bounce:- |
| E26 | O/30337 | correct | found | found | 30337:bounce:- |
| E27 | O/34535 | correct | found | found | 34535:bounce:- |
| E28 | O/39841 | correct | found | found | 39841:bounce:- |
| E29 | O/46461 | correct | found | missed | none |
| E30 | O/52106 | unclear | found | found | 52106:bounce:- |
| E31 | D/4304 | correct | found | found | 4304:hit:A2 |
| E32 | D/6247 | correct | found | found | 6247:hit:B1 |
| E33 | D/8832 | false | found | found | 8832:hit:A2 |
| E34 | D/11361 | false | missed | found | 11361:hit:A1 |
| E35 | D/14170 | correct | missed | found | 14170:hit:A1 |
| E36 | D/16226 | correct | found | found | 16226:hit:B1 |
| E37 | D/18759 | false | missed | found | 18759:hit:A2 |
| E38 | D/22011 | false | missed | found | 22011:hit:A1 |
| E39 | D/24748 | correct | missed | wrong player | 24748:hit:B1 |
| E40 | D/26974 | correct | missed | found | 26974:hit:B2 |
| E41 | D/29620 | correct | found (hitter unresolved) | found (hitter unresolved) | 29620:hit:B1 |
| E42 | D/32210 | correct | missed | missed | none |
| E43 | D/34179 | unclear | missed | missed | none |
| E44 | D/35825 | correct | wrong type | wrong type | 35825:bounce:- |
| E45 | D/38207 | unclear | missed | found | 38207:hit:A2 |
| E46 | D/40981 | false | found | found | 40981:hit:B1 |
| E47 | D/43171 | correct | found | found | 43171:hit:B2 |
| E48 | D/45904 | correct | found | found | 45904:hit:B1 |
| E49 | D/48188 | false | missed | found | 48188:hit:A1 |
| E50 | D/50918 | false | missed | found | 50918:hit:B1 |
| E51 | D/5776 | correct | found | found | 5776:bounce:- |
| E52 | D/10880 | correct | found | found | 10880:bounce:- |
| E53 | D/16202 | correct | found | found | 16202:bounce:- |
| E54 | D/19766 | correct | found | found | 19766:bounce:- |
| E55 | D/26258 | unclear | found | found | 26258:bounce:- |
| E56 | D/32254 | correct | missed | missed | none |
| E57 | D/36389 | correct | found | found | 36389:bounce:- |
| E58 | D/39940 | correct | found | found | 39940:bounce:- |
| E59 | D/44791 | false | found | found | 44788:bounce:- |
| E60 | D/49378 | unclear | found | found | 49378:bounce:- |
| E61 | W/2607 | unclear | missed | missed | none |
| E62 | W/4584 | unclear | missed | found | 4584:hit:B2 |
| E63 | W/6415 | correct | found | missed | none |
| E64 | W/8191 | false | missed | missed | none |
| E65 | W/10417 | false | missed | found | 10419:hit:A2 |
| E66 | W/11975 | false | missed | wrong player | 11977:hit:A1 |
| E67 | W/13557 | unclear | found | found | 13557:hit:A1 |
| E68 | W/14701 | false | missed | missed | none |
| E69 | W/17188 | correct | found | found | 17188:hit:A1 |
| E70 | W/19496 | false | missed | found | 19494:hit:A2 |
| E71 | W/22246 | correct | wrong type | missed | none |
| E72 | W/24558 | unclear | missed | found | 24557:hit:A1 |
| E73 | W/4065 | unclear | missed | missed | none |
| E74 | W/7900 | unclear | missed | missed | none |
| E75 | W/11202 | unclear | found | found | 11202:bounce:-, 11205:hit:B2 |
| E76 | W/15086 | correct | found | found | 15086:bounce:- |
| E77 | W/19313 | unclear | missed | missed | none |
| E78 | W/23467 | correct | found | found | 23467:bounce:- |
| F101 | O/3517 | false | found | found | 3517:hit:A2 |
| F102 | O/7260 | correct | found | found | 7260:hit:A1 |
| F103 | O/9619 | correct | found | found | 9619:hit:B2 |
| F104 | O/10824 | unclear | found | missed | none |
| F105 | O/14378 | false | found | found | 14378:hit:A1 |
| F106 | O/16876 | correct | found | found | 16876:hit:A1 |
| F107 | O/19443 | unclear | found | found | 19443:hit:B2 |
| F108 | O/20699 | false | found | found | 20699:hit:A1 |
| F109 | O/22419 | correct | found | found | 22419:hit:A2 |
| F110 | O/25809 | correct | found | found | 25809:hit:A2 |
| F111 | O/28459 | correct | found | found | 28459:hit:A2 |
| F112 | O/31291 | correct | found | found | 31291:hit:A2 |
| F113 | O/32894 | false | found | found | 32894:hit:A2 |
| F114 | O/35101 | false | found | found | 35101:hit:A2, 35103:hit:A2 |
| F115 | O/38578 | correct | found | found | 38578:hit:A1 |
| F116 | O/41358 | correct | found | found | 41358:hit:A2 |
| F117 | O/43380 | correct | found | found | 43380:hit:B1 |
| F118 | O/45760 | unclear | found | found | 45760:hit:A1 |
| F119 | O/50313 | correct | found | found | 50313:hit:A1 |
| F120 | O/52832 | correct | found | found | 52832:hit:A1 |
| F121 | O/5607 | unclear | found | found | 5607:bounce:- |
| F122 | O/11289 | correct | found | found | 11289:bounce:- |
| F123 | O/16714 | correct | found | found | 16714:bounce:- |
| F124 | O/21802 | correct | found | found | 21802:bounce:- |
| F125 | O/26137 | correct | found | found | 26137:bounce:- |
| F126 | O/31184 | correct | found | found | 31184:bounce:- |
| F127 | O/35513 | correct | found | found | 35513:bounce:- |
| F128 | O/40201 | correct | found | found | 40201:bounce:- |
| F129 | O/45567 | correct | found | found | 45567:bounce:- |
| F130 | O/51671 | correct | found | found | 51671:bounce:- |
| F137 | D/3371 | correct | found | found | 3371:hit:A2 |
| F138 | D/7323 | correct | found | found | 7323:hit:A2 |
| F139 | D/9852 | false | found | missed | none |
| F140 | D/14953 | false | found | found | 14953:hit:A2 |
| F141 | D/16045 | false | found | found | 16045:hit:A2 |
| F142 | D/17988 | correct | found | found | 17988:hit:A1 |
| F143 | D/22085 | correct | found | found | 22085:hit:B1 |
| F144 | D/27149 | correct | found | found | 27149:hit:B1 |
| F145 | D/29475 | correct | found | found | 29475:hit:B2 |
| F146 | D/31360 | correct | found | found | 31360:hit:A1 |
| F147 | D/34602 | correct | found | found | 34602:hit:A1 |
| F148 | D/35592 | correct | found | found | 35592:hit:A2 |
| F149 | D/37004 | false | found | found | 37004:hit:B2, 37006:hit:B2 |
| F150 | D/39752 | correct | found | found | 39752:hit:B1 |
| F151 | D/42231 | false | found | found | 42231:hit:B2 |
| F152 | D/42699 | correct | found | missed | none |
| F153 | D/45803 | false | found | found | 45803:hit:B1 |
| F154 | D/49285 | correct | found | found | 49285:hit:A2 |
| F155 | D/50247 | correct | found | found | 50247:hit:A1 |
| F156 | D/51222 | correct | found | found | 51222:hit:B2 |
| F157 | D/6073 | correct | found | found | 6073:bounce:- |
| F158 | D/11522 | correct | found | found | 11522:bounce:- |
| F159 | D/16485 | correct | found | found | 16485:bounce:- |
| F160 | D/19576 | correct | found | found | 19576:bounce:- |
| F161 | D/26022 | unclear | found | found | 26022:bounce:- |
| F162 | D/31344 | correct | found | found | 31344:bounce:- |
| F163 | D/35962 | unclear | found | found | 35962:bounce:- |
| F164 | D/39387 | correct | found | found | 39387:bounce:- |
| F165 | D/44396 | correct | found | found | 44396:bounce:- |
| F166 | D/49946 | correct | found | found | 49946:bounce:- |
| F173 | W/3829 | unclear | found | found | 3829:hit:A2 |
| F174 | W/5080 | correct | found | found | 5080:hit:B2 |
| F175 | W/9086 | correct | found | found | 9086:hit:B1 |
| F176 | W/12198 | correct | found | found | 12198:hit:A1 |
| F177 | W/12606 | correct | found | found | 12606:hit:A2 |
| F178 | W/13677 | correct | found | found | 13677:hit:B1 |
| F179 | W/16406 | correct | found | found | 16406:hit:A1 |
| F180 | W/17682 | correct | found | found | 17682:hit:A2 |
| F181 | W/19059 | correct | found | found | 19059:hit:A2 |
| F182 | W/21276 | correct | found | found | 21276:hit:A1 |
| F183 | W/21858 | correct | found | found | 21858:hit:A1 |
| F184 | W/24967 | correct | found | found | 24967:hit:B2 |
| F185 | W/4349 | correct | found | found | 4349:bounce:- |
| F186 | W/7306 | correct | found | found | 7306:bounce:- |
| F187 | W/12408 | unclear | found | wrong type | 12408:hit:A2 |
| F188 | W/17351 | correct | found | found | 17351:bounce:- |
| F189 | W/22462 | unclear | found | found | 22462:bounce:- |
| F190 | W/24430 | correct | found | found | 24430:bounce:- |

### Visual check and remaining limitations

Builder inspected local nine-frame strips (10 Hz, ±0.4 s) for all eleven false hand keys: `runs/m3r4b/F*-hand.png`. F101/F113/F114 show raised-hand release; F139/F141 handling/dribble, F140/F149 raise/drop, F151 a preceding paddle tap followed by a catch, F153 an overhead catch. F105 has a nearby paddle tap and hand action; F108 is ambiguous at this strip rate. These strips do not establish exact ±3-frame truth for the ambiguous cases. The per-key table above records the final output, including false events still retained; they are a remaining F-v2-30 failure.

Across the full round-3 audit, emitted known-false events increase from 3/16 to 14/16 (false hits 2/15 to 13/15). Round-4 false hand hits decrease only from 11/11 to 10/11. The recall gain therefore fails the required real-footage precision tradeoff; the candidate is not ready for acceptance.

Known foreign-ball regression: E37, E38, E49, E65, E66 and E70 from the round-3 audit are emitted again (E66 also has a different player id). Their fits cannot establish metric support; retaining their 2-D candidates therefore reintroduces false contacts. This is an unresolved failure of the contact decision, even though the labelled ball-track gates pass. F152 has a same-player hit at frame 42704, five frames after its 42699 audit key, so it remains missed under the required tolerance.

Three complete rallies per clip: **not verified by builder**. Only short contact strips at O 71/281/699.7 s, D 251/315/485.5 s and W 40.2/139/295 s were inspected. No full-rally precision/recall claim is made. The near-camera server contact remains a limitation. Additional Daytona frame-3260 strip starts at source x=0: a red player reaches into the image from outside its left edge; the tracked-player table has no reachable actor at the fitted turn. Other remaining misses include short/long detection gaps, ambiguous hand handling and failed turn/depth assignment; not every missing hit has been visually resolved.

### Complete final probe output

#### pirates-orlando-men / pub_crossings

```text
pirates-orlando-men: 357 bounces on the court outside intro/inserts/outro; 102 crossings (opposite sides, <= 4 s)
  explained 86 = 0.843; wrong side 1 = 0.010; unexplained 15 = 0.147
 bounce0  bounce1     t0   dt     verdict
    1406     1483  23.46 1.28 unexplained
    5607     5836  93.54 3.82 unexplained
    8408     8487 140.27 1.32 unexplained
   13644    13715 227.63 1.18 unexplained
   16196    16272 270.20 1.27 unexplained
   18306    18386 305.41 1.33 unexplained
   20594    20689 343.58 1.58  wrong side
   23742    23849 396.10 1.79 unexplained
   25924    26137 432.50 3.55 unexplained
   27896    27971 465.40 1.25 unexplained
   28311    28421 472.32 1.84 unexplained
   28581    28673 476.83 1.53 unexplained
   47622    47688 794.49 1.10 unexplained
   50233    50294 838.05 1.02 unexplained
   51060    51202 851.85 2.37 unexplained
   52688    52751 879.01 1.05 unexplained
GATE AC-3.5b (crossings explained >= 0.85): FAIL
```

#### pirates-orlando-men / pub_events

```text
pirates-orlando-men: 503 hits, 380 bounces in 16.2 min (31 hits per minute)
  hits per player {'A1': 153, 'A2': 149, 'B2': 111, 'B1': 90}; without a player id 0
  reach: median 0.46 m, p90 0.80 m, p99 1.27 m; far (> 2 m) 0 = 0.000; no players row 0 = 0.000
  depth: 472 hits with a box; size ratio median 1.52; ball behind the hitter (ratio < 0.5) 0.000
  same player again within 1.0 s: 108 = 0.215 of the hits
  events inside {'insert 356.5-361s': 0, 'outro 955-974.1s': 1}
GATE AC-3.5a (possible contacts): PASS
```

#### pirates-orlando-men / pub_ball

```text
pirates-orlando-men: 477 labelled frames in 18 windows, R = 15 px; stored ball boxes per frame 1.68
  flight         n 441 | B1 conf>=0.25 0.891, any 0.937, ceiling 0.975 | track correct 0.993  wrong place 0.000  missing 0.007
  near_camera    n  36 | B1 conf>=0.25 0.083, any 0.306, ceiling 0.333 | track correct 0.111  wrong place 0.028  missing 0.861
  flight+second  n 441 | B1 conf>=0.25 0.891, any 0.937, ceiling 0.975 | track correct 0.993  wrong place 0.000  missing 0.007
  all windows    n 477 | B1 conf>=0.25 0.830, any 0.889, ceiling 0.927 | track correct 0.927  wrong place 0.002  missing 0.071
  ball rows 35844 (0.614 of the clip); source {'det': 29786, 'interp': 6058}; segments 672
  hazards: rows on a static place 0.000; rows inside {'insert 356.5-361s': 1, 'outro 955-974.1s': 58} (reported); det rows on a box > 130 px: 0
                        n  b1_conf    b1  correct  wrong
window_t0 kind
73        flight       29     0.93  0.93     0.97   0.00
88        flight       30     0.83  1.00     1.00   0.00
276       near_camera  15     0.00  0.27     0.00   0.00
291       flight       30     0.90  0.93     1.00   0.00
320       flight       29     0.97  0.97     0.97   0.00
349       flight       18     0.89  0.94     1.00   0.00
363       flight       29     1.00  1.00     1.00   0.00
378       flight       29     1.00  1.00     1.00   0.00
450       flight       28     0.89  0.96     1.00   0.00
494       flight       29     1.00  1.00     1.00   0.00
523       flight       17     0.59  0.76     1.00   0.00
537       flight       29     0.66  0.72     1.00   0.00
552       flight       30     0.80  0.80     1.00   0.00
639       flight       25     0.68  0.88     0.96   0.00
668       flight       30     0.97  1.00     1.00   0.00
697       near_camera  21     0.14  0.33     0.19   0.05
726       flight       29     1.00  1.00     1.00   0.00
842       flight       30     1.00  1.00     1.00   0.00
GATE AC-3.0c (flight): PASS
GATE AC-3.0b (flight+second): PASS
```

#### pirates-orlando-men / pub_identity

```text
pirates-orlando-men: 130 labels in 39 frames -> correct 129, wrong id 1, no row 0; identity correctness 0.992
   frame 6084 (t=101.5 s): A1 expected, ['B2'] found
```

#### pirates-orlando-men / pub_coverage

```text
pirates-orlando-men: 9496 sampled frames outside insert/outro; detector offers >= 4 people in the tracking area in 6559 (0.691); of those: all four ids 0.852, >= 3 ids 0.988
```

#### pirates-orlando-men / qc

```text
[PASS] table_schemas: all 7 tables present with SPEC columns
[PASS] metrics_schema: valid against metrics.schema.json
[PASS] detections_present: 58390 frames; 222876 person boxes in 99.9% of frames; 64486 ball boxes in 80.5% of frames
[PASS] players_present: 205837 player rows (min 1)
[PASS] player_speed: max player speed 6.539345346160946 m/s (limit 8.0)
[PASS] ball_speed: max ball speed 20.982784683479114 m/s (limit 35.0)
[PASS] players_per_side: max 2 players on one side in a frame, max 2 ids per team in a frame (limit 2)
[PASS] calibration: calibration status: manual; failed requires manual points
{"passed": true, "qc_json": "C:\\Users\\MSI\\Documents\\Pickleball\\own\\pub\\pirates-orlando-men\\run\\qc.json"}
```

#### pirates-daytona / pub_crossings

```text
pirates-daytona: 327 bounces on the court outside intro/inserts/outro; 115 crossings (opposite sides, <= 4 s)
  explained 72 = 0.626; wrong side 2 = 0.017; unexplained 41 = 0.357
 bounce0  bounce1     t0   dt     verdict
    3126     3233  52.15 1.79 unexplained
    3233     3322  53.94 1.48 unexplained
    4910     5056  81.92 2.44 unexplained
    5633     5715  93.98 1.37 unexplained
    5715     5776  95.35 1.02 unexplained
    6297     6363 105.05 1.10 unexplained
    6383     6433 106.49 0.83 unexplained
    7003     7125 116.83 2.04 unexplained
    7125     7231 118.87 1.77 unexplained
    8050     8130 134.30 1.33 unexplained
   13914    14144 232.13 3.84  wrong side
   15344    15510 255.99 2.77 unexplained
   16624    16716 277.34 1.53 unexplained
   18960    19039 316.32 1.32 unexplained
   19576    19685 326.59 1.82 unexplained
   19685    19766 328.41 1.35 unexplained
   20658    20760 344.64 1.70 unexplained
   23168    23250 386.52 1.37 unexplained
   24544    24628 409.48 1.40 unexplained
   24628    24693 410.88 1.08 unexplained
   25641    25823 427.78 3.04 unexplained
   25823    25910 430.81 1.45 unexplained
   26149    26258 436.25 1.82  wrong side
   27194    27249 453.69 0.92 unexplained
   27329    27398 455.94 1.15 unexplained
   27503    27565 458.84 1.03 unexplained
   34314    34410 572.47 1.60 unexplained
   39062    39183 651.68 2.02 unexplained
   39183    39269 653.70 1.43 unexplained
   39387    39546 657.11 2.65 unexplained
   42405    42485 707.46 1.33 unexplained
   42740    42862 713.05 2.04 unexplained
   42919    43093 716.03 2.90 unexplained
   44699    44768 745.73 1.15 unexplained
   44768    44788 746.88 0.33 unexplained
   45065    45130 751.83 1.08 unexplained
   45130    45197 752.92 1.12 unexplained
   45258    45465 755.05 3.45 unexplained
   45465    45537 758.51 1.20 unexplained
   45824    45889 764.50 1.08 unexplained
   47582    47721 793.83 2.32 unexplained
   47721    47795 796.15 1.23 unexplained
   52866    52936 881.98 1.17 unexplained
GATE AC-3.5b (crossings explained >= 0.85): FAIL
```

#### pirates-daytona / pub_events

```text
pirates-daytona: 406 hits, 350 bounces in 15.5 min (26 hits per minute)
  hits per player {'B2': 117, 'A2': 99, 'A1': 97, 'B1': 93}; without a player id 0
  reach: median 0.50 m, p90 0.81 m, p99 1.13 m; far (> 2 m) 0 = 0.000; no players row 0 = 0.000
  depth: 380 hits with a box; size ratio median 1.37; ball behind the hitter (ratio < 0.5) 0.000
  same player again within 1.0 s: 82 = 0.202 of the hits
  events inside {'insert 240.5-245s': 0, 'outro 910-932.1s': 2}
GATE AC-3.5a (possible contacts): PASS
```

#### pirates-daytona / pub_ball

```text
pirates-daytona: 519 labelled frames in 20 windows, R = 15 px; stored ball boxes per frame 2.22
  flight         n 461 | B1 conf>=0.25 0.744, any 0.863, ceiling 0.959 | track correct 0.974  wrong place 0.013  missing 0.013
  second_ball    n  58 | B1 conf>=0.25 0.586, any 0.724, ceiling 0.845 | track correct 0.845  wrong place 0.000  missing 0.155
  flight+second  n 519 | B1 conf>=0.25 0.726, any 0.848, ceiling 0.946 | track correct 0.960  wrong place 0.012  missing 0.029
  all windows    n 519 | B1 conf>=0.25 0.726, any 0.848, ceiling 0.946 | track correct 0.960  wrong place 0.012  missing 0.029
  ball rows 31066 (0.556 of the clip); source {'det': 25106, 'interp': 5960}; segments 515
  hazards: rows on a static place 0.000; rows inside {'insert 240.5-245s': 12, 'outro 910-932.1s': 159} (reported); det rows on a box > 130 px: 0
                        n  b1_conf    b1  correct  wrong
window_t0 kind
102       flight       30     0.60  0.77     1.00   0.00
129       flight       29     0.66  0.83     1.00   0.00
170       flight       25     0.80  0.88     0.92   0.04
210       flight       25     0.60  0.72     1.00   0.00
251       second_ball  30     0.43  0.57     0.70   0.00
305       flight       29     0.62  0.79     0.97   0.00
318       flight       17     0.76  0.82     0.82   0.12
386       second_ball  28     0.75  0.89     1.00   0.00
413       flight       29     0.90  1.00     1.00   0.00
453       flight       28     0.75  0.93     1.00   0.00
494       flight       27     0.52  0.63     0.93   0.07
521       flight       19     0.84  0.95     0.95   0.00
561       flight       23     0.96  1.00     1.00   0.00
575       flight       29     0.86  0.86     0.93   0.00
588       flight       19     1.00  1.00     1.00   0.00
710       flight       29     0.72  0.90     1.00   0.00
723       flight       21     0.76  0.86     0.95   0.05
750       flight       27     0.85  0.96     1.00   0.00
764       flight       29     0.45  0.72     1.00   0.00
818       flight       26     0.92  1.00     1.00   0.00
GATE AC-3.0c (flight): PASS
GATE AC-3.0b (flight+second): PASS
```

#### pirates-daytona / pub_identity

```text
pirates-daytona: 55 labels in 18 frames -> correct 55, wrong id 0, no row 0; identity correctness 1.000
```

#### pirates-daytona / pub_coverage

```text
pirates-daytona: 9046 sampled frames outside insert/outro; detector offers >= 4 people in the tracking area in 6140 (0.679); of those: all four ids 0.904, >= 3 ids 0.995
```

#### pirates-daytona / qc

```text
[PASS] table_schemas: all 7 tables present with SPEC columns
[PASS] metrics_schema: valid against metrics.schema.json
[PASS] detections_present: 55869 frames; 764531 person boxes in 100.0% of frames; 66173 ball boxes in 72.9% of frames
[PASS] players_present: 196666 player rows (min 1)
[PASS] player_speed: max player speed 7.549955516089795 m/s (limit 8.0)
[PASS] ball_speed: max ball speed 26.23653069955887 m/s (limit 35.0)
[PASS] players_per_side: max 2 players on one side in a frame, max 2 ids per team in a frame (limit 2)
[PASS] calibration: calibration status: manual; failed requires manual points
{"passed": true, "qc_json": "C:\\Users\\MSI\\Documents\\Pickleball\\own\\pub\\pirates-daytona\\run\\qc.json"}
```

#### pirates-women / pub_crossings

```text
pirates-women: 182 bounces on the court outside intro/inserts/outro; 33 crossings (opposite sides, <= 4 s)
  explained 18 = 0.545; wrong side 3 = 0.091; unexplained 12 = 0.364
 bounce0  bounce1     t0   dt     verdict
    1685     1760  56.22 2.50 unexplained
    2207     2309  73.64 3.40 unexplained
    2889     2997  96.40 3.60 unexplained
    3557     3592 118.69 1.17 unexplained
    6327     6372 211.11 1.50 unexplained
   10717    10814 357.59 3.24 unexplained
   13364    13438 445.91 2.47  wrong side
   13934    14051 464.93 3.90 unexplained
   14408    14481 480.75 2.44 unexplained
   17074    17178 569.70 3.47  wrong side
   20474    20519 683.15 1.50  wrong side
   22807    22846 760.99 1.30 unexplained
   24650    24692 822.49 1.40 unexplained
   25062    25142 836.24 2.67 unexplained
   25645    25754 855.69 3.64 unexplained
GATE AC-3.5b (crossings explained >= 0.7): FAIL
```

#### pirates-women / pub_events

```text
pirates-women: 363 hits, 205 bounces in 15.0 min (24 hits per minute)
  hits per player {'A2': 162, 'A1': 111, 'B2': 48, 'B1': 42}; without a player id 0
  reach: median 0.45 m, p90 1.11 m, p99 1.51 m; far (> 2 m) 0 = 0.000; no players row 0 = 0.000
  depth: 303 hits with a box; size ratio median 1.10; ball behind the hitter (ratio < 0.5) 0.010
  same player again within 1.0 s: 99 = 0.273 of the hits
  events inside {'insert 220.5-224.5s': 0, 'outro 886-907.9s': 0}
GATE AC-3.5a (possible contacts): PASS
```

#### pirates-women / qc

```text
[PASS] table_schemas: all 7 tables present with SPEC columns
[PASS] metrics_schema: valid against metrics.schema.json
[PASS] detections_present: 27211 frames; 338914 person boxes in 100.0% of frames; 16862 ball boxes in 49.1% of frames
[PASS] players_present: 92233 player rows (min 1)
[PASS] player_speed: max player speed 6.692205445173494 m/s (limit 8.0)
[PASS] ball_speed: max ball speed 17.219963844648653 m/s (limit 35.0)
[PASS] players_per_side: max 2 players on one side in a frame, max 2 ids per team in a frame (limit 2)
[PASS] calibration: calibration status: manual; failed requires manual points
{"passed": true, "qc_json": "C:\\Users\\MSI\\Documents\\Pickleball\\own\\pub\\pirates-women\\run\\qc.json"}
```

#### own1 ledger

```text
in-rally frames: 3759; roster: C:\Users\MSI\Documents\Pickleball\pickleball-analysis\qc\fixtures\own\own1_roster.json; warnings: 0
level           <6000     >=6000   (share of in-rally frames with >= 4)
L0              1.000      1.000
L1              0.682      0.771
L2              0.668      0.768
L3              0.664      0.763
L4              0.638      0.749
L5              0.705      0.812
worst in-rally seconds (L1>=4 but L5<4): 32s:30, 33s:26, 5s:16, 7s:16, 207s:12, 6s:11, 31s:6, 71s:5, 325s:5, 151s:2
assignment warnings: {}
```

### Final B table hashes

| Run | Table | SHA256 |
|---|---|---|
| pirates-orlando-men | events | a47046257c73dc26c268f0fc3121be976016847ebd30dff5adf474f5652218db |
| pirates-orlando-men | shots | 911a9d3ff1e4604c910924003cdf417a386bfc80107ca67978008d918dcfa6e7 |
| pirates-orlando-men | ball | c8242ff55a9866d7b3f78fcd7c48c841d5764924259508c30fd5e2c89c86441b |
| pirates-daytona | events | 3ef1e38cfd371f1a913a463e38edfdac37ba96876058c96ae7aa616b9f751b4b |
| pirates-daytona | shots | dbbce95cb404a31c01164df5e07d908f967e84ed105f1e02cd2952d4fe3dd3b8 |
| pirates-daytona | ball | b0e65f94b7d86389cde78b57dcb599c3165e8cab79864c8219fa1181215b0e55 |
| pirates-women | events | c365f2ce9e7494cf9ad3183d7dd403173244fe714d5ff4b1d4357beb69151b9e |
| pirates-women | shots | 5dacd76c815053450c36cd89dd74a565ac8604cdde279ad2ac0dca51f7bdcea8 |
| pirates-women | ball | af1e44e6c3736347cd1be35f29721b9e1dbdbc672c23d1b17b9a97987c29adf1 |
| own1 | events | 3af4e11de6e4784a0008b58b307f23055db21cde143b21a947d6f645426148d2 |
| own1 | shots | ca14236c50d857aa82463321ddabfbea97af17e86145e71e556d83413b1cdd6a |
| own1 | ball | 690094b93375b94d4c2f090ccd208e3da67f91dcad2df4f27af1ae25dcb4966a |
