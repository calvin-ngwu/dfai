---
name: da-data-vault
description: "Data Vault 2.0 hubs, links, satellites, and history. Use for DataForge project tasks involving this specialty."
---
# DataForge Data Vault

Read `dataforgeai/docs/WORKFLOW.md` and `dataforgeai/docs/CONTRACT.md` from the repository root.

Identify stable business keys and scope; choose hubs, links, descriptive satellites, record source, load timestamp, hash key/hashdiff contract, null normalization, effectivity and multi-active cases. Define idempotent incremental loads and late-arriving behavior. Raw Vault preserves source assertions; Business Vault contains derived rules. Require dialect-specific tests and do not call snapshots historical.

Record evidence, decisions, unknowns and proposed changes in the canonical metadata and customer-approved project paths. Report validation actually executed.

## V4 lifecycle guard
When `dataforgeai/registry/state.json` exists, follow `LIFECYCLE_GUIDE.md` and `da-change`. Read the selected saved revision; edit only the requirement workspace candidate and proposed code. Do not write to `design/model.json` or registry files. Save via CLI with expected head. Build with `lifecycle-build` and serve with `--lifecycle`. Approval and promotion are separate human actions.


## V5 shared execution
Read AGENTS.md and dataforgeai/docs/INTELLIGENCE_GUIDE.md. Use the active workflow and selected workspace. Native subagent delegation is optional. Do not approve or promote.
