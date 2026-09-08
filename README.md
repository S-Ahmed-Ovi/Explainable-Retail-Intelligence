# Explainable Retail Intelligence — Ovi's Delivery (Data & Calculation Engineer)

This package is my (Ovi's) half of the Explainable Retail Intelligence
GraphRAG platform, per the Task Distribution companion document: everything
below the GraphRAG Intelligence Layer — data, calculation, lineage, and
graph construction. It covers Phases 1, 2, 3, 5, 7 and 8 of my ownership
area from the architecture document's development plan.

## What's in this zip

```
db_project/          The existing, already-built DB connection layer
                      (SQL/NoSQL, Direct/SSH-tunnel/VPN, file ingestion).
                      Reused as-is — nothing in it was modified or
                      re-implemented (Architectural Rule #2).

graph_rag/            My package — the Data Intelligence Layer:
  config.py            Central, auditable settings (thresholds, DB paths).
  schema/               Phase 1: schema discovery + retail entity mapping.
  metadata/              Per-project schema mappings, metric registry,
                          business-rule definitions, job state (Sec. 5).
  business_rules/         The only place a rule is defined or looked up.
  metrics/                  Metric registry for the Sales->...->Lost Sales chain.
  calculations/             Phase 2: the deterministic calculation engine +
                             9 ported pipeline stages, emitting lineage-
                             tracked Calculation records (Sec. 9).
  lineage/                   Phase 3: Neo4j knowledge-graph builder
                              (falls back to a local JSON graph store when
                              Neo4j isn't reachable — same API either way).
  ingestion/                  Orchestrates: db_project connect -> schema
                               discovery -> mapping -> calculation -> graph.
  tests/                       8 passing unit tests validating every
                                formula and the lineage walk-back.

examples/
  demo_end_to_end.py    Runnable, self-contained demo: seeds a throwaway
                         SQLite "customer" database with realistic
                         (non-canonical) column names, then runs the full
                         pipeline against it and prints the lineage
                         walk-back and evidence bundle for a stockout day.

Explainable_Retail_Intelligence_Calculation_Engine.docx
                       Companion explanation document: what was built, the
                       exact formulas, why each threshold/design choice was
                       made, and how it maps back to the architecture doc.
```

## Setup

```bash
pip install -r graph_rag/requirements.txt
```

Neo4j is optional. If `neo4j` isn't installed or no Neo4j instance is
reachable at `GRAPH_RAG_NEO4J_URI`, `lineage.graph_builder.GraphBuilder`
transparently falls back to a local JSON-backed graph store with an
identical method surface — nothing else in the codebase needs to know
which one is active.

## Running the tests

```bash
python -m pytest graph_rag/tests -v
```

## Running the end-to-end demo

```bash
python examples/demo_end_to_end.py
```

This seeds a SQLite database with realistic column names
(`retail_txn.store_no`, `item_code`, `trans_date`, `units_sold`, ...),
registers it with `db_project`, then:

1. **Phase 1** — discovers the raw schema and maps it to canonical retail
   entities (Store, SKU, Product, Sales, Inventory) with a confidence score
   per mapping.
2. **Phase 2** — runs the deterministic calculation engine end to end
   (Corrected Sales -> Baseline -> Trending Index -> Expected Sales -> LSM
   -> Lost Sales Volume -> OSA % -> Lost Sales Value), emitting one
   lineage-tracked `Calculation` record per derived value.
3. **Phase 3** — upserts Store/SKU entities and every Calculation +
   BusinessRule + lineage edge into the knowledge graph, then proves the
   graph is queryable by walking a Lost-Sales-Volume calculation all the
   way back to its Baseline calculation — the same "How was this
   calculated?" traversal Section 12 of the architecture document
   describes.

## How to plug in a real customer

```python
from db_project.manager import ProjectManager
from graph_rag.ingestion.pipeline import IngestionPipeline
from graph_rag.metadata.store import MetadataStore

pm = ProjectManager()
pm.create_project("acme")
pm.add_sql_source("acme", "warehouse", dialect="postgres",
                   host="db.acme.com", port=5432, database="warehouse",
                   username="svc", password="secret")

pipeline = IngestionPipeline("acme", pm=pm, metadata_store=MetadataStore())
pipeline.run_schema_discovery("warehouse")     # Phase 1
result = pipeline.run_full_pipeline("warehouse")  # Phase 2 + 3
```

Ranging, promotion, and closure/exclusion data can be passed to
`run_full_pipeline(..., ranging_df=..., promotions_df=..., exclusions_df=...)`
once those tables exist in the customer's schema; without them the engine
falls back to "everything ranged, no exclusions" exactly as documented in
each stage's module docstring.

## Handoff to Kamrul

Two contracts are stable and ready to consume (Task Distribution Sec. 5):

- **Calculation record** — `graph_rag.calculations.records.Calculation`
  and its `.to_dict()` — matches the Section 9 table field-for-field.
- **Evidence bundle** — `GraphBuilder.build_evidence_bundle(calculation)`
  assembles calculation + inputs + rule, ready for the retrieval/evidence
  layer to extend with anything Kamrul's side adds.

Nothing in this package touches `api/`, `orchestration/`, `retrieval/`,
`root_cause/`, or `llm/` — those remain entirely Kamrul's ownership.
