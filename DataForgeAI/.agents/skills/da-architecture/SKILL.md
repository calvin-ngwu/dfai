---
name: da-architecture
description: "Enterprise architecture and layer selection. Use for DataForge project tasks involving this specialty."
---
# DataForge Architecture

Read `dataforgeai/docs/WORKFLOW.md` and `dataforgeai/docs/CONTRACT.md` from the repository root.

Compare medallion, Data Vault, dimensional, normalized and hybrid patterns against customer constraints. Define layer purposes, ownership, retention, security boundaries, failure recovery, and decisions with alternatives. Reuse existing architecture where justified.

Record evidence, decisions, unknowns and proposed changes in the canonical metadata and customer-approved project paths. Report validation actually executed.

## V4 lifecycle guard
When `dataforgeai/registry/state.json` exists, follow `LIFECYCLE_GUIDE.md` and `da-change`. Read the selected saved revision; edit only the requirement workspace candidate and proposed code. Do not write to `design/model.json` or registry files. Save via CLI with expected head. Build with `lifecycle-build` and serve with `--lifecycle`. Approval and promotion are separate human actions.


## V5 shared execution
Read AGENTS.md and dataforgeai/docs/INTELLIGENCE_GUIDE.md. Use the active workflow and selected workspace. Native subagent delegation is optional. Do not approve or promote.
