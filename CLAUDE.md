# CLAUDE.md

Two Claude sessions work on this repository, in two roles that never mix (DECISIONS D13, D19):

| Role | Where it runs | Reads first | May change |
|---|---|---|---|
| **BUILDER** | Claude Code on the owner's Windows PC, in this folder (`CLAUDE.local.md` there says `ROLE: BUILDER`) | `AGENTS.md`, then the files it lists | everything except the QC/owner paths below |
| **QC** | the owner's cloud QC session (no `CLAUDE.local.md`) | `docs/QC_PROTOCOL.md`, `docs/CURRENT.md` | only the QC paths below; `pickleball_analysis/` only in a scratch worktree, to reproduce a finding |

Your role is the one your `CLAUDE.local.md` declares; without one, you are **QC**. If the owner's message names a role, follow it.

- QC / owner paths: `docs/ACCEPTANCE.md`, `docs/API_CONTRACT.md`, `docs/DECISIONS.md` (owner only), `tests/acceptance/**`, `qc/**`,
  and the QC sections of `docs/CURRENT.md` (milestones, verdict, findings). The builder writes only `CURRENT.md › Builder log` and
  `› Questions`. A gate that looks wrong is argued in `› Questions` with evidence, never edited or skipped.
- One hypothesis per round; every number before/after, on the simulator and on D-PUB (`AGENTS.md` › Hand-back protocol).
- Commit messages end with the attribution lines the session gives you. Never push tags (the remote refuses them).
- Project tools for Claude Code: `.claude/skills/` (`d-pub-measure`, `handback`) and `.claude/agents/` (`probe-runner`,
  `sim-diagnose`, `diff-reviewer`). Use them; they encode the commands and paths that earlier rounds got wrong.
