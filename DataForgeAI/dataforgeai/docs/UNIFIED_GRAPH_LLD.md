# DataForge AI V2 — Unified graph low-level design

**Status:** implemented reference design · repository-native · local-only

## 1. Objectives and scope
A single interactive directed graph must support enterprise architecture, dataset dependency exploration and individual column lineage without navigating away. Preserve architectural grouping, including dependencies within the same layer. Source material and SQL stay in the customer's repository; GitHub Copilot produces canonical metadata, the deterministic viewer consumes it. No database connection or AI call from the viewer. V2 keeps the existing JSON contract; no new model schema required.

### Functional requirements and acceptance
- FR1: initially render all datasets grouped into ordered architecture layers, with directed table dependency arrows; a dependency must always advance horizontally, including within a group.
- FR2: select a table header to highlight upstream and downstream dependencies and fade unrelated datasets. Table selection must not navigate to another screen.
- FR3: expand a table using its plus/minus control or inspector; display named typed columns inside the same table card. Expanded state is independent of selection.
- FR4: select a column row, or search a qualified column ID; traverse declared column edges, reveal relevant rows automatically, and connect to exact row ports. Never infer column dependencies from table edges or ER relationships.
- FR5: distinguish value derivation from join/filter/grouping control influence; allow disabling control edges before traversal, not just hiding their strokes.
- FR6: select upstream, downstream, both, and 1/2/3/all hops. Show full table context or hide table edges while in a column trace. Trace-only mode removes unrelated datasets from projection; overview returns to all tables.
- FR7: preserve zoom, scroll and the selected anchor where practical on changes; explicit search centers a node; fit, pan, zoom, enlarged canvas and minimap navigation are available. Keep the same graph canvas across exploration.
- FR8: inspector displays selected identity, layer, type/description, counts, direct edges and transformation expression; parent-table navigation and related-node links are available. Physical FK relationships remain a separately labeled reference table, not lineage.
- FR9: no customer files modified by the viewer. Rebuild on metadata change and refresh. Export original model JSON/SQL remains available.
- FR10: fresh install uses dataforgeai (no dot); migration preserves IDs, customer input/design content and evidence bytes when unchanged, updates managed paths, rejects conflicts and retains the legacy folder until user review.

## 2. Runtime architecture and files
```mermaid
flowchart LR
    A[Source dictionaries / ERDs / code] --> B[Copilot lead and specialist skills]
    B --> C[dataforgeai/design/model.json]
    C --> D[da.py validate]
    D --> E[da.py build]
    E --> F[generated/site/index.html]
    F --> G[Loopback HTTP server or offline HTML]
    G --> H[Unified graph state]
    H --> I[Graph projection and traversal]
    I --> J[DAG layout and row ports]
    J --> K[SVG canvas and inspector]
```
`toolkit/da.py` validates, calculates revision hash, embeds model/validation/optional synthetic checks/SQL as escaped application/json, writes HTML and report atomically per file, and serves fixed paths. `toolkit/viewer.html` is self-contained HTML/CSS/JS. No npm, CDN, browser storage or network fetch. `sample_engine.py` is fictional sample compiler only. `install.py` handles fresh install; `migrate.py` handles V1/V1.1. Agents and skills retain da-* identifiers; agent display names use DataForge. `tests/test_toolkit.py` covers structural checks; optional `tests/browser_graph.py` is a developer-only Playwright test.

## 3. Contract and identity
See CONTRACT.md. Stable table ID is `table.id`; column ID is `${table.id}.${column.name}`; both are independent of display text. `layers` is an ordered list of group IDs. Each table has id, layer, description, inputs, sql, columns. Column has name, type, expression, optional origin/evidence. `table_edges` are `{source,target}`; `column_edges` are `{source,target,kind,expression}` with kind VALUE/CONTROL. All edges point upstream to downstream. Several distinct expressions may have the same endpoints; retain distinct metadata edges. `relationships` is separate from derivation. Validator requires all references exist, table edges equal declared inputs, column edges map to an existing table edge, no table cycles, existing evidence and artifact paths. Missing value lineage must warn unless origin is explicit. Reverse-layer dependency produces warning. Current contract rejects self-table column derivations because column edges require an inter-table dependency; intra-table expression dependencies would need a separate future contract extension. Same-layer inter-table lineage is supported.

Example:
```json
{"source":"hub_patient.hk","target":"sat_patient.hk","kind":"VALUE","expression":"h.hk"}
```
Data is design-time declared lineage, not evidence of execution or automatically parsed SQL completeness. A CONTROL edge should mean influence over a row/value's availability, not a copied value.

## 4. UI state and event contracts
`unifiedState = {grouped,focus,level,scope,depth,control,showTable,traceOnly,expanded,zoom,scroll}`. focus null => overview; focus dataset => table trace; focus qualified column => column trace. `expanded` is a Set of manually expanded table IDs. Auto-revealed rows are derived per draw and not persisted as manual expansion. `scope` is both/upstream/downstream; depth all/1/2/3; `control` true by default. State is in memory for this session; reload resets. Navigating from catalog to graph selects a column. Other tabs remain for catalog, SQL/tests, evidence, not separate lineage screens.

| Event | State mutation | Rendering effect |
|---|---|---|
| Select table header | focus table, level table | table BFS highlight; keep manual expansions |
| Expand/collapse | toggle table in expanded Set | recalculate node height/ports; active trace rows stay revealed |
| Select column | focus qualified ID, level column | column BFS; reveal endpoint rows; exact row arrows |
| Search | choose exact or first substring match | select and center; unknown displays message |
| Direction/depth/control | update filter | recompute reachability and rows |
| Table context | toggle showTable | hide table edges in column trace only |
| Trace only | toggle projection | keep active table set, rerank visible subgraph and fit |
| Architecture overview | clear focus, expansions, traceOnly | restore full graph and fit |
| Group layers | toggle grouped | recompute DAG bands or global ranks |
| Zoom/pan | update camera | no metadata change |

## 5. Projection and traversal
Build table map and column map once on entering unified view. Build adjacency in `walkGraph(edges,start,up,depth)`: reverse index for upstream, forward for downstream; iterative BFS with visited set and queue of (node, hop). Collect actual traversed edge objects and seen IDs. Filter CONTROL edges before BFS if disabled; direction not selected yields singleton focus and no hits. Complexity O(V+E) per traversal including index creation. In column mode map traced columns to parent datasets. For each table show union of manually expanded columns and automatically revealed traced rows, preserving declared order. Full-context projection includes all tables; trace-only includes focus/visited parent datasets. Table context edges filtered to visible endpoints; exact traced column edges projected onto parent table vertices for routing but retain sourceCol/targetCol and original edge identity. No fabricated table or column links; table edges shown in column mode are context, not claimed derivation.

## 6. Layout algorithm
`layoutDAG(nodes,edges,layers,grouped)` uses Kahn topological ordering. It supports parallel routing edges without inventing dependencies. If group order is compatible, assign each layer a contiguous rank interval, and each node rank >= predecessor rank+1. Independent nodes share rank. If reverse-layer edges exist, fall back to ungrouped longest-path ranking and display a warning. This avoids backward arrows or deceptive group placement. For each long edge insert dummy vertices for intermediate ranks. Barycentric forward/back sweeps reduce crossings; retain best crossing score using Fenwick inversion counts between adjacent ranks. Rank x = LEFT + rank*(W+GAP); W=246, GAP=96, LEFT=25, TOP=76; node height = 48 + 26*n + (n?8:0); dummy slot 18; real slot height+32. Vertically center each rank in the largest column body. Layer band spans its rank interval. Reserve dummy slots so paths can pass through intermediate ranks without crossing table cards. Layout cost is proportional to vertices + edges + virtual vertices, with sorting/crossing sweeps overhead. Very long/dense graphs can expand significantly; no production scale SLA.

## 7. Ports and rendering
Header table edges use distributed ports on left/right at header height. Column port y = cardTop + 48 + rowIndex*26 + 13. Source x = right border; target x = left border. Every traced endpoint is auto-revealed so missing-row fallback is defensive only. Use cubic Bézier across adjacent rank gaps, horizontal segment across virtual lanes; markers orient from upstream to downstream. Draw layer bands, edge layer, then node layer. Upstream #2469be, downstream #087f70, neutral #93a4b8, control #a46c22 dashed. Selected row has blue fill and outline; irrelevant nodes faded or removed via trace-only mode. Table/column edges have DOM data-kind/source/target for browser tests. SVG title contains original qualified ID/expression. Use DOM textContent/setAttribute instead of interpolating untrusted HTML. Interactive SVG groups support Enter/Space and accessible labels. Minimap maps scaled table geometry to a 220x92 overview and shows current viewport. Camera records selected anchor in screen pixels before relayout, adjusts scroll after relayout, clamps via browser; topology projection changes may change rank and crossing order; exact stable node positions are not guaranteed.

## 8. Security and operation
- Loopback 127.0.0.1 only; fixed Host allowlist and GET paths; no server write/deploy endpoint; no database access.
- Metadata HTML includes potentially confidential SQL and documentation references. Keep generated directory ignored by Git, do not distribute customer output without permission. Copilot context handling is subject to enterprise policy.
- JSON embedded with `<`, `>`, `&` escaped; CSP disallows external scripts/connects; local offline file can be opened independently. Viewer export downloads original design and review snippets only. Review-only status is prominent.
- Build failure leaves previous generated page available; inspect command result and revision before relying on it. Refresh manually. No auth/multi-user or live execution lineage.
- Migration preflights paths, conflicts, symlinks; copies old folder with customer content except generated caches, replaces known managed files and updates old path prefixes in canonical JSON, updates marked Copilot instructions. Old directory is retained for rollback; GitHub writes after copy are not an atomic transaction; use a clean Git branch. Review and remove old folder explicitly after successful validation. If evidence referred to a managed file whose bytes changed, validator will flag stale hash; review evidence before updating it. Other customer references outside model JSON are not globally rewritten.

## 9. Test strategy and release gates
Python structural tests: fixture count and 13 synthetic SQL checks, hub-to-satellite actual value dependencies, transitive traversal, invalid references, cycles, inputs mismatch, stale hash, path escape and custom layers. Browser test: full graph, horizontal rank order, table header focus, manual expand, actual column click, automatic reveal, exact port geometry, sampled path vs unrelated card intersections, control/table context toggles, direction/hops, trace-only, reset, grouping, catalog, no page errors. Installer/migration smoke: clean install, no active old folder, V1.1 migration preserves model/evidence, new model path validates, conflict refusal, dry-run. Optional browser test uses Playwright and Chromium only for development, not runtime. Production rollout additionally requires real enterprise Copilot discovery, cross-browser/assistive technology testing, large graph load tests, and semantic lineage verification from parser/platform integration.

## 10. Future scale design (not implemented)
At hundreds/thousands of nodes, introduce web worker for layout/BFS, React Flow or Canvas/WebGL renderer, ELK layered compound layout, viewport virtualization, group collapse/aggregate edges with provenance, persistent per-revision camera, incremental layout, graph chunking and edge bundling. Define performance budgets using representative customer fixtures (e.g., 500 datasets/10k columns), measure p95 selection-to-render latency/memory and optimize before promising SLA. Add SQL parser adapters and dbt manifest integration, label lineage provenance and uncertainty, support runtime evidence separately. Add visual FK toggle with distinct edge semantics if requested. No backend or schema change needed for first renderer replacement.
