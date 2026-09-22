# Explainable Retail Intelligence

An explainable, GraphRAG-powered analytics platform for retail data. Connect
any database (or upload a file) and ask natural-language questions like
*"Why did sales drop in Store 109?"* — every answer is traced back to real,
deterministically-computed numbers and cited business rules, never a
guess.

There is no sample, mock, or seeded data anywhere in this codebase. Every
number the API or console shows is computed live from a database you
connect or a file you upload.

## How it works

```
 Connect a database, or upload a CSV/XLSX/JSON/Parquet file
                          │
                          ▼
 Schema discovery  — inspects your actual tables/columns
                          │
                          ▼
 Retail entity mapping — maps whatever you named things
 (shop_id, branch_no, item_code, units_sold, ...) onto
 canonical concepts (Store, SKU, Sales, ...) using a broad,
 confidence-scored synonym match — no fixed table/column
 names required
                          │
                          ▼
 Deterministic calculation engine — Baseline → Expected Sales
 → Lost Sales Multiplier → On-Shelf-Availability → Lost Sales
 Value, each step versioned and lineage-tracked
                          │
                          ▼
 Knowledge graph — every calculation's inputs, business rule,
 and lineage persisted as a graph (Neo4j, or a local
 zero-dependency fallback store)
                          │
                          ▼
 Ask a question  →  SQL + Graph + Vector retrieval → root-cause
 ranking → validation → grounded LLM explanation, citing only
 verified evidence
```

## Project layout

```
Explainable-Retail-Intelligence/
├── db_project/            Database connection layer: any SQL dialect
│                          (PostgreSQL, MySQL/MariaDB, SQL Server, SQLite)
│                          or MongoDB, reached Direct, via an SSH bastion,
│                          or a customer WireGuard/OpenVPN tunnel — plus
│                          file uploads (CSV/XLSX/JSON/Parquet).
│                          db_project/defaults.py + db_project/active.py
│                          resolve which project/source is "active" so the
│                          API always knows what to query, automatically.
│
├── graph_rag/             Data Intelligence Layer
│   ├── config.py            Central, auditable settings/thresholds.
│   ├── schema/               Schema discovery + retail-entity mapping
│   │                          (a broad synonym-based matcher, not a
│   │                          fixed schema — works with any customer's
│   │                          naming conventions).
│   ├── metadata/             Per-project schema mappings, metric registry,
│   │                          business-rule definitions, job state.
│   ├── business_rules/       The only place a rule is defined or looked up.
│   ├── metrics/               Metric registry (Sales -> ... -> Lost Sales).
│   ├── calculations/          Deterministic calculation engine + pipeline
│   │                          stages, emitting lineage-tracked Calculation
│   │                          records.
│   ├── lineage/               Knowledge-graph builder (Neo4j, or a local
│   │                          JSON fallback store when Neo4j isn't
│   │                          reachable — identical API either way).
│   ├── ingestion/             db_project connect -> schema discovery ->
│   │                          mapping -> calculation -> graph, end to end.
│   ├── report_cache.py        One shared cache of the computed report per
│   │                          project/source, used by every consumer.
│   └── tests/                 Unit tests for the calculation engine.
│
├── api/                   FastAPI application
│   ├── main.py               App entrypoint, CORS, router registration.
│   ├── routes/ask.py          POST /api/v1/ask — natural-language Q&A.
│   ├── routes/calculated_report.py  Full calculated report + row lineage.
│   └── routes/sources.py      Connect-to-any-database / upload endpoints,
│                               and the active-source endpoints.
│
├── orchestration/         Sequences planning -> retrieval -> analysis ->
│                          explanation into one pipeline.
│
├── retrieval/             SQL / Graph / Vector retrieval — fetches
│   ├── sql/                 evidence, never interprets it. Pulls real
│   ├── graph/                numbers and real graph relationships from
│   └── vector/                whatever project/source is active. vector/
│                               is a real TF-IDF -> Truncated SVD embedding
│                               index + cosine similarity, not keyword
│                               matching (retrieval/vector/embeddings.py).
│
├── root_cause/            Ranks candidate causes from retrieved evidence.
├── llm/                   Prompting + grounded explanation generation
│                          (Groq if configured, deterministic fallback
│                          otherwise — the app runs either way).
├── validation/            Confidence / evidence-completeness checks.
├── calculation_trace/     Builds the calculation trace shown to the analyst.
├── evidence/              Assembles the evidence package handed to the LLM.
│
├── frontend/              React analyst console (Vite + Tailwind):
│                          dashboard, NL question box, explanation panel,
│                          calculated report, calculation-trace/evidence
│                          panel, and the Data Sources settings page.
│
├── examples/
│   └── demo_end_to_end.py  Self-contained walkthrough: seeds a throwaway
│                           SQLite DB, runs schema discovery -> calculation
│                           -> knowledge graph -> lineage walk-back.
│
├── requirements.txt       Python dependencies.
├── docker-compose.yml     Real Neo4j (5.24 Community) for local dev — see
│                          "Running Neo4j for real" below.
├── SYSTEM_STATUS.md       What's code-verified vs. live-verified as of the
│                          most recent backend audit pass.
└── .env.example           All configurable environment variables.
```

## Connect any database — no manual configuration required

Register a database (or upload a file) through the **Settings → Data
Sources** page, or the API directly, and it becomes the active source
immediately. There is nothing else to configure — no environment variable
to edit, no restart:

- **SQL**: PostgreSQL, MySQL/MariaDB, SQL Server, SQLite — Direct, via an
  SSH bastion, or via a customer WireGuard/OpenVPN tunnel.
- **NoSQL**: MongoDB.
- **Files**: upload a CSV/XLSX/JSON/Parquet file and it's loaded straight
  into a self-contained, automatically-created local database — no
  external database needed at all.

Whichever source you connect or upload most recently becomes active
automatically (persisted to `db_project/projects/.active.json`). Multiple
sources can be registered; switch between them with:

```bash
curl -X POST "http://localhost:8000/api/v1/active?project_id=acme&source_name=warehouse"
curl  http://localhost:8000/api/v1/active     # see what's active
curl -X DELETE http://localhost:8000/api/v1/active
```

Every request can also target a specific project/source explicitly via
`?project_id=&source_name=` if you're managing several at once — the
active pointer is only the default.

### Schema mapping works with your actual column names

There is no fixed schema. Schema discovery inspects whatever tables and
columns actually exist in your database or file, and a confidence-scored
synonym matcher (`graph_rag/schema/mapping.py`) maps them onto canonical
retail entities — recognizing, for example, `store_id`, `shop_id`,
`branch_no`, `outlet_id`, and `location_id` as all meaning the same thing.
Nothing about the calculation engine, retrieval, or the console assumes a
particular table or column name.

### API walkthrough

```bash
# 1. Create a project (or skip — uploading/connecting auto-creates one)
curl -X POST http://localhost:8000/api/v1/projects/acme

# 2. Connect ANY SQL database
curl -X POST http://localhost:8000/api/v1/projects/acme/sources/sql \
  -H "Content-Type: application/json" \
  -d '{
        "name": "warehouse", "dialect": "postgres",
        "host": "db.acme.com", "port": 5432, "database": "warehouse",
        "username": "svc", "password": "secret"
      }'
# ...or one only reachable through an SSH bastion / customer VPN:
#   "tunnel": {"ssh_host": "...", "ssh_username": "...", "ssh_pkey_path": "..."}
#   "vpn":    {"vpn_type": "wireguard", "config_path": "/secrets/acme.conf"}

# 3. Connect a NoSQL database
curl -X POST http://localhost:8000/api/v1/projects/acme/sources/nosql \
  -H "Content-Type: application/json" \
  -d '{"name": "events", "engine": "mongodb", "host": "mongo.acme.com", "database": "events"}'

# 4. Or upload a file and use it immediately -- no database required
curl -X POST http://localhost:8000/api/v1/projects/acme/uploads -F "file=@sales.csv"
curl -X POST http://localhost:8000/api/v1/projects/acme/uploads/sales.csv/use

# 5. Ask a question against whatever is active
curl -X POST http://localhost:8000/api/v1/ask \
  -H "Content-Type: application/json" -d '{"question": "Why did sales drop in Store 109?"}'

# 6. Or query a connected source directly
curl -X POST http://localhost:8000/api/v1/projects/acme/sources/warehouse/query \
  -H "Content-Type: application/json" -d '{"sql": "SELECT * FROM sales LIMIT 10"}'
```

## Setup

```bash
pip install -r requirements.txt

# Frontend
cd frontend && npm install
```

Copy `.env.example` to `.env`. Every value in it is optional and has a
safe default or fallback:

- `GROQ_API_KEY` — enables LLM-generated explanations. Without it, the
  app uses a deterministic, evidence-grounded fallback explainer instead
  of failing.
- `GRAPH_RAG_DEFAULT_PROJECT` / `GRAPH_RAG_DEFAULT_SQL_SOURCE` — an
  optional pin for scripted/CI deployments. Normal use never needs these;
  connecting a source through the UI or API is enough.
- Neo4j settings — optional; falls back automatically to a local,
  file-backed graph store if Neo4j isn't configured or reachable (see
  **Running Neo4j for real** below to use a live instance instead).
- Calculation engine thresholds — tunable, but ship with sensible defaults.

## Running Neo4j for real (recommended for anything beyond a quick look)

Without Neo4j running, the app works correctly but silently uses a local
JSON file (`storage/graph_fallback.json`) as its graph store — fine for a
laptop demo, not for production. A `docker-compose.yml` is included at the
repo root:

```bash
docker compose up -d          # starts Neo4j 5.24 Community on :7474 (browser) / :7687 (bolt)
```

Then set these in `.env` (they match `docker-compose.yml`'s defaults, so
this step is only needed if you changed the password there):

```bash
GRAPH_RAG_NEO4J_URI=bolt://localhost:7687
GRAPH_RAG_NEO4J_USER=neo4j
GRAPH_RAG_NEO4J_PASSWORD=retail_dev_pw
```

Restart the backend. On startup, `GraphBuilder` connects, runs a real
health check (`RETURN 1 AS health`), and creates a uniqueness
constraint + backing index for every node label
(`graph_rag/lineage/graph_builder.py::_ensure_schema`) — idempotent, so
this is safe to run every time the app starts.

**How to actually confirm it's live, not just started:**

```bash
curl -s http://localhost:8000/health/system | python -m json.tool
```

The `components.neo4j.status` field will say `"connected"` (real Neo4j) or
`"fallback_json"` (no live database reachable) — never a generic "ok". The
**Settings → Backend Components** panel in the console shows the same
thing. You can also open the Neo4j Browser at `http://localhost:7474` and
run `MATCH (n) RETURN n LIMIT 25` to see the actual ingested graph once
you've connected a data source and asked a question.

To run the live Neo4j integration test suite (connection, schema,
MERGE-based dedup, project isolation, lineage walk-back — all against a
real database, not the fallback store):

```bash
docker compose up -d
pytest graph_rag/tests/test_neo4j_live_integration.py -v
```

Without a live Neo4j reachable, these tests are automatically **skipped**
(not passed) — `pytest` output will say `6 skipped`, which is the honest
result in that case, not a failure of the test file.

## Running it

```bash
# Backend (from the project root)
uvicorn api.main:app --reload

# Frontend (in another terminal)
cd frontend && npm run dev
```

The API is served at `http://localhost:8000` (interactive docs at
`/docs`), the console at `http://localhost:5173`.

`GET /health/system` gives a real, per-component status report (Neo4j
connection + schema, vector index readiness, calculation engine) — check
this any time you want to know what's actually running versus what's
falling back, rather than inferring it from the UI alone.

## Tests and the end-to-end demo

```bash
python -m pytest -q                                   # full suite (unit + integration)
python -m pytest graph_rag/tests -v                    # calculation engine + lineage tests
python -m pytest graph_rag/tests/test_neo4j_live_integration.py -v   # needs `docker compose up -d`
python -m compileall -q .                              # whole-repo syntax/import check
python examples/demo_end_to_end.py
```

Expected result without Docker running: `pytest -q` reports passing tests
plus a handful of Neo4j tests reported as `skipped` — that's correct, not
a failure. With `docker compose up -d` running first, those same tests
execute for real against a live database.

The demo seeds a throwaway local SQLite database with a small, clearly
synthetic dataset purely to exercise the pipeline in isolation — it is not
used by the API or console, and no such data is loaded by default. Delete
`examples/demo_end_to_end.py` or ignore it entirely if you don't need it;
nothing else in the codebase depends on it.

## Natural-language question lifecycle

`POST /api/v1/ask` runs the full pipeline end to end: question -> intent
detection -> entity extraction -> query planning -> SQL/Graph/Vector
retrieval -> calculation trace -> root-cause ranking -> validation ->
evidence package -> grounded LLM explanation -> answer. Every step reads
from the active project/source (or one passed explicitly); if none is
configured, the API returns a clear "connect a database" response instead
of a fabricated answer.

A question about *how* a metric is defined or calculated -- "how is OSA
calculated?", "what's the formula for baseline?" -- is a distinct
`methodology` intent that skips SQL/graph/calculation entirely and
answers straight from the approved business-rule / data-dictionary text
(`graph_rag/business_rules/rules.py`), never a computed number for any
particular store/SKU. See `SYSTEM_STATUS.md` for how it's wired and why.

## Production notes

- **No mock data.** Every retriever (`retrieval/sql`, `retrieval/graph`,
  `retrieval/vector`) either returns real, computed data or an explicit
  `not_configured` / `empty` / `error` status — never a placeholder value.
- **Deterministic calculations.** Every number in the calculated report
  and every answer is traceable, calculation by calculation, back to the
  raw rows and business rule that produced it. Cold-start rows (a
  store/SKU with no prior history and no peer average) are marked
  `insufficient_history` and excluded from OOS/lost-sales scoring, rather
  than ever fabricating a baseline from the very period it's meant to be
  compared against.
- **Real vector retrieval, honestly labeled.** `retrieval/vector` builds a
  TF-IDF → Truncated SVD (LSA) embedding index over the business-rule set
  and a retail data dictionary, searched with cosine similarity — genuine
  semantic search (it finds paraphrases with zero shared keywords), not
  keyword overlap. Every result reports its `method` explicitly.
- **Honest Neo4j evidence labeling.** Graph evidence always carries a real
  `source` (`"neo4j"` vs `"graph_fallback_json"`) and `is_live_graph_db`
  flag, all the way through to the LLM prompt, which is instructed to
  never attribute a claim to Neo4j unless that flag is true. See
  **Running Neo4j for real** above to connect a live instance.
- **Scales to real datasets.** The local graph fallback store uses O(1)
  edge deduplication, so ingesting tens of thousands of calculation
  records (a full retail dataset) completes in seconds, not minutes.
- **Graceful degradation, not crashes.** A missing `GROQ_API_KEY`, an
  unreachable Neo4j instance, or an optional dependency that isn't
  installed each fall back to a working default instead of breaking the
  app — and that fallback is always reported honestly via
  `GET /health/system`, never silently upgraded to "PASS".

See `SYSTEM_STATUS.md` for exactly what was code-verified versus
live-verified in the most recent backend audit pass, and `AUDIT_PHASE_1.md`
for the original findings that pass responded to.
