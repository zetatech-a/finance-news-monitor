@AGENTS.md

## Claude Code only

- Detailed reference: `docs/ARCHITECTURE.md` (the former long CLAUDE.md content moved there unchanged).
- Scheduled, queue, and label runs never enter plan mode or wait for approval: follow `.claude/skills/issue-to-pr/SKILL.md` to the PR. This repository has no ruleset, so auto-merge stays off and the `gate-merge` workflow merges the PR once the gate passes (`AGENTS.md` `Autonomy`).
- gstack: when the gstack skills under `.claude/skills/` are available, use `/browse` for all web browsing and never use `mcp__claude-in-chrome__*` tools. Other gstack skills (`/review`, `/qa`, `/investigate`, `/codex`, `/cso`, `/retro`, …) describe themselves when invoked.
