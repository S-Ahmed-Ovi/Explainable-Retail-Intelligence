"""
Regression tests for three bugs found by tracing a real question through
the pipeline ("Which store tier performs worst?"):

1. orchestration/pipeline.py's extract_entities() naively grabbed whatever
   word followed "store" and treated it as a store ID (e.g. "tier" from
   "Which store tier performs worst?"), which then got used as a
   store_id == "tier" SQL filter that matched zero rows.

2. retrieval/sql/retriever.py accepted a `metric` parameter but never
   used it -- every question got back the same generic sales aggregate
   regardless of whether inventory/stock/OSA was asked about.

3. There was no support at all for "which store performs worst/best"
   style ranking questions -- only single-store lookups or whole-project
   aggregates.
"""
from __future__ import annotations

from unittest import mock

import pandas as pd

from orchestration.pipeline import RetailIntelligencePipeline
from retrieval.sql.retriever import SQLRetriever


# ---------------------------------------------------------------------
# Bug 1: safe store-ID extraction
# ---------------------------------------------------------------------

def test_store_tier_is_not_mistaken_for_a_store_id():
    pipeline = RetailIntelligencePipeline()
    question_data = pipeline.understand_question("Which store tier performs worst?")
    entities = pipeline.extract_entities(question_data)

    assert entities["store"] is None
    assert entities["rank"] == "worst"


def test_store_performance_phrase_does_not_leak_into_store_id():
    pipeline = RetailIntelligencePipeline()
    question_data = pipeline.understand_question("Show me store performance for last month")
    entities = pipeline.extract_entities(question_data)

    assert entities["store"] is None


def test_numeric_store_id_still_extracted():
    pipeline = RetailIntelligencePipeline()
    question_data = pipeline.understand_question("Why did store 17's sales drop?")
    entities = pipeline.extract_entities(question_data)

    assert entities["store"] == "17"


def test_alphanumeric_store_id_still_extracted():
    pipeline = RetailIntelligencePipeline()
    question_data = pipeline.understand_question("What is the OSA for store A203?")
    entities = pipeline.extract_entities(question_data)

    assert entities["store"] == "A203"


# ---------------------------------------------------------------------
# Bug 2: metric actually changes what's retrieved
# ---------------------------------------------------------------------

def _fake_report_df() -> pd.DataFrame:
    return pd.DataFrame([
        {"store_id": "1", "period_start": "2026-08-01", "actual_sales": 100, "osa_percent": 0.95},
        {"store_id": "1", "period_start": "2026-08-08", "actual_sales": 80, "osa_percent": 0.60},
    ])



def test_sql_retriever_routes_on_requested_metric():
    """Sales questions keep the sales-change contract. An OSA question must
    NOT be answered from the sales-derived `osa_percent` proxy column any more:
    with no inventory records it comes back as an explicit 'unavailable'."""
    class FakeResult:
        report_df = _fake_report_df()
        inventory_df = None
        inventory_status = {"code": "no_inventory_table", "reason": "No stock table."}
        source_tables = ["sales", "stores"]

    retriever = SQLRetriever(project_id="p1", source_name="pos")

    with mock.patch("retrieval.sql.retriever.resolve_default_source", return_value=("p1", "pos")), \
         mock.patch("retrieval.sql.retriever.report_cache.get_report", return_value=FakeResult()):

        sales_result = retriever.retrieve(store="1", metric="sales")
        osa_result = retriever.retrieve(store="1", metric="osa", intent="osa")

    # sales-change contract is unchanged for the "sales" metric
    assert sales_result["data"]["sales"] == 80.0
    assert sales_result["data"]["previous_sales"] == 100.0
    assert "availability" not in sales_result      # not fetched for a sales question

    # OSA: never a number when there is no inventory data behind it
    assert osa_result["availability"]["status"] == "unavailable"
    assert osa_result["availability"]["osa"] is None
    assert "metric_value" not in osa_result["data"]
    assert osa_result["availability"]["required_data"]


# ---------------------------------------------------------------------
# Bug 3: cross-store ranking
# ---------------------------------------------------------------------


def test_sql_retriever_ranks_stores_worst_first():
    df = pd.DataFrame([
        {"store_id": "1", "period_start": "2026-08-08", "actual_sales": 80, "osa_percent": 0.60},
        {"store_id": "2", "period_start": "2026-08-08", "actual_sales": 210, "osa_percent": 0.30},
    ])

    class FakeResult:
        report_df = df
        inventory_df = None
        inventory_status = {"code": "no_inventory_table", "reason": "No stock table."}
        source_tables = []

    retriever = SQLRetriever(project_id="p1", source_name="pos")

    with mock.patch("retrieval.sql.retriever.resolve_default_source", return_value=("p1", "pos")), \
         mock.patch("retrieval.sql.retriever.report_cache.get_report", return_value=FakeResult()):

        result = retriever.retrieve(rank="worst", metric="sales")
        osa_rank = retriever.retrieve(rank="worst", metric="osa")

    # ranking by sales: lowest sales first
    assert result["status"] == "live"
    assert result["data"]["top_store"] == "1"
    assert result["data"]["ranking"][0]["store_id"] == "1"
    assert result["data"]["ranking"][-1]["store_id"] == "2"

    # ranking by OSA with no inventory: no ranking is invented from the proxy column
    assert osa_rank["availability"]["status"] == "unavailable"
    assert "ranking" not in osa_rank["data"]


# ---------------------------------------------------------------------
# Bug 5: product/SKU questions were silently answered with whole-chain
# numbers. entities["product"] was declared but never extracted, and
# SQLRetriever never filtered by sku, so "How did SKU-1002 perform?"
# and "What are sales for Sourdough Loaf?" both quietly returned the
# same chain-wide total as every other question.
# ---------------------------------------------------------------------

def test_literal_sku_token_extracted_without_any_lookup():
    pipeline = RetailIntelligencePipeline()
    question_data = pipeline.understand_question("How did SKU-1002 (Whole Bean Coffee) perform?")
    entities = pipeline.extract_entities(question_data)

    assert entities["product"] == "SKU-1002"


def test_product_name_resolves_to_sku_via_products_df():
    products = pd.DataFrame([
        {"sku": "SKU-1007", "product_name": "Sourdough Loaf"},
        {"sku": "SKU-1002", "product_name": "Whole Bean Coffee 12oz"},
    ])

    class FakeResult:
        products_df = products

    with mock.patch("db_project.defaults.resolve_default_source", return_value=("p1", "pos")), \
         mock.patch("graph_rag.report_cache.get_report", return_value=FakeResult()):
        pipeline = RetailIntelligencePipeline()
        question_data = pipeline.understand_question("What are sales for Sourdough Loaf this week?")
        entities = pipeline.extract_entities(question_data)

    assert entities["product"] == "SKU-1007"


def test_sql_retriever_filters_by_product_instead_of_returning_chain_totals():
    df = pd.DataFrame([
        {"store_id": "1", "sku": "SKU-1007", "period_start": "2026-08-01", "actual_sales": 100, "osa_percent": 0.95},
        {"store_id": "1", "sku": "SKU-1007", "period_start": "2026-08-08", "actual_sales": 80, "osa_percent": 0.90},
        {"store_id": "1", "sku": "SKU-1002", "period_start": "2026-08-01", "actual_sales": 900, "osa_percent": 0.99},
        {"store_id": "1", "sku": "SKU-1002", "period_start": "2026-08-08", "actual_sales": 920, "osa_percent": 0.98},
    ])
    products = pd.DataFrame([{"sku": "SKU-1007", "product_name": "Sourdough Loaf"}])

    class FakeResult:
        report_df = df
        products_df = products

    retriever = SQLRetriever(project_id="p1", source_name="pos")

    with mock.patch("retrieval.sql.retriever.resolve_default_source", return_value=("p1", "pos")), \
         mock.patch("retrieval.sql.retriever.report_cache.get_report", return_value=FakeResult()):

        result = retriever.retrieve(product="SKU-1007")

    # Only the Sourdough Loaf rows, not the whole chain (which would be
    # 1000 -> 1000, an entirely different, wrong number).
    assert result["data"]["sales"] == 80.0
    assert result["data"]["previous_sales"] == 100.0
    assert result["data"]["product_name"] == "Sourdough Loaf"


# diagnostic ("why") questions -- it used to run unconditionally, so a
# plain metric lookup like "what's the average OSA across the chain?"
# came back with an irrelevant "Sales Declined by X%, Potential Driver:
# Out-of-stock, Confidence 0%" card bolted onto a perfectly good answer.
# ---------------------------------------------------------------------

def test_root_cause_analysis_is_skipped_for_non_diagnostic_questions():
    from root_cause.analyzer import RootCauseAnalyzer

    retrieval_result = {
        "results": {
            "sql": {"data": {"sales_change_percent": -15.1}},
            "graph": {"relationships": [{"from": "Metric:OSA", "relationship": "SCOPED_TO", "to": "Project"}]},
            "vector": {"documents": [{"title": "osa_percent_actual_over_actual_plus_lost", "content": "..."}]},
        }
    }
    calculation_trace = [
        {"step": 3, "metric": "OSA", "result": 0.8982, "source": "calculation_engine", "n_records": 96, "business_rule": "osa_percent_actual_over_actual_plus_lost.v1.0"},
    ]

    analysis = RootCauseAnalyzer().analyze(retrieval_result, calculation_trace=calculation_trace, intent="analytical")

    assert analysis["status"] == "not_required"
    assert analysis["top_potential_cause"] is None
    assert analysis["candidates"] == []



def test_root_cause_analysis_still_runs_for_diagnostic_questions():
    from root_cause.analyzer import RootCauseAnalyzer

    # Real, measured availability (from inventory records) supports a cause.
    retrieval_result = {
        "results": {
            "sql": {
                "data": {"sales_change_percent": -15.1},
                "availability": {
                    "status": "available", "osa": 0.284, "observations": 7,
                    "in_stock_observations": 2, "out_of_stock_observations": 5,
                    "out_of_stock_periods": ["2026-09-10"], "rule": "osa_inventory_in_stock_ratio.v1.0",
                    "avg_units_when_in_stock": 40.0, "avg_units_when_out_of_stock": 5.0,
                },
            },
            "graph": {"relationships": []},
            "vector": {"documents": []},
        }
    }

    analysis = RootCauseAnalyzer().analyze(retrieval_result, intent="diagnostic")

    assert analysis["status"] == "analyzed"
    assert analysis["top_potential_cause"]["cause"] == "Out-of-stock / product availability"
    assert analysis["top_potential_cause"]["grounded_in"] == "inventory_records"


def test_root_cause_without_inventory_is_insufficient_not_fabricated():
    from root_cause.analyzer import RootCauseAnalyzer

    # Graph/vector knowledge hints + a sales-derived OSA proxy in the trace
    # used to be enough to emit a scored "Out-of-stock" cause. They are not
    # evidence about this data, so no cause may come out of them.
    retrieval_result = {
        "results": {
            "sql": {
                "data": {"sales_change_percent": -25.0},
                "availability": {"status": "unavailable", "reason": "No inventory table.", "required_data": ["stock table"]},
            },
            "graph": {"relationships": [{"from": "Metric:OSA", "relationship": "SCOPED_TO", "to": "Store 17"}]},
            "vector": {"documents": [{"title": "osa_percent_actual_over_actual_plus_lost", "content": "..."}]},
        }
    }
    calculation_trace = [
        {"step": 3, "metric": "OSA", "result": 0.284, "source": "calculation_engine", "n_records": 1},
    ]

    analysis = RootCauseAnalyzer().analyze(retrieval_result, calculation_trace=calculation_trace, intent="diagnostic")

    assert analysis["status"] == "insufficient_evidence"
    assert analysis["top_potential_cause"] is None
    assert analysis["candidates"] == []
    assert any("inventory" in m["factor"].lower() or "stock" in m["factor"].lower() for m in analysis["missing_evidence"])



def test_end_to_end_average_osa_question_has_no_irrelevant_driver_card():
    df = pd.DataFrame([
        {"store_id": "1", "sku": "S1", "period_start": "2026-08-01", "actual_sales": 4471, "osa_percent": 0.939},
        {"store_id": "1", "sku": "S1", "period_start": "2026-08-08", "actual_sales": 3796, "osa_percent": 0.898},
    ])

    class FakeResult:
        report_df = df
        calculations = []
        inventory_df = None
        inventory_status = {"code": "no_inventory_table", "reason": "No stock table."}
        source_tables = ["sales"]

    with mock.patch("retrieval.sql.retriever.resolve_default_source", return_value=("p1", "pos")), \
         mock.patch("retrieval.sql.retriever.report_cache.get_report", return_value=FakeResult()), \
         mock.patch("calculation_trace.trace.resolve_default_source", return_value=(None, None)):

        pipeline = RetailIntelligencePipeline()
        out = pipeline.run("What's the average on-shelf availability (OSA) across the whole chain?")

    assert out["intent"] == "osa"
    assert out["root_cause_analysis"]["top_potential_cause"] is None

    # No inventory data -> OSA is reported as unavailable, and the sales-derived
    # proxy (0.898 / 0.939 in the fake frame) is NOT surfaced as OSA anywhere.
    sql_result = out["retrieval"]["results"]["sql"]
    assert sql_result["availability"]["status"] == "unavailable"
    assert "metric_value" not in sql_result["data"]
    view = out["answer_view"]
    assert view["status"] == "data_unavailable"
    assert view["metric_cards"] == []
    assert view["data_gaps"]["required"]
    assert "89.8" not in out["explanation"]["explanation"] and "93.9" not in out["explanation"]["explanation"]


