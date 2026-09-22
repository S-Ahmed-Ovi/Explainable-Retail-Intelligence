## Session 5 additions (this pass — methodology intent)

**Gap addressed:** the pipeline had no way to answer "how is OSA
calculated?" or "what's the formula for baseline?" as *methodology*
questions. `detect_intent()` matched "OSA" in the question text and
routed it to the same `osa` intent as "what is OSA for store 109?", which
went looking for a store-scoped number instead of an explanation; "how is
baseline calculated?" matched no pattern at all and fell through to a
generic sales summary. Even when the right business-rule text existed
(`graph_rag/business_rules/rules.py` already had well-written, versioned
definitions), `_plan_retrieval` never queried vector retrieval for either
of those intents, so the definitional text was never reachable.

**Fix:**
- New `methodology` intent in `orchestration/pipeline.py::detect_intent`,
  matched before the `osa`/`diagnostic`/etc. keyword checks so "how is
  OSA calculated" can't be swallowed by the `osa` pattern.
- New short-circuit branch in `run()` (Step 2c): a methodology question
  never touches SQL, graph, calculation trace, or root-cause analysis --
  it goes straight to vector retrieval over the business-rule /
  data-dictionary corpus, then the same LLM/deterministic explainer path
  every other intent uses.
- A dedicated `VectorRetriever(top_k=6, min_score=0.08)` for methodology
  only (`self.methodology_vector`), separate from the shared
  `RetrievalManager.vector` (top_k=3, tuned for diagnostic root-cause
  support). Reason: on this small corpus, a short, lexically-similar
  document ("Expected Sales = Baseline x Trend") can legitimately
  outrank the actual Baseline rule on raw cosine similarity alone --
  verified directly: for "what is the formula for baseline rate of
  sale?", `expected_sales_baseline_x_trend` scores 0.89 vs. 0.44 for
  `baseline_trailing_window` and 0.37 for the "Baseline Rate of Sale"
  data-dictionary term.
- `LLMExplainer._write_methodology()` re-ranks the retrieved candidates
  by title-keyword overlap with the question before falling back to raw
  similarity, so a document whose own title names the metric actually
  asked about wins. Also drops near-duplicate content between a
  business-rule and data-dictionary entry for the same metric, and caps
  the answer at the top 2 non-duplicate pieces.
- Same "never let the LLM invent it" guarantee already used for
  OSA-unavailable answers: `LLMExplainer.explain()` now also bypasses
  Groq entirely (deterministic-only) when zero business rules matched
  the methodology question, rather than letting a live model guess at a
  plausible-sounding formula for a term that isn't in the approved rule
  set.
- `llm/prompts.py` SYSTEM_PROMPT gained an explicit `methodology` rule
  under intent-scoping (rule 0) plus a TASK-section bullet, for when
  Groq *is* configured.

**Verified how:** `tests/test_methodology_intent.py` (new, 21 tests) --
intent-detection coverage (positive and negative, including a check that
ordinary "how many units" / "why did sales drop" questions are NOT
misrouted), an end-to-end pipeline check that SQL/graph/root-cause are
genuinely skipped, an OSA-methodology check that both the real
inventory-based OSA and the sales-based proxy are explained (not just one
or the other), a regression guard for the exact title-overlap ranking bug
described above, a true no-match case (a made-up term sharing zero
vocabulary with the corpus, to avoid a false "no match" assertion against
a term that legitimately scores high on a real shared word), and unit
tests for the reranking/dedup logic and the Groq-bypass guarantee.
`python -m pytest -q` → 99 passed, 6 skipped (up from 78 passed before
this session; nothing existing changed), `python -m compileall -q .`
clean.

**What's still not done:** this intent has no dedicated frontend
presentation beyond the generic `answer_view` badge/headline/notes
fields already used elsewhere (no methodology-specific console layout);
and, like every other intent going through `LLMExplainer.explain()`, a
live Groq call for methodology was reviewed but not exercised against a
real API key this session (no `GROQ_API_KEY` in this environment) --
only the deterministic fallback path (which is what the tests exercise)
was actually run.



**Root cause of "Calculated Report stuck computing" once Neo4j went live:**
`graph_rag/lineage/graph_builder.py`'s `upsert_calculation()` wrote one
Calculation record as ~8-9 separate Neo4j sessions/queries (Calculation
node, Metric node + edge, BusinessRule node + edge, InputData node(s) +
edge(s), Store scope edge, SKU scope edge), and `upsert_calculations()` was
a plain per-record loop calling it. Against the in-memory JSON fallback
store this was invisible (cheap dict writes, no network) -- but against a
live Neo4j instance, a dataset producing a few thousand calculations meant
tens of thousands of blocking Bolt round-trips during ingestion, which is
exactly why the Calculated Report page sat on "processing" for a long time
only after Neo4j was actually connected.

**Fix:** added `upsert_entities_batch()` / `upsert_relationships_batch()`
(single `UNWIND`-based Cypher query per label / per relationship group,
covering however many records there are) and rewrote `upsert_calculation(s)`
and the Store/SKU entity writes in `graph_rag/ingestion/pipeline.py` to use
them. Verified with a fake live-Neo4j driver that counts `session.run()`
calls: 500 Calculation records -> **9 batched write queries** (plus a
one-time 13 for schema init + health check on connect), vs. the ~4,500
individual round-trips the previous per-record loop would have issued for
the same 500 records. `python -m pytest -q` still 42 passed / 6 skipped
(one test's fake driver updated to also capture batched `rows` payloads --
same assertions, same coverage), `examples/demo_end_to_end.py` re-run
clean against the JSON fallback store (lineage walk-back still correct).

This does not change what gets written to the graph, only how many
round-trips it takes to write it -- node labels, relationship types, and
properties are identical to before.

# SYSTEM_STATUS.md — Phase 2 Backend Fixes

## Session 3 additions (this pass)

| Area | Change | Verified how |
|---|---|---|
| Lost Sales Value | **Real bug**: `lost_sales_value` was always `NULL` through the actual API path (`/ask` and `/calculated-report`) because `IngestionPipeline.run_full_pipeline` never populated `product_prices` -- only the demo script did, by building it by hand. Added `_resolve_product_prices_query` (a mapped Product/SKU price table, independent of whether `product_name` is also mapped) and a fallback that derives per-SKU price from `sold_price_each` in the raw Sales rows when no separate price table exists. | Uploaded a fresh CSV through the real API (`/projects`, `/uploads`, `/uploads/{f}/use`, `/calculated-report`) end to end; confirmed a stockout row now shows a real non-null `lost_sales_value` instead of `NULL`. |
| `.env` loading | **Real bug**: `graph_rag/config.py` and `db_project/config.py` read every env var (including `GRAPH_RAG_NEO4J_PASSWORD`) at *import time*, but `load_dotenv()` was only ever called inside `llm/explainer.py`, which imports later -- so `.env` values (notably the Neo4j password) could silently read as `""` even with a correct `.env` file, unless the shell environment happened to already export them. Moved `load_dotenv()` to the top of both config modules, before their own `os.getenv()` calls. | `python3 -c "import graph_rag.config as c; print(c.NEO4J_PASSWORD)"` printed `""` before the fix (with `.env` present and correct) and `retail_dev_pw` after. |
| Neo4j password | `docker-compose.yml` already set `NEO4J_AUTH=neo4j/retail_dev_pw`, but `.env.example` had `GRAPH_RAG_NEO4J_PASSWORD=` blank -- anyone following the README would connect with the wrong (empty) password. Set `.env.example` to the matching password so `docker compose up -d` + `cp .env.example .env` works out of the box. | Diffed against `docker-compose.yml`; now identical. |
| SQL identifier safety | Table/column names used to build dynamic `SELECT` statements (`graph_rag/schema/discovery.py`, `graph_rag/ingestion/pipeline.py`) come from introspecting the customer's own DB schema, not question text -- not an externally-reachable injection surface, but nothing validated them before they were f-string-interpolated into SQL. Added `graph_rag/schema/safe_identifier.py` (`assert_safe_identifier`) and applied it at all 4 call sites, so a malformed/unexpected identifier fails loudly with a clear error instead of silently building a broken or unsafe query. | `python -m pytest -q` (42 passed, 6 skipped, unchanged) + re-ran `examples/demo_end_to_end.py` and the full upload -> report API flow -- all still produce identical results. |
| Live Neo4j | Still not executed in this sandbox -- no Docker daemon, and this sandbox's network egress allowlist doesn't include Docker Hub / `debian.neo4j.com`. The `.env` password fix directly addresses the most likely reason a *real* `docker compose up -d` run would have failed to authenticate even with an apparently-correct `.env`. Composite uniqueness constraints (`graph_rag/lineage/graph_builder.py::_ensure_schema`) were re-confirmed against current Neo4j docs to be supported on Community Edition (only property-existence/type/key constraints are Enterprise-only) -- no change needed there. | Code review + Neo4j 5.x docs cross-check. Run `docker compose up -d && curl -s localhost:8000/health/system` on a machine with Docker to get the real pass/fail this sandbox can't produce. |


Everything below is either something I ran and observed in this session, or
explicitly marked as not run. Nothing here is a projection.

## What changed this session

| Area | Change | Verified how |
|---|---|---|
| Calculation engine | `baseline.py` cold-start no longer leaks current actual → current baseline. New `insufficient_history` status propagates through `expected_sales.py` → `oos_detection.py` → `lost_sales_volume.py`, excluding those rows from OOS/lost-sales scoring instead of fabricating numbers. | `tests/test_audit_fixes.py::test_cold_start_baseline_is_not_leaked_from_current_actual`, `::test_insufficient_history_rows_never_score_as_oos` — both pass |
| Neo4j | Added `GraphBuilder.source_label` (`"neo4j"` vs `"graph_fallback_json"`), real `health_check()` (executes `RETURN 1 AS health`), `_ensure_schema()` (uniqueness constraint + backing index per node label, idempotent `IF NOT EXISTS`), `schema_report()` (live constraint/index/node/relationship counts). | Ran directly against fallback store in this sandbox — confirmed `source_label == "graph_fallback_json"`, `health_check()["connected"] == False`. **Live Neo4j path: code-reviewed + covered by `graph_rag/tests/test_neo4j_live_integration.py`, but NOT executed here** (no Docker daemon, `debian.neo4j.com` not in this sandbox's network allowlist) |
| Graph retrieval | `GraphRetriever` now returns the true source + `is_live_graph_db` flag instead of hardcoded `"graph"`/`"live"`. | `retrieval/graph/retriever.py` smoke-tested directly, output confirmed |
| Vector retrieval | Replaced keyword-overlap matching with a real embedding index: TF-IDF → Truncated SVD (LSA) → cosine similarity, persisted to disk. Corpus = business rules + new `data_dictionary.py` (retail terminology). | `tests/test_audit_fixes.py::test_vector_retrieval_finds_paraphrase_with_no_shared_keywords` passes — "unavailable demand" (0 shared keywords) → OSA rule doc at 0.87 similarity |
| Evidence fusion | `evidence/builder.py` was silently dropping `source`/`is_live_graph_db` for graph evidence and hardcoding `"source": "vector"` with no method/score for business rules. Both now carry full provenance through to the LLM. | `tests/test_audit_fixes.py::test_evidence_builder_preserves_graph_source_label`, `::test_evidence_builder_marks_live_neo4j_when_flagged` pass |
| LLM prompt | Added explicit rules: only attribute a claim to Neo4j when `is_live_graph_db` is true; treat vector documents as topical support, never as numeric fact. | Code review only — no live LLM call made this session (no `GROQ_API_KEY` in this environment) |
| API | Added `GET /health/system` — real per-component status (Neo4j connected/schema, vector index readiness, calc engine), not an "import succeeded" placeholder. | Code-reviewed; not hit over HTTP in this session (would need `uvicorn` running) |
| Ops | Added `docker-compose.yml` (Neo4j 5.24 Community) and `graph_rag/tests/test_neo4j_live_integration.py` — a real integration suite that **auto-skips** (not passes) when Neo4j isn't reachable, so it can never silently report false green. | Ran here: correctly produced 6 `SKIPPED`, not 6 passed |

## Test results (this session, this sandbox)

```
python -m pytest -q       → 42 passed, 6 skipped (Neo4j live tests, skipped honestly)
python -m compileall -q . → clean, no errors
npm install && npm run build (frontend, untouched) → built in 3.86s, no errors
```

## What is still NOT done (be clear about this)

- **Live Neo4j integration was never executed** in this environment. The
  code path, schema init, constraints, MERGE-based dedup, and project
  isolation are all implemented and covered by
  `test_neo4j_live_integration.py` — run `docker compose up -d && pytest
  graph_rag/tests/test_neo4j_live_integration.py -v` on a machine with
  Docker to get a real pass/fail.
- **No PostgreSQL instance available either** — `retrieval/sql/retriever.py`
  and `db_project/connectors/sql.py` were reviewed but not exercised
  against real Postgres this session.
- **Golden Q&A (the 18 questions) are still not testable** — no dataset
  matching the exact numbers ($179,419.23 etc., stores 108–112, SKU-1001/
  1002/1008, the specific June 15–21 closure and July 1–7 promo) exists in
  this repo. This is unchanged from Phase 1 and is the next real blocker.
- Security/injection line-by-line audit, root-cause/query-planner deep
  review, performance/N+1 audit, and frontend correctness review were not
  done this session — scope was deliberately narrowed to calculation
  engine + Neo4j + vector + evidence fusion per your last message.
- The LLM explainer was not actually called with a real API key this
  session, so end-to-end "does the model actually respect the new
  source-provenance prompt rules" is unverified, only prompt-reviewed.

## Session 2 additions (README, docker-compose, frontend)

- `docker-compose.yml` added — real Neo4j 5.24 Community, one command
  (`docker compose up -d`) to run it locally.
- `README.md` rewritten with concrete Neo4j-for-real instructions,
  `/health/system` usage, and updated test commands including the new
  live-integration suite.
- `retrieval/sql/retriever.py` reviewed for injection risk: no raw
  f-string SQL construction found in that file. Not yet a full
  line-by-line audit of every query builder in the codebase.
- `root_cause/analyzer.py` reviewed: uses the same approved OOS thresholds
  as the calculation engine for its confidence scoring rather than an
  invented second threshold — consistent with the "potential driver, not
  proven cause" requirement. Not deeply tested against multi-dimensional
  questions this session.
- Frontend: added a small, honest **System Components** panel to
  Settings (`frontend/src/components/settings/SystemHealthPanel.tsx`),
  reading `GET /health/system` directly. Shows "Neo4j (live)" vs "Local
  JSON fallback" rather than a single generic green light, and prints
  the `docker compose up -d` instruction inline when running on the
  fallback. `npm run build` passes clean.

## Still not done (unchanged from before, restated for clarity)

- Live Neo4j/PostgreSQL never executed in this sandbox — no Docker daemon
  here, `debian.neo4j.com` not in the network allowlist. Run it yourself
  with `docker compose up -d` per the README.
- Golden 18-question dataset does not exist in this repo — out of scope
  per your last message, but still a prerequisite for validating the
  golden Q&A if you want that later.
- Full security/injection line-by-line audit, performance/N+1 audit, and
  query-planner deep review for arbitrary multi-dimensional questions
  were not done.
