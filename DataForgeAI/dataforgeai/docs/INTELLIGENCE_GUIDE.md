# V5 user guide — one skill library, any compatible assistant

## Install and verify
This complete V5 package includes the V4 engine and the migrated shared V5 intelligence library. No preceding release is required for a new installation. From the extracted package run `python install.py /path/to/customer-repo --dry-run` and then `python install.py /path/to/customer-repo`. Alternatively, copy `AGENTS.md`, `.agents/` and `dataforgeai/` into a repository with no existing DataForge installation; merge existing AGENTS.md instructions manually. The installer refuses conflicting files rather than overwriting them.

From the customer repository root:

```bash
python dataforgeai/toolkit/v5.py doctor
python dataforgeai/toolkit/v5.py tools
```

For an existing V4 installation, use the archived V5 upgrade kit in `upgrade_support/` rather than blindly copying the full project. Follow its migration instructions and review the Git diff. Existing registry/model/code remain untouched. No preceding installation is needed for a fresh repository. For full V4/V5 verification see `dataforgeai/tests/VALIDATION_REPORT_V5_COMPLETE.txt`. A successful doctor confirms structural and interface compatibility, not actual client interoperability.

## Shared prompt for any assistant
> Act as DataForge Lead. Read AGENTS.md and the portable role/workflow library. Inspect the selected project evidence, choose the right workflow and use the shared CLI or MCP tools. Start a scoped requirement workspace from the selected baseline, then persist each stage and its evidence. Do not invent facts, overwrite approved architecture, approve, promote or deploy. Resume an existing run using workflow_handover. Use sequential specialist execution if subagents are unavailable.

## Optional MCP connection
No client-specific agent definitions are necessary. CLI works even if MCP discovery or the protocol version is unsupported. The local server implements legacy MCP 2025-03-26, 2025-06-18 and 2025-11-25 stdio; it does not implement the newer 2026-07-28 stateless lifecycle. Actual Codex/Copilot versions and organizational policy may differ. Use a trusted local repository and review the client permissions. Start with read-only discovery. Configure your client's local stdio server with command `python` and arguments `[/absolute/path/to/repo/dataforgeai/toolkit/mcp_server.py]`. Set `python` to the actual interpreter if needed. For example, in VS Code editor-managed `.vscode/mcp.json` (merge only, don't replace existing settings):

```json
{"servers":{"dataforge":{"type":"stdio","command":"python","args":["${workspaceFolder}/dataforgeai/toolkit/mcp_server.py"]}}}
```

In Codex configuration, a stdio server entry can use an absolute path; follow the installed client's MCP setup and trust flow:

```toml
[mcp_servers.dataforge]
command = "python"
args = ["/absolute/path/to/repo/dataforgeai/toolkit/mcp_server.py"]
```

For scoped mutation explicitly add `--allow-workspace-writes` to the server arguments and restart the server. Never enable writes in a read-only review session. This only enables the allowlisted tools, not approvals, production changes, remote fetch or arbitrary command execution. Native shell permissions are independent. These configuration examples are not automatically installed and have not been tested in licensed clients. On compatible clients, `.agents/skills` is the single library; otherwise read the skill paths explicitly from AGENTS.md.

## Workflow example
Assuming an approved V4 registry already exists, use the existing V4 CLI or the new unified tools. All examples below use single-quoted JSON for POSIX shells; use `--stdin` to pass JSON portably (or MCP tool arguments) on Windows.

```bash
python dataforgeai/toolkit/v5.py call create_workspace --args '{"workspace":"REQ-042","base":"latest-approved","requirement":"Clarify patient region","datasets":["dim_patient"],"layers":[]}'
python dataforgeai/toolkit/v5.py call workflow_start --args '{"run_id":"RUN-042","workflow":"incremental","requirement":"Clarify patient region","workspace":"REQ-042"}'
python dataforgeai/toolkit/v5.py call workflow_handover --args '{"run_id":"RUN-042"}'
```

Review next role and skills. Create a real discovery report inside `dataforgeai/intelligence/runs/RUN-042/` or the workspace. For example, after completing discovery:

```bash
python dataforgeai/toolkit/v5.py call workflow_advance --args '{"run_id":"RUN-042","expected_sequence":0,"stage":"discovery","notes":"Evidence reviewed; list unresolved questions","artifacts":["dataforgeai/intelligence/runs/RUN-042/discovery.md"],"provider":"copilot"}'
```

Use the returned sequence and stage for each subsequent call. A different assistant reads `workflow_handover` and continues with the same candidate. Report paths are required for manual stages and must remain stable; rewind if they change. AI-generated artifacts are proposals, not proof that human review or actual tests passed. Scope is set by V4 workspace flags: new datasets/global changes/potentially breaking changes require explicit permission. No delete flags are exposed through MCP. Use a single editor/run per workspace; compare/rebase in V4, then explicitly `workflow_rebind` if the workspace head changed. Use `workflow_block`, `workflow_resume` and `workflow_rewind` with the exact sequence to document decisions. A save and workflow-state update are not one distributed transaction: inspect V4 head and rebind on interrupted save.

The validation stage invokes V4 structural and scope checks. Save uses exact V4 head and candidate/file hashes. Publish invokes `lifecycle-build`. No approval or promotion is part of the workflow. Launch the existing Studio server separately:

```bash
python dataforgeai/toolkit/da.py serve --lifecycle
```

Open http://localhost:8765. Existing V4 Studio displays revision history and lineage; workflow progress/handover is available through CLI/MCP, not a new Studio panel. Greenfield workflow uses a candidate in the run directory, validates and invokes V4 `build --model`; serve using ordinary `da.py serve`. Human review and `registry init` remain separate. Impact analysis uses a saved revision and records report artifacts without saving architecture changes. Modernization and reverse engineering add a discovery stage but remain scoped workspace proposals. AI execution is not automatic.

## Optional portable distribution
```bash
python dataforgeai/toolkit/v5.py plugin-export --out dataforgeai/generated/dataforge-plugin
```

The export contains a generated copy of the shared skills, Agent Plugins 1.0 manifests and a read-only local stdio bridge. It requires an installed V5 repository and `DATAFORGE_REPO_ROOT` supplied to the client's subprocess environment. Review skills for private custom content before distributing, and avoid duplicate skill discovery. Client loading is not tested; plugin exports are not a second maintained library. No registry, workspace, input documents or production data are included by the exporter. Re-export after shared skill updates.
