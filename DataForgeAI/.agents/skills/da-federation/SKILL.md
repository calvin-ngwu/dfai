---
name: da-federation
description: "Federate approved design snapshots across data repositories and trace explicit cross-project dependency bridges."
---
# Repository federation
Read `dataforgeai/docs/ENTERPRISE_LLD.md`. Obtain explicit approval for metadata sharing; snapshots contain identifiers and schema types, not raw records, SQL or evidence documents. Run `snapshot --project-id ... --out ...` in each owner repository. Transfer only reviewed snapshot files into the receiving repository. Assign unique project IDs; never match datasets by name alone. Specify bridge source/target IDs, justification and exact column mappings in a manifest. Run `federate --manifest ...`; review evidence hashes, graph warnings and cycle failures. Keep imported snapshots distinct from runtime evidence. Inspect cross-project traces using group-by-repository and the generated federated model. Never clone, upload or connect to an external repository without authorization.


## V5 shared execution
Read AGENTS.md and dataforgeai/docs/INTELLIGENCE_GUIDE.md. Use the active workflow and selected workspace. Native subagent delegation is optional. Do not approve or promote.
