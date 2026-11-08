# Builder prompts

**From 2026-11-08 the builder is Codex and the plan is `BUILD_BRIEF.md`** (A→Z, branch `v2`). Start a Codex session in the repo root
(branch `v2` checked out) and paste the prompt kept at `docs/prompts/CODEX_PROMPT.md`. Codex reads `AGENTS.md` automatically.

The per-milestone prompts `M0.md`–`M7.md` and `M2_identity.md` are **background only** where they differ from `BUILD_BRIEF.md` / SPEC v2
(M2.md and M2_identity.md describe the retired automatic-identity design).

QC (Claude) then reviews branch `v2` per `docs/QC_PROTOCOL.md` and writes the verdict into `docs/CURRENT.md`; the next builder session
starts from the open findings there.
