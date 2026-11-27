# V4 customer guide — database-free continuous delivery

## Before starting
Install or upgrade on a clean Git branch, review the Git diff. Keep original documentation in `input/` or existing repository folders. The optional Customer Input Starter ZIP is under the top-level kit's `starter/` directory; extract only after reviewing fictional placeholders. Keep secrets, patient records and private credentials out of the repository and AI context. Copilot is the generation layer; Python does not automatically generate arbitrary real customer models from documents. All V3 commands still work. V4 is opt-in.

Run all commands from the **customer repository root**; `python dataforgeai/toolkit/da.py` is abbreviated to `da` below (not an installed shell alias). Git and Python 3.10+ required. No database or new AI API credentials.

## Independent demo
```
python dataforgeai/toolkit/da.py lifecycle-demo
python dataforgeai/toolkit/da.py serve --lifecycle-demo
```
Open http://localhost:8765. Fictional claims baseline v1.0 has 21 datasets. Approved v1.1 adds a normalized region column, reporting view and two synthetic quality tests; REQ-043 is a concurrent proposed provider change rebased onto v1.1. Production export intentionally reports a missing column, changed type and missing provider table; other tables are unknown. The demo uses a temporary registry and writes only `generated/lifecycle-demo/`, not customer registry/workspaces.

## 1. Establish approved baseline
Generate/reverse-engineer an initial full model in a customer-approved staging path using V3 agents and `validate --model ...`. Review evidence and semantics. A human explicitly initializes the registry:
```
python dataforgeai/toolkit/da.py registry init --model dataforgeai/design/model.json --version v1.0 --reviewer "Architecture reviewer"
python dataforgeai/toolkit/da.py registry status
```
The command records a human-supplied reviewer label, not SSO authentication. `registry/state.json` contains immutable revision references and the latest approved pointer. The old model remains untouched. Copy the full revision hash from status for CAS commands below; placeholders in uppercase must be replaced, not executed literally.

## 2. Start a scoped requirement from any historical baseline
```
python dataforgeai/toolkit/da.py workspace create --id REQ-042 --base latest-approved --requirement "BR-042 Normalize patient region" --allow-dataset dim_patient --allow-dataset sat_patient --allow-dataset hub_patient --allow-dataset report_patient_region --allow-new --allow-breaking --allow-global
```
Use only flags necessary and reviewed. The example allows new objects, SQL changes and global test additions; it does not permit table or column deletion. Specify `--allow-layer gold` only if the whole layer is intentionally in scope. Edge changes count against both endpoints. Candidate and requirements live in `workspaces/REQ-042/`; draft SQL/ETL/tests in `proposed/`. Global metadata includes decisions, evidence, conceptual/logical models and tests. Unrelated dataset changes fail validation. Use `--base v1.0` or an exact revision hash to branch from history; a branch from an old base must be rebased to latest approved before promotion.

Prompt Copilot: “Use da-delivery, da-change and relevant modeling skills. Read the registry, workspace requirements and evidence. Load REQ-042's candidate and keep logical identifiers stable. Generate only scoped changes and proposed code. Record requirement_ids, actual lineage, assumptions and test references. Do not write design/model.json or registry files. Validate, save with the exact expected head, compare to base and publish Studio. Do not approve or promote.”

## 3. Stage, validate and save
Edit the workspace `candidate.json` or stage a patch on a clean saved candidate:
```
python dataforgeai/toolkit/da.py workspace patch --id REQ-042 --expected-head BASE_HASH --patch dataforgeai/workspaces/REQ-042/patch.json
```
Patch contract: `upsert_tables` full dataset objects; `remove_tables` IDs; `replace_incoming` map of target dataset ID to `table_edges` and/or `column_edges` arrays; `globals` map of explicit root properties (not protected core tables/edges/status). Patch is validated and scoped before staging; it does not save a revision. Dataset inputs and edges must agree; removing a dataset requires removing references to it. Full model edits remain supported.
```
python dataforgeai/toolkit/da.py validate --model dataforgeai/workspaces/REQ-042/candidate.json
python dataforgeai/toolkit/da.py revision create --workspace REQ-042 --expected-head BASE_HASH --message "Normalize region and add reporting contract"
python dataforgeai/toolkit/da.py compare --base v1.0 --target REQ-042:latest
python dataforgeai/toolkit/da.py lifecycle-build
python dataforgeai/toolkit/da.py serve --lifecycle
```
Live Studio loads selected historical models on demand from allowlisted localhost revision files. Use History, Requirements, Changes and Synchronization tabs. Compare overlays added/modified tables and inline columns; removed objects appear in Changes and can be inspected by switching to base. Code/lineage/quality tests are review artifacts; model comparison does not execute production SQL.

## 4. Human review and promotion
Review scoped Git diff, candidate SQL, real platform tests, breaking changes and evidence. Approval only by authorized human, exact saved revision. Ensure candidate equals saved head and referenced files are unchanged.
```
python dataforgeai/toolkit/da.py revision approve --revision NEW_HASH --reviewer "Architecture reviewer"
python dataforgeai/toolkit/da.py baseline promote --workspace REQ-042 --version v1.1 --expected-base BASE_HASH --expected-head NEW_HASH
python dataforgeai/toolkit/da.py registry verify
```
Promotion changes approved architecture pointer only, not native code or databases. Use existing Git review/deployment procedures for code. A stale base requires rebase; a changed workspace head needs fresh approval.

## 5. Concurrent work and restore
```
python dataforgeai/toolkit/da.py workspace rebase --id REQ-043 --base latest-approved --expected-head OLD_HEAD_HASH
python dataforgeai/toolkit/da.py workspace checkout --revision v1.0 --out dataforgeai/workspaces/historical-v1.json
```
Rebase refuses unsaved candidates and conflicts without changing state. Resolve conflicts by reviewing both models and creating an updated scoped candidate/workspace; no automatic conflict resolution. Restore old content into a new workspace based on latest-approved with explicit scope and breaking permissions, then:
```
python dataforgeai/toolkit/da.py workspace restore --id REQ-RESTORE --revision v1.0 --expected-head CURRENT_BASE_HASH
```
History remains intact; physical rollback requires separate migration design. Historical evidence references remain available in metadata; use Git to recover historical documents. External edits may invalidate current evidence checks.

## 6. Repository synchronization
```
python dataforgeai/toolkit/da.py sync repository --ref WORKTREE --sql-dir models --incremental
python dataforgeai/toolkit/da.py sync repository --ref HEAD --sql-dir models --incremental
python dataforgeai/toolkit/da.py sync repository --ref WORKTREE --sql-dir models --manifest target/manifest.json --incremental
```
WORKTREE captures current SQL bytes (including untracked files in approved directory); HEAD or an explicit Git ref captures committed SQL without checkout. File names must uniquely match canonical IDs; compiled dbt model names can override raw SQL. Unknown/ambiguous files reported; use V3 `extract-sql --sql-map` for explicit mappings. No fallback to generated snippets. Text differences are not semantic proof. No remote fetch or pull; user may run authorized Git fetch separately. Incremental extraction reuses matching file hash + model hash + path. Unknown objects require discovery/review before adding to design.

## 7. Environment and runtime synchronization
Offline metadata export example (schema names must map to logical dataset IDs; completeness applies to the declared scope only):
```json
{"captured_at":"2026-01-01T00:00:00Z","complete":true,"scope":["dim_patient"],"datasets":[{"id":"dim_patient","columns":[{"name":"patient_id","type":"TEXT"}]}]}
```
Save approved export to `dataforgeai/input/catalog-dev.json`.
```
python dataforgeai/toolkit/da.py sync environment --environment dev --metadata dataforgeai/input/catalog-dev.json
python dataforgeai/toolkit/da.py drift --design latest-approved --environment dev
python dataforgeai/toolkit/da.py sync runtime --events dataforgeai/input/events.jsonl --mapping dataforgeai/input/runtime-map.json
python dataforgeai/toolkit/da.py lifecycle-build
```
Recompare a prior observation against the latest approved revision without pretending to have refreshed the database. Missing only within explicitly complete scope; schema match does not prove logic. Runtime facets use V3 contract. No database connection needed; direct Azure/Fabric/Databricks/Snowflake catalog collection and live emitters are external adapters not implemented here.

## 8. Git, CI and operations
Commit immutable registry JSON and workspace proposals on a protected feature branch, not generated Studio HTML or raw events containing sensitive data. Resolve Git state conflicts via semantic review; never simply choose one side of state.json and discard the other. Run `registry verify`, relevant tests and repository CI before merging. The sample `CI_EXAMPLE.md` is opt-in. Keep Git branch/revision and evidence hash provenance; HEAD may have dirty worktree changes. Local registry writer lock is single-machine; if interrupted, inspect `write.lock` and remove only when no process is active. Do not edit objects/revisions manually. Git is the recovery layer. Studio read-only; rebuild after changes, refresh browser. Stop localhost with Ctrl+C. Use `--port 8766` to avoid port conflicts. No app database.

## Optional Git tracking and freshness
```bash
python dataforgeai/toolkit/da.py sync git
python dataforgeai/toolkit/da.py sync status --max-age-hours 24
# Only after explicitly authorizing the remote and branch:
python dataforgeai/toolkit/da.py sync git --remote origin --branch main --fetch
```
The first command uses local tracking references (which may be stale); the explicit fetch updates only the requested remote-tracking reference, without pull, merge, checkout or changing approved architecture.
