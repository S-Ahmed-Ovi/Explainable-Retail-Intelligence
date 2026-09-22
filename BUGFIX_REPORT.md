# Chatbot analytics fixes — report

## Root causes
| # | Symptom | Root cause |
|---|---------|-----------|
| 1 | Units question also showed "Current Sales $3 / Previous $4 / Change / %" | (a) backend always computed & returned the same sales-change bundle for every question; (b) frontend `MetricsGrid` hard-coded those 4 cards for every answer, formatted with `formatCurrency` (units shown as "$3"); (c) trace/validator/LLM facts also always carried sales-change data. |
| 2 | "OSA declined 30.9% → 28.9%" with no inventory table | OSA came from the engine's `osa_percent` = Actual/(Actual+Lost), where Lost is a **sales-shortfall estimate** — a sales-based proxy (the project's own data dictionary says "never measured OSA"). Retriever/root-cause used it as fact; graph/keyword hints added a hard-coded 0.6/0.5-confidence "cause". "Insufficient Evidence" badge = frontend default whenever `root_cause` was null (i.e. every non-"why" question). |
| 3 | Generic cards for all questions | Frontend had no notion of intent; the backend returned no view description. |
| 4 | Answer not matching question | Intent detection had gaps (`revenue`, "what products", "did … decrease" all fell to generic sales-change), and retrieval/trace/validation ignored intent. |
| extra | First question after start answered with the whole store (376 instead of 78) | Product resolution used `get_report(wait=False)`; on a cold cache it timed out and the exception was swallowed. |
| extra | Product lookup silently disabled if `product_id` precedes `sku` in a table | Schema mapper broke ties by column order. |
| extra | With an inventory table the "sales" figures were stock levels | Sales-table resolver took the first table with the required fields; `inventory` matched (`on_hand_qty`≈qty). |

## What changed (main files)
- **New** `orchestration/answer_view.py` — per-intent cards / table / chart / data-gaps + scoped facts.
- **New** `graph_rag/calculations/availability.py` — OSA only from real inventory (`in-stock obs / total obs`), else explicit "unavailable" + required data. New business rule `osa_inventory_in_stock_ratio.v1.0`.
- `orchestration/pipeline.py` — new intents (`sales_change`, `revenue`, `product_list`), better `quantity`/`osa`, intent passed through retrieval/trace/validation, `answer_view` returned, cold-start fix.
- `retrieval/sql/retriever.py` — intent-aware; units/revenue/history/products/price/largest-drop; OSA & OSA-ranking only from inventory.
- `graph_rag/ingestion/pipeline.py`, `schema/mapping.py`, `calculations/engine.py`, `stages/ingestion_prep.py` — load real inventory table, expose period sales (+revenue coverage), mapper tie-break, sales-table resolver fix.
- `root_cause/analyzer.py` — causes only when evidence-backed; otherwise `no_supported_cause` / `insufficient_evidence` with observations, ruled-out and missing data. No hard-coded confidences.
- `calculation_trace/trace.py`, `validation/validator.py`, `evidence/builder.py` — intent-aware.
- `llm/explainer.py`, `llm/prompts.py` — natural per-intent answers; "OSA unavailable" is deterministic (never LLM).
- `api/routes/ask.py` — returns `answer_view`; `supporting_metrics` scoped to the question.
- Frontend: `MetricsGrid`, `MetricCard`, `ExecutiveAnswer`, `Dashboard`, `types/api.ts`, `utils/format.ts`; new `AnswerTable`, `AnswerChart`, `DataGapNotice`, `DiagnosisCard`; removed `ResultChart`; sales-based proxy relabelled "Est. Availability % (sales-based)" on report pages.
- Tests: 6 old tests that asserted the buggy behaviour were rewritten; `tests/test_question_aware_answers.py` added (74 passed, 6 skipped = live-Neo4j).

## Notes
- Currency symbol: the DB has none; `$` (existing UI convention) is used for revenue.
- "Lost sales" is still a model *estimate* from sales history (labelled "Estimate").
- To get real OSA, add an inventory table (store, sku, snapshot date, on-hand qty).

---

## Settings → "Connect database" not working (follow-up fix)

| Cause | Fix |
|-------|-----|
| **CORS**: the console runs on Vite's default port **5173** (vite.config.ts / README) but the backend only allowed **5174**, so the browser blocked *every* API call (Settings couldn't load or connect anything). | `api/main.py` now allows localhost/127.0.0.1 on 5173, 5174 and any dev port. |
| **No connection test**: `POST /sources/sql` only saved the settings and answered "connected" — wrong password / database / port still showed success **and replaced the working active source**; the real error only appeared later on the first question. | `api/routes/sources.py`: the connection is verified (`SELECT 1`, via a throw-away probe source) *before* it is registered/activated. Failures return HTTP 400 with a plain-language reason (access denied / unknown database / can't reach host:port / bad host / driver missing / SSL) and the active source is left untouched. Same for MongoDB. |
| **Real error hidden (1)**: with "Require SSL/TLS" ticked (the UI default) against a server without SSL, the connector retried without SSL but, if that failed for the *real* reason (wrong password/DB), re-raised the old SSL error. | `db_project/connectors/sql.py`: the retry's error is surfaced unless it is also an SSL error. |
| **Real error hidden (2)**: the UI showed only "Request failed with status 400." | `frontend/src/services/api.ts` now shows the server's `detail` text. |

Tests: `tests/test_source_connection.py` (78 passed, 6 skipped overall).
