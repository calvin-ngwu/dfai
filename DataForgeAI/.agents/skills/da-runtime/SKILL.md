---
name: da-runtime
description: "Import and review OpenLineage run observations without connecting to customer data platforms."
---
# Runtime lineage
Read `dataforgeai/docs/ENTERPRISE_LLD.md`. Use customer-approved exported JSON or JSONL events and a namespace/name-to-dataset mapping. Run `runtime --events ... --mapping ...` and review diagnostics. Build with `--runtime-report dataforgeai/generated/runtime.json`. Completed-job input/output association does not prove column value derivation; require columnLineage facets for columns. Unknown transformation semantics remain UNKNOWN. Do not infer missing execution from missing events. Compare declared and observed graphs separately; cycles remain visible in runtime evidence and are not inserted into a DAG. Do not send data or deploy emitters without permission.


## V5 shared execution
Read AGENTS.md and dataforgeai/docs/INTELLIGENCE_GUIDE.md. Use the active workflow and selected workspace. Native subagent delegation is optional. Do not approve or promote.
