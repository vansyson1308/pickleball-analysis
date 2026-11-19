---
name: handback
description: The builder's hand-back checklist for a round (tests, ruff, D-PUB numbers, evidence doc, Builder log, commit, push). Use when a round's hypothesis is implemented and measured, or when the owner asks to hand back.
---

# Hand-back (builder)

Stop and write in `docs/CURRENT.md › Questions` instead of handing back if a gate you must keep green fails and you cannot fix it
without changing a QC path — never edit `docs/ACCEPTANCE.md`, `docs/API_CONTRACT.md`, `docs/DECISIONS.md`, `tests/acceptance/**`, `qc/**`.

1. `ruff check . ; ruff format --check .`
2. Unit tests: `python -m pytest -q tests/unit` (minutes).
3. Acceptance, in parallel by file: `python -m pytest -q -n 6 --dist loadfile tests/acceptance` (pytest-xdist; the owner's PC has
   6 cores / 12 threads). If a test fails only under `-n`, rerun that file alone and report both. Report the wall time.
   Targeted gates while iterating: `python -m pytest -q tests/acceptance/test_m3.py -k "3_1b or 3_1"` and `tests/acceptance/test_m3_ball.py`.
4. D-PUB: skill `d-pub-measure` (final numbers from `pba reanalyze`, idle machine, three clips one after another).
5. `docs/M<N>_ROUND<k>_EVIDENCE.md`: the hypothesis; what changed (files, keys, lines: `python qc/probes/m3/keys.py`); before → after
   on the simulator (each AC test's numbers, not only PASS) and on D-PUB; retention on the dev audits; what is not verified.
6. `docs/CURRENT.md › Builder log`: ≤ 25 lines, numbers and a link to the evidence doc. Move the previous log to `docs/archive/`
   only if CURRENT asks for it (QC archives logs at the verdict).
7. Commits: one per part the round names, each with its numbers in the body; then `git push origin v2` (no tags). Report the hashes.
