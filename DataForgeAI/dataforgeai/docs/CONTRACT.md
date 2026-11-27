# Canonical metadata contract v1
Write `dataforgeai/design/model.json` as UTF-8 JSON. Use stable unique IDs independent of physical schema and names. Dataset IDs and column IDs match `[A-Za-z_][A-Za-z0-9_-]*`; physical fully qualified names may be separate attributes. A column reference is `dataset_id.column_id`. Layers are ordered display groups, not mandated architecture. All dependency edges are **upstream -> downstream**. No cycles in table dependency DAG; same-layer edges allowed. ER relationships do not imply transformation lineage. SQL is a review snippet in the declared dialect; not executed by the workbench. Code belongs in existing native repository folders or `dataforgeai/design/proposed/` until approved. Do not claim validated execution without tool output.

Required root fields (minimal source-only illustration, replace with real evidence):
```json
{
  "project":"Project name", "grain":"Business grain or per-dataset grain", "status":"PROPOSED", "architecture":"customer-selected pattern",
  "layers":["source"],
  "tables":[{"id":"source_order","layer":"source","description":"Documented source","inputs":[],"sql":"","evidence_ids":["E1"],"columns":[{"name":"order_id","type":"BIGINT","expression":"order_id","evidence_ids":["E1"]}]}],
  "table_edges":[],"column_edges":[],"relationships":[],
  "conceptual_model":{"entities":[],"relationships":[]},
  "logical_model":{"entities":[],"relationships":[]},
  "evidence":[{"id":"E1","document":"dataforgeai/input/README.md","locator":"example only; replace with actual source","status":"DECLARED"}],
  "assumptions":["Example only"],"tests":[],"decisions":[],"artifacts":[]
}
```
For a transformation, add a dataset with `inputs:["source_order"]`, and matching edge `{"source":"source_order","target":"stg_order"}`. A value edge is `{"source":"source_order.order_id","target":"stg_order.order_id","kind":"VALUE","expression":"order_id"}`. CONTROL edges document join, filter, grouping or ordering influence; do not confuse them with value contributors. If a value is constant, generated or unresolved, use column `origin: CONSTANT|GENERATED|UNKNOWN` and explain it. Unresolved references remain assumptions, not invented columns. Multiple inputs can contribute to one output. Declare all table inputs even when there are only control dependencies. Table `grain`, `physical_name`, `keys`, `dialect` and column `nullable`, `classification`, `description` are optional extensions. `relationships` contains `{source: "fact.key", target: "dim.key", kind: "FOREIGN_KEY"}`. Conceptual/logical entity and relationship arrays accept domain-specific objects; reviewer must verify granularity and cardinality. 

Evidence must be repository-relative existing files and a locator (line range, sheet, page, section); include SHA-256 of exact file bytes when possible. A hash verifies identity, not interpretation. Map `evidence_ids` to datasets and columns; cite rule/decision IDs and evidence in additional fields as needed. Artifacts array `{path,kind,status}` must reference files under repository root; statuses PROPOSED, EXISTING, VALIDATED. Tests array objects `{name,sql,description,status}`; only sample checks are executed automatically. Decisions and assumptions should include owner, rationale, alternatives, unresolved questions, blocking status and evidence IDs. Never mark REVIEWED without human decision. Validator checks structural consistency, not model correctness, SQL parsing, complete semantic lineage or approval authenticity. The demo's snapshot views are not production Data Vault historization.

V3 retains the V2 canonical schema. Optional project identity and edge provenance/reason fields may be included. SQL extraction, federation snapshots and runtime observations are independent versioned reports; see `ENTERPRISE_LLD.md`. No automatic mutation or semantic verification of declared edges. Same-table calculated columns remain out of scope.
