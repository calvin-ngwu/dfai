---
name: da-lineage
description: "Table and column lineage and impact analysis. Use for DataForge project tasks involving this specialty."
---
# DataForge Lineage

Read `dataforgeai/docs/WORKFLOW.md` and `dataforgeai/docs/CONTRACT.md` from the repository root.

Derive upstream-to-downstream edges from actual transformations, including value inputs and control dependencies for joins/filters/windows/grouping. Expand stars only from documented schemas. Include same-layer edges. Flag opaque UDFs, dynamic SQL, unresolved aliases and missing mappings; do not assert completeness. Run validate and trace.

Record evidence, decisions, unknowns and proposed changes in the canonical metadata and customer-approved project paths. Report validation actually executed.

## V3 independent audit
Use `python dataforgeai/toolkit/da.py extract-sql --sql-dir models` (replace with the actual approved SQL directory), or `--sql-map dataforgeai/input/sql-map.json` for explicit dataset-to-file mapping. Read the generated report and explain `not_declared`, `not_extracted`, and source diagnostics. Never automatically replace reviewed metadata with extracted candidates. Build with `--audit` or the same SQL source options. For cross-repository and runtime investigations read the `da-federation` and `da-runtime` skills. Distinguish design, extraction and observation in every conclusion.

## V4 lifecycle guard
When `dataforgeai/registry/state.json` exists, follow `LIFECYCLE_GUIDE.md` and `da-change`. Read the selected saved revision; edit only the requirement workspace candidate and proposed code. Do not write to `design/model.json` or registry files. Save via CLI with expected head. Build with `lifecycle-build` and serve with `--lifecycle`. Approval and promotion are separate human actions.


## V5 shared execution
Read AGENTS.md and dataforgeai/docs/INTELLIGENCE_GUIDE.md. Use the active workflow and selected workspace. Native subagent delegation is optional. Do not approve or promote.
