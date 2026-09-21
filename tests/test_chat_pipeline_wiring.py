"""
Regression tests for the wiring gap between the deterministic calculation
engine (graph_rag.calculations.engine.CalculationEngine) and the chat
pipeline (orchestration/pipeline.py -> calculation_trace/trace.py ->
root_cause/analyzer.py).

Before the fix, calculation_trace/trace.py only ever re-derived a bare
`sales_change` figure from the SQL retriever's aggregate and never touched
the real Baseline/ExpectedSales/OOS/LostSalesVolume/OSA/LostSalesValue
Calculation records the engine produces -- so a diagnostic answer could
name "out-of-stock" as a potential cause (via graph-relationship topology
and a business-rule keyword match) but never say how much OSA had actually
dropped or what it cost. These tests build a small fake
IngestionRunResult (the same shape graph_rag.report_cache.get_report
returns) with one acute single-SKU stockout period and verify:

  1. CalculationTraceBuilder pulls the real OSA/LostSalesVolume/
     LostSalesValue records for the scoped store.
  2. RootCauseAnalyzer turns those into a quantified candidate (using the
     engine's own OOS_HEALTHY_RATIO/OOS_FULL_LOSS_RATIO thresholds for
     confidence), superseding the older, unquantified topology-only
     candidate.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import pandas as pd

from calculation_trace.trace import CalculationTraceBuilder
from graph_rag.calculations.records import Calculation
from graph_rag import config as grconfig
from root_cause.analyzer import RootCauseAnalyzer


@dataclass
class _FakeIngestionRunResult:
    report_df: pd.DataFrame
    calculations: list = field(default_factory=list)


def _make_calc(metric_name, store_id, period_start, output_value, formula, rule_id, version="v1.0"):
    return Calculation(
        metric_name=metric_name,
        project_id="proj1",
        store_id=store_id,
        sku="SKU-A",
        period_start=period_start,
        period_end=period_start,
        formula=formula,
        parameters={},
        business_rule=rule_id,
        business_rule_version=version,
        output_value=output_value,
        lineage=[],
    )


def _fake_result_with_stockout(store_id: str = "17") -> _FakeIngestionRunResult:
    calcs = [
        _make_calc("Baseline", store_id, "2026-09-02", 119.6, "baseline_trailing_window.v1.2", "baseline_trailing_window", "v1.2"),
        _make_calc("Baseline", store_id, "2026-09-03", 119.75, "baseline_trailing_window.v1.2", "baseline_trailing_window", "v1.2"),
        _make_calc("ExpectedSales", store_id, "2026-09-02", 119.6, "expected_sales_baseline_x_trend.v1.0", "expected_sales_baseline_x_trend"),
        _make_calc("ExpectedSales", store_id, "2026-09-03", 119.7, "expected_sales_baseline_x_trend.v1.0", "expected_sales_baseline_x_trend"),
        _make_calc("OSA", store_id, "2026-09-02", 1.0, "osa_percent_actual_over_actual_plus_lost.v1.0", "osa_percent_actual_over_actual_plus_lost"),
        _make_calc("OSA", store_id, "2026-09-03", 0.284, "osa_percent_actual_over_actual_plus_lost.v1.0", "osa_percent_actual_over_actual_plus_lost"),
        _make_calc("LostSalesVolume", store_id, "2026-09-02", 0.0, "lost_sales_volume_shortfall_weighted.v1.0", "lost_sales_volume_shortfall_weighted"),
        _make_calc("LostSalesVolume", store_id, "2026-09-03", 85.73, "lost_sales_volume_shortfall_weighted.v1.0", "lost_sales_volume_shortfall_weighted"),
        _make_calc("LostSalesValue", store_id, "2026-09-02", 0.0, "lost_sales_value_reject_missing_price.v1.0", "lost_sales_value_reject_missing_price"),
        _make_calc("LostSalesValue", store_id, "2026-09-03", 2143.32, "lost_sales_value_reject_missing_price.v1.0", "lost_sales_value_reject_missing_price"),
    ]
    return _FakeIngestionRunResult(report_df=pd.DataFrame(), calculations=calcs)


def test_calculation_trace_includes_real_engine_records_for_the_scoped_store(monkeypatch):
    fake_result = _fake_result_with_stockout(store_id="17")
    monkeypatch.setattr(
        "calculation_trace.trace.resolve_default_source",
        lambda project_id, source_name: ("proj1", "pos"),
    )
    monkeypatch.setattr(
        "calculation_trace.trace.report_cache.get_report",
        lambda project_id, source_name, wait=True: fake_result,
    )

    builder = CalculationTraceBuilder()
    trace = builder.build(sql_data={}, store="17")

    engine_steps = {s["metric"]: s for s in trace if s.get("source") == "calculation_engine"}
    assert set(engine_steps) == {"Baseline", "ExpectedSales", "OSA", "LostSalesVolume", "LostSalesValue"}

    # Scoped to the LATEST period only (2026-09-03, the stockout day) --
    # not diluted by averaging across the whole history.
    osa_step = engine_steps["OSA"]
    assert osa_step["n_records"] == 1
    assert abs(osa_step["result"] - 0.284) < 1e-9

    # LostSalesVolume/LostSalesValue are summed, not averaged.
    assert abs(engine_steps["LostSalesVolume"]["result"] - 85.73) < 1e-9
    assert abs(engine_steps["LostSalesValue"]["result"] - 2143.32) < 1e-9


def test_calculation_trace_scopes_to_the_requested_store_only(monkeypatch):
    calcs = _fake_result_with_stockout(store_id="17").calculations
    calcs += _fake_result_with_stockout(store_id="22").calculations
    fake_result = _FakeIngestionRunResult(report_df=pd.DataFrame(), calculations=calcs)

    monkeypatch.setattr(
        "calculation_trace.trace.resolve_default_source",
        lambda project_id, source_name: ("proj1", "pos"),
    )
    monkeypatch.setattr(
        "calculation_trace.trace.report_cache.get_report",
        lambda project_id, source_name, wait=True: fake_result,
    )

    builder = CalculationTraceBuilder()
    trace = builder.build(sql_data={}, store="22")
    engine_steps = [s for s in trace if s.get("source") == "calculation_engine"]
    for step in engine_steps:
        assert step["scope"] == {"store": "22"}



def test_root_cause_analyzer_does_not_treat_engine_osa_proxy_as_evidence(monkeypatch):
    """The engine's OSA record (Actual / (Actual + Lost)) is a sales-based
    availability proxy, not measured OSA. Even with a very low proxy value in
    the calculation trace, no availability cause may be proposed from it."""
    fake_result = _fake_result_with_stockout(store_id="17")
    monkeypatch.setattr(
        "calculation_trace.trace.resolve_default_source",
        lambda project_id, source_name: ("proj1", "pos"),
    )
    monkeypatch.setattr(
        "calculation_trace.trace.report_cache.get_report",
        lambda project_id, source_name, wait=True: fake_result,
    )

    trace = CalculationTraceBuilder().build(sql_data={}, store="17")   # legacy: all engine records
    assert any(s["metric"] == "OSA" and abs(s["result"] - 0.284) < 1e-9 for s in trace)

    retrieval_result = {
        "results": {
            "sql": {"data": {"sales_change_percent": -71.67}},   # no `availability` evidence
            "graph": {"relationships": []},
            "vector": {"documents": []},
        }
    }

    analysis = RootCauseAnalyzer().analyze(retrieval_result, calculation_trace=trace)

    assert analysis["top_potential_cause"] is None
    assert analysis["status"] == "insufficient_evidence"


def test_root_cause_confidence_comes_from_measured_osa_thresholds():
    retrieval_result = {
        "results": {
            "sql": {
                "data": {"sales_change_percent": -71.67},
                "availability": {
                    "status": "available", "osa": 0.284, "observations": 10,
                    "in_stock_observations": 3, "out_of_stock_observations": 7,
                    "out_of_stock_periods": ["2026-09-03"], "rule": "osa_inventory_in_stock_ratio.v1.0",
                },
            },
        }
    }
    top = RootCauseAnalyzer().analyze(retrieval_result)["top_potential_cause"]
    assert top["grounded_in"] == "inventory_records"
    healthy, full_loss = grconfig.OOS_HEALTHY_RATIO, grconfig.OOS_FULL_LOSS_RATIO
    expected = round(max(0.0, min(1.0, (healthy - 0.284) / (healthy - full_loss))), 2)
    assert abs(top["confidence"] - expected) < 1e-6



def test_topology_and_keyword_hints_alone_never_produce_a_scored_cause(monkeypatch):
    # Graph topology + a business-rule keyword match used to yield a cause with
    # a hard-coded 0.6 confidence. That is knowledge-base context, not evidence
    # about the analysed data, so it must not produce a scored cause.
    monkeypatch.setattr(
        "calculation_trace.trace.resolve_default_source",
        lambda project_id, source_name: (None, None),
    )
    trace = CalculationTraceBuilder().build(sql_data={}, store=None)

    retrieval_result = {
        "results": {
            "sql": {"data": {"sales_change_percent": -71.67}},
            "graph": {"relationships": [{"from": "Metric:OSA", "relationship": "SCOPED_TO", "to": "Store 17"}]},
            "vector": {"documents": [{"title": "osa_percent_actual_over_actual_plus_lost", "content": "..."}]},
        }
    }

    analysis = RootCauseAnalyzer().analyze(retrieval_result, calculation_trace=trace)
    assert analysis["top_potential_cause"] is None
    assert analysis["candidates"] == []
    assert analysis["status"] == "insufficient_evidence"


