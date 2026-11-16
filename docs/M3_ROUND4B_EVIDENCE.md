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

A checks: ruff check/format pass; M3 budget 28 keys (ball 14), 1,200 lines (2-D 148); M2 budget 25 / 1,023. The initial compiled-kernel acceptance run had 36 passed / 2 skipped and only the two expected new AC-3.1b failures (clean recall/precision .856655/.976654; weak .699659/.976190), 1,039.93 s. Final analytic-kernel AC-3.1–3.3 replay is running separately; its result and the final full suite will be recorded with part B.

## Part B — pending

Hypothesis: missing metric depth cannot veto an otherwise supported 2-D contact; a ball held, released, tossed or caught is not a paddle contact. No part-B contact change is included in the part-A commit.
