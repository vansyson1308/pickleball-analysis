# Archived QC verdict from CURRENT.md

## QC verdict — M3 round 2 (`f68cb9b`, `806ccde`, `1c347c5`): ACCEPTED
QC-owned paths untouched; ruff clean; the new detections were copied from W and checked on L.
| Check | Builder | QC on L |
|---|---|---|
| Full suite | 507 P / 167 S / 1 xfail | 507 P / 167 S / 1 xfail (37 min 34 s) |
| Stored detections: everything but `balls` | bytes unchanged | identical on all 3 clips (hash of each stream without `balls`) |
| Confident ball boxes old → new | 147,521 match, shift 0 | 64,486 + 66,173 + 16,862 = 147,521 identical; faint boxes added 33,425 / 58,008 / 16,414 |
| `players.parquet` before = after | 4 hashes equal | 3 D-PUB hashes equal; own1 L4 .638/.749, L5 .705/.812 |
| AC-3.0c D-PUB, published sample (flights + near-lens) | .942/.006 · .959/.021 | same |
| **Held-out: 14 fresh windows, 349 frames** | not verified | Orlando **.877 / .000** (4 flight windows .991; the near-lens window 0 of 15) · Daytona **.982 / .018** |
| D-PUB identity / coverage | 129/130, 55/55; .852/.904 | same |
| AC-2.6 | — | 71–73 s raw, factor 1.268 → **57.0 normalised s** (3 runs; a 2-run reading of 59.4 was noise) |
| Budgets | ball 14 keys / 148 lines; identity 25 / 1,023 | same |

The fresh windows are now published: the sample is 477 + 519 centres in 18 + 20 windows and is read by window kind.
On `flight` windows the track is on the ball in **0.991 / 0.970** of the frames and elsewhere in 0.002 / 0.020.
