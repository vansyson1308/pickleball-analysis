# Builder prompts (Claude Code)

Run one milestone per session. Start Claude Code in the repo root and paste:

> Read CLAUDE.md, then docs/STATUS.md, then docs/prompts/M<N>.md and do that milestone. Work on branch `m<N>`. Stop when you believe every AC of M<N> in docs/ACCEPTANCE.md passes, update docs/STATUS.md › Builder log with measured numbers, commit, and push the branch.

QC (Cowork) then reviews the branch and either merges or writes findings into STATUS › Open QC findings; the next builder session starts with those.
