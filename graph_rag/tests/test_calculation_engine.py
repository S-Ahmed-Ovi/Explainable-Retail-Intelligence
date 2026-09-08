"""
Validates the deterministic calculation engine end-to-end: formula
correctness for every metric in the Sales -> ... -> Lost Sales chain, and
that the emitted Calculation records carry correct, walkable lineage
(Architecture Doc Sec. 12) into the (fallback) knowledge graph.

Run with:  python -m pytest graph_rag/tests -v
"""
from __future__ import annotations

import shutil
import tempfile
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from graph_rag.calculations.engine import CalculationEngine
from graph_rag.lineage.graph_builder import GraphBuilder


PROJECT_ID = "test_project"


def _synthetic_sales(days: int = 90, steady_qty: int = 120, store_ids=("17", "18")) -> pd.DataFrame:
    """Two stores selling the same SKU at a steady, identical rate for
    `days` days (so both baselines converge and the trending index -> 1.0),
    then Store 17 has a stockout on the final day (actual drops to 60)."""
    rows = []
    dates = pd.date_range("2026-06-01", periods=days, freq="D")
    for store_id in store_ids:
        for i, d in enumerate(dates):
            qty = steady_qty
            if store_id == "17" and i == days - 1:
                qty = 60  # stockout day
            rows.append({
                "store_id": store_id, "sku": "SKU-1042", "ts": d,
                "qty": qty, "sold_price_each": 10.0,
            })
    return pd.DataFrame(rows)


@pytest.fixture()
def engine_result():
    raw_sales = _synthetic_sales()
    engine = CalculationEngine(PROJECT_ID)
    prices = pd.DataFrame([{"sku": "SKU-1042", "unit_retail_price": 25.0}])
    result = engine.run(raw_sales=raw_sales, product_prices=prices)
    return result


def test_baseline_converges_to_steady_rate(engine_result):
    df = engine_result.report_df
    # On a non-stockout day the baseline should be very close to the
    # steady 120/day rate both stores were selling at.
    last_healthy_row = df[(df["store_id"] == "18")].iloc[-1]
    assert abs(last_healthy_row["expected_sales"] - 120) < 5


def test_lost_sales_volume_formula(engine_result):
    df = engine_result.report_df
    stockout_row = df[(df["store_id"] == "17")].iloc[-1]
    expected = stockout_row["expected_sales"]
    actual = stockout_row["actual_sales"]
    weight = stockout_row["shortfall_weight"]
    assert actual == 60
    # lost_sales_volume must equal shortfall_weight * max(expected-actual, 0) exactly
    assert np.isclose(stockout_row["lost_sales_volume"], weight * max(expected - actual, 0))


def test_osa_percent_formula(engine_result):
    df = engine_result.report_df
    row = df[(df["store_id"] == "17")].iloc[-1]
    denom = row["actual_sales"] + row["lost_sales_volume"]
    expected_osa = row["actual_sales"] / denom if denom > 0 else 1.0
    assert np.isclose(row["osa_percent"], expected_osa)


def test_lost_sales_value_uses_known_price(engine_result):
    df = engine_result.report_df
    row = df[(df["store_id"] == "17")].iloc[-1]
    assert np.isclose(row["lost_sales_value"], row["lost_sales_volume"] * 25.0)


def test_calculation_ids_are_deterministic(engine_result):
    """Re-running the engine on identical input must produce identical
    calculation_ids (idempotent upserts into Neo4j -- Sec. 12 lineage
    integrity depends on this)."""
    raw_sales = _synthetic_sales()
    engine2 = CalculationEngine(PROJECT_ID)
    prices = pd.DataFrame([{"sku": "SKU-1042", "unit_retail_price": 25.0}])
    result2 = engine2.run(raw_sales=raw_sales, product_prices=prices)

    ids_run1 = sorted(c.calculation_id for c in engine_result.calculations)
    ids_run2 = sorted(c.calculation_id for c in result2.calculations)
    assert ids_run1 == ids_run2


def test_lineage_chain_walks_back_to_baseline(engine_result):
    """Mirrors the Sec. 12 worked example: LostSalesVolume -> ... -> Baseline."""
    lsv_calcs = [c for c in engine_result.calculations if c.metric_name == "LostSalesVolume"]
    assert lsv_calcs, "expected at least one LostSalesVolume calculation"

    tmpdir = Path(tempfile.mkdtemp())
    try:
        import graph_rag.config as config
        config.NEO4J_FALLBACK_PATH = tmpdir / "graph.json"
        with GraphBuilder(PROJECT_ID) as graph:
            graph.upsert_calculations(engine_result.calculations)
            target = lsv_calcs[0]
            chain = graph.walk_lineage(target.calculation_id)
            metric_names = {node.get("metric_name") for node in chain}
            assert "LostSalesVolume" in metric_names
            assert "ExpectedSales" in metric_names or "LSM" in metric_names
            assert "Baseline" in metric_names
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)


def test_no_negative_lost_sales(engine_result):
    df = engine_result.report_df
    assert (df["lost_sales_volume"] >= 0).all()


def test_osa_bounded_zero_to_one(engine_result):
    df = engine_result.report_df
    assert (df["osa_percent"] >= 0).all() and (df["osa_percent"] <= 1.0001).all()
