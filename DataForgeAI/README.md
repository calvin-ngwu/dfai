# DataForge AI V5 — complete repository-native project

One shared skill library, 16 portable specialist roles, five workflows, 25 CLI/MCP tools, and the complete V4 architecture lifecycle, lineage and Studio engine. Python 3.10+ and Git; no application database or cloud hosting required. An AI assistant subscription/authorization is separate.

## Quick start (new DataForge installation)
Extract this archive. Copy `AGENTS.md`, the hidden `.agents/` directory, and `dataforgeai/` into your repository root. If existing files overlap, use the safer installer instead (merges customer AGENTS.md and refuses other conflicts):

```bash
python install.py /path/to/customer-repo --dry-run
python install.py /path/to/customer-repo
```

From your repository root, or from this extracted project directory for a standalone demo:

```bash
python dataforgeai/toolkit/v5.py doctor
python dataforgeai/toolkit/da.py lifecycle-demo
python dataforgeai/toolkit/da.py serve --lifecycle-demo
```

Open http://localhost:8765. Demo metadata is fictional and isolated from real registry/workspaces. Open the repository with your chosen AI assistant, ask it to read AGENTS.md and follow the DataForge delivery workflow. For existing projects, see `dataforgeai/docs/INTELLIGENCE_GUIDE.md` and `LIFECYCLE_GUIDE.md`. The CLI is the portable fallback; MCP is optional and defaults to read-only. Do not self-approve AI designs or deploy without authorization.

## Already have V4 installed?
Do not overwrite it with this fresh tree. Extract the optional original V5 migration kit from `upgrade_support/` and run its `install_v5.py` against your existing V4 repository on a clean Git branch. It migrates customer-specific skills and preserves registry history. For existing V5 installations, compare changes on a Git branch. No old release is needed for a new installation.

## Docs and validation
- `dataforgeai/docs/INTELLIGENCE_GUIDE.md`: provider-independent usage
- `dataforgeai/docs/INTELLIGENCE_LLD.md`: V5 technical design (original overlay design retained)
- `dataforgeai/docs/LIFECYCLE_LLD.md`: V4 registry design
- `dataforgeai/tests/VALIDATION_REPORT_V5_COMPLETE.txt`: integrated validation and limits
- `starter/`: optional documentation templates (fictional examples)

DataForge's primary skills and roles exist only in `.agents/skills/` and `dataforgeai/intelligence/agents/`. The archived upgrade ZIP is only for migrating a previous installation; do not add it to agent discovery paths. Real Copilot/Codex and newer MCP protocol interoperability remain untested. See validation report.
