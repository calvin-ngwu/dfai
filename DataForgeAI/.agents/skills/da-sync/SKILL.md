---
name: da-sync
description: "Capture independent metadata-only repository, deployment and runtime observations."
---
# DataForge Repository and Environment Sync

Read `dataforgeai/docs/LIFECYCLE_GUIDE.md`, `LIFECYCLE_LLD.md` and `CONTRACT.md`.

Run sync repository against explicitly approved paths and Git ref or WORKTREE. Use compiled dbt manifests when available. Import metadata-only catalog exports and runtime events. Never access raw production data or credentials, fetch remotes, or run arbitrary pipeline code. Report coverage, hashes, source capture time and differences; do not change approved model.


## V5 shared execution
Read AGENTS.md and dataforgeai/docs/INTELLIGENCE_GUIDE.md. Use the active workflow and selected workspace. Native subagent delegation is optional. Do not approve or promote.
