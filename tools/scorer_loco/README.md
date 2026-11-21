# Contact scorer — leave-one-clip-out models (M3 round 10, DECISIONS D23; M4 round 1 A)

The product ships `pickleball_analysis/events/scorer_model.json`, trained on Orlando + Daytona (women is never trained on).
Every gate number on a roster clip comes from the model trained on the *other* clip:

| run | model | trained on |
|---|---|---|
| `pirates-orlando-men` | `tools/scorer_loco/scorer_daytona.json` | Daytona's corpus |
| `pirates-daytona` | `tools/scorer_loco/scorer_orlando.json` | Orlando's corpus |
| `pirates-women` | `pickleball_analysis/events/scorer_model.json` | Orlando + Daytona |

## Rebuild the models (repo root; RUN_ROOT = the round-9 candidate tables, e.g. the builder's `runs/m3r9/final`)
```
python tools/train_contact_scorer.py RUN_ROOT --train pirates-daytona --eval pirates-orlando-men --transitions round10 --out tools/scorer_loco/scorer_daytona.json --log tools/scorer_loco/train_daytona.log
python tools/train_contact_scorer.py RUN_ROOT --train pirates-orlando-men --eval pirates-daytona --transitions round10 --out tools/scorer_loco/scorer_orlando.json --log tools/scorer_loco/train_orlando.log
python tools/train_contact_scorer.py RUN_ROOT --train pirates-orlando-men pirates-daytona --eval pirates-women --transitions round10 --out pickleball_analysis/events/scorer_model.json --log tools/scorer_loco/train_orlando_daytona.log
```
Seed 20261121 (default). Since M4 round 1 each file also holds the rally decoder's transition constants (`transitions`:
miss, start, end in log-odds, and the in-play prior correction), the configuration values its features and the decoder
read (`config`; a model is refused under another configuration), and the maximum-likelihood fit of those constants on
the training clips' corpus (`transitions_fit`: the fitted values, log-likelihood, label noise). `--transitions round10`
keeps round 10's constants in use (start = the log-odds of `hits.min_contact_conf`, miss = end = half of it, prior 0):
on this corpus the fit drives the unexplained-end cost to its bound 0, lowers the start cost and trades dead time for
retention
(docs/M4_ROUND1_EVIDENCE.md, CURRENT Question 33). Without the flag the fitted constants are used. QC re-judgements key
builder items by id (Question 30 b). The committed files and logs were written to a staging folder
(`runs/m4r1/models/final/`, named in the logs) and copied here unchanged. Each model records the sha256 (16 hex) of what it read from the training clips (`inputs`: the
used columns of `contacts.parquet`, `players.parquet` and `ball.parquet` as CSV, and the detections file) and of its
corpus table (`corpus_sha`); with the same inputs and numpy the file is the same (checked on Windows; QC checks on L).
The tool chooses nothing on the `--eval` clip, which is only reported in the log. The builder did look at LOCO
decodes of the variants before shipping (docs/M3_ROUND10_EVIDENCE.md, "Iterations").

## Run a clip leave-one-clip-out
```
printf 'scorer:\n  model: <absolute path of the model above>\n' > scorer.yaml
pba reanalyze RUN --config scorer.yaml --points qc/fixtures/pub/<clip>_points.json [--roster qc/fixtures/pub/<clip>_roster.json]
```
`python tools/dev_eval.py LOCO_ROOT` (one directory per clip, each run with its own model) gives the LOCO dev set.
