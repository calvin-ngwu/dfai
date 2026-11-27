---
name: da-merge
description: "Rebase parallel workspaces and detect incompatible architecture changes."
---
# DataForge Semantic Merge

Read `dataforgeai/docs/LIFECYCLE_GUIDE.md`, `LIFECYCLE_LLD.md` and `CONTRACT.md`.

Use workspace rebase with exact expected head and latest approved revision. Save or export dirty candidates first. Resolve conflicts through human design review; do not suppress diagnostics. Require fresh approval and CAS promotion. Integrate with protected Git PRs and run registry verify; local lock is not distributed concurrency control.


## V5 shared execution
Read AGENTS.md and dataforgeai/docs/INTELLIGENCE_GUIDE.md. Use the active workflow and selected workspace. Native subagent delegation is optional. Do not approve or promote.
