# Contact scorer — leave-one-clip-out models (M3 round 10, DECISIONS D23; M4 rounds 1 and 2 A)

The product ships `pickleball_analysis/events/scorer_model.json`, trained on Orlando + Daytona (women is never trained on).
Every gate number on a roster clip comes from the model trained on the *other* clip:

| run | model | trained on |
|---|---|---|
| `pirates-orlando-men` | `tools/scorer_loco/scorer_daytona.json` | Daytona's corpus |
| `pirates-daytona` | `tools/scorer_loco/scorer_orlando.json` | Orlando's corpus |
| `pirates-women` | `pickleball_analysis/events/scorer_model.json` | Orlando + Daytona |

## Rebuild the models (repo root; RUN_ROOT = the round-9 candidate tables, e.g. the builder's `runs/m3r9/final`)
Since M4 round 2 the simulator is a second domain (Answer 33): first write its corpus (eight scenarios of seven QC
generators at seeds >= 1000, listed in `tools/sim_corpus.py` and in each model's `sim_domain`), then train with `--sim-root`:
```
python tools/sim_corpus.py SIM_ROOT
python tools/train_contact_scorer.py RUN_ROOT --train pirates-daytona --eval pirates-orlando-men --sim-root SIM_ROOT --transitions round10 --out tools/scorer_loco/scorer_daytona.json --log tools/scorer_loco/train_daytona.log
python tools/train_contact_scorer.py RUN_ROOT --train pirates-orlando-men --eval pirates-daytona --sim-root SIM_ROOT --transitions round10 --out tools/scorer_loco/scorer_orlando.json --log tools/scorer_loco/train_orlando.log
python tools/train_contact_scorer.py RUN_ROOT --train pirates-orlando-men pirates-daytona --eval pirates-women --sim-root SIM_ROOT --transitions round10 --out pickleball_analysis/events/scorer_model.json --log tools/scorer_loco/train_orlando_daytona.log
```
Both LOCO models hold the whole simulator domain; women is never trained on. Simulator rows weigh as much in total as
the D-PUB rows; each boosted head starts each domain from its own base log-odds in training only and keeps D-PUB's
(`base`; the simulator's is recorded as `domain_base`), so the product has one model and no domain input. The
transition fit gives the simulator its own prior and label noise (fit only).
Seed 20261121 (default). Since M4 round 1 each file also holds the rally decoder's transition constants (`transitions`:
miss, start, end and, from M5 round 3, serve_fault (a serve's own end) in log-odds, and the in-play prior correction), the configuration values its features and the decoder
read (`config`; a model is refused under another configuration), and the maximum-likelihood fit of those constants on
the training clips' corpus (`transitions_fit`: the fitted values, log-likelihood, label noise). `--transitions round10`
keeps round 10's constants in use (start = the log-odds of `hits.min_contact_conf`, miss = end = half of it, prior 0):
on this corpus the fit drives the unexplained-end cost to its bound 0, lowers the start cost and trades dead time for
retention (docs/M4_ROUND1_EVIDENCE.md, CURRENT Question 33). With the simulator domain (round 2) it does the same: it
passes the dev-set guards but not `pub_score`'s Daytona gate (dead after .15 > .10; docs/M4_ROUND2_EVIDENCE.md), so
round 10's constants stay. Without the flag the fitted constants are used. QC re-judgements key
builder items by id (Question 30 b). The committed files and logs were written to a staging folder
(round 1: `runs/m4r1/models/final/`; round 2: `runs/m4r2/models/S3/`; M5 round 3: `runs/m5r3/models/F3/`, named in the
logs) and copied here unchanged. M5 round 3 re-ran the trainer on the same inputs: the heads are byte-identical, and
the serve-fault constant fitted alone is recorded (`transitions_fit.serve_fault`), not in use (Answer 48;
docs/M5_ROUND3_EVIDENCE.md). Each model records the sha256 (16 hex) of what it read from the training clips (`inputs`: the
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
