"""
Edge-case tests for the three calculation-correctness fixes:

1. Baseline leakage (baseline.py) — a period's baseline must never depend
   on that period's own (or a later period's) corrected_qty.
2. Outlier correction look-ahead (corrected_sales.py) — a period's
   is_outlier/corrected_qty must never depend on a *later* period's value.
3. Trending index collapse (trending.py) — per-store trending_index must
   be preserved, not averaged back down to ~1 across the peer group.

Run with:  python -m pytest graph_rag/tests/test_calculation_fixes.py -v
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from graph_rag.calculations.stages import baseline, corrected_sales, trending
from retrieval.sql.retriever import SQLRetriever


def _corrected_df(store_id: str, sku: str, qtys: list[float]) -> pd.DataFrame:
    dates = pd.date_range("2026-01-01", periods=len(qtys), freq="D")
    return pd.DataFrame({
        "store_id": store_id,
        "sku": sku,
        "period_start": dates,
        "period_end": dates,
        "qty_sold": qtys,
        "is_outlier": 0,
        "corrected_qty": qtys,
    })


# ── 1. Baseline leakage ──────────────────────────────────────────────────

def test_baseline_does_not_depend_on_current_or_future_period():
    qtys_a = [10, 10, 10, 10, 10, 999]  # spike only on the LAST day
    qtys_b = [10, 10, 10, 10, 10, 10]   # identical except the last day
    df_a = _corrected_df("1", "SKU-A", qtys_a)
    df_b = _corrected_df("1", "SKU-A", qtys_b)

    out_a = baseline.run(df_a, window=5, min_periods=1)
    out_b = baseline.run(df_b, window=5, min_periods=1)

    # Every period BEFORE the spike must produce an identical baseline
    # whether or not that future spike ever happens. (The very first
    # period has no prior history in either series, so it legitimately
    # falls back to that period's own value in both — hence equal_nan.)
    early_a = out_a.iloc[:-1]["baseline_rate"].to_numpy()
    early_b = out_b.iloc[:-1]["baseline_rate"].to_numpy()
    assert np.allclose(early_a, early_b, equal_nan=True)

    # And the baseline for the LAST period (which the 999 spike belongs
    # to) must also be unaffected by that same period's own value — it
    # should just reflect the preceding steady 10s, not the spike itself.
    assert abs(out_a.iloc[-1]["baseline_rate"] - 10) < 1e-9


def test_baseline_first_period_reports_insufficient_history_not_leaked_self_value():
    # A store/SKU's very first observed period, with no peers to blend
    # toward either, has no honest way to form a baseline. The engine must
    # NOT fall back to that same period's own actual value as its
    # "baseline" -- doing so is current-actual-as-current-baseline
    # look-ahead leakage (it would trivially force OSA=100%/zero lost
    # sales for that row by construction, not by evidence). It should
    # instead surface an explicit insufficient_history status.
    df = _corrected_df("1", "SKU-A", [50])
    out = baseline.run(df, window=5, min_periods=1)
    assert pd.isna(out.iloc[0]["baseline_rate"])
    assert out.iloc[0]["baseline_status"] == "insufficient_history"


# ── 2. Outlier correction look-ahead ─────────────────────────────────────

def test_outlier_detection_is_causal_not_look_ahead():
    # A single huge future spike must not retroactively change whether
    # earlier, perfectly normal periods get flagged/replaced.
    qtys_with_future_spike = [10, 11, 9, 10, 10, 500]
    qtys_without_spike = [10, 11, 9, 10, 10, 10]

    df_spike = pd.DataFrame({
        "store_id": "1", "sku": "SKU-A",
        "period_start": pd.date_range("2026-01-01", periods=6, freq="D"),
        "period_end": pd.date_range("2026-01-01", periods=6, freq="D"),
        "qty_sold": qtys_with_future_spike,
    })
    df_clean = pd.DataFrame({
        "store_id": "1", "sku": "SKU-A",
        "period_start": pd.date_range("2026-01-01", periods=6, freq="D"),
        "period_end": pd.date_range("2026-01-01", periods=6, freq="D"),
        "qty_sold": qtys_without_spike,
    })

    out_spike = corrected_sales.run(df_spike, z_thresh=2.5, min_periods=3)
    out_clean = corrected_sales.run(df_clean, z_thresh=2.5, min_periods=3)

    # Periods 0..4 (everything before the spike) must be identical whether
    # or not the spike ever occurs at period 5.
    cols = ["is_outlier", "corrected_qty"]
    assert out_spike.iloc[:5][cols].reset_index(drop=True).equals(
        out_clean.iloc[:5][cols].reset_index(drop=True)
    )


def test_outlier_replacement_uses_only_prior_median():
    qtys = [8, 12, 9, 11, 500]
    df = pd.DataFrame({
        "store_id": "1", "sku": "SKU-A",
        "period_start": pd.date_range("2026-01-01", periods=5, freq="D"),
        "period_end": pd.date_range("2026-01-01", periods=5, freq="D"),
        "qty_sold": qtys,
    })
    out = corrected_sales.run(df, z_thresh=2.5, min_periods=3)
    last = out.iloc[-1]
    assert last["is_outlier"] == 1
    # Replacement value must be the median of the PRIOR periods only
    # (8, 12, 9, 11 -> 10), not a median computed with the spike itself
    # included (which would pull the "correction" upward).
    assert last["corrected_qty"] == 10


# ── 3. Trending index collapse ───────────────────────────────────────────

def test_trending_index_preserves_per_store_signal():
    # Two stores, same SKU, same period: store "hot" sells 2x its peer.
    baseline_df = pd.DataFrame([
        {"store_id": "hot", "sku": "SKU-A", "as_of_period": "2026-01-10", "baseline_rate": 20.0},
        {"store_id": "cold", "sku": "SKU-A", "as_of_period": "2026-01-10", "baseline_rate": 10.0},
    ])
    out = trending.run(baseline_df)

    hot_idx = out[out["store_id"] == "hot"]["trending_index"].iloc[0]
    cold_idx = out[out["store_id"] == "cold"]["trending_index"].iloc[0]

    # peer average is 15 -> hot should trend above 1, cold below 1.
    assert hot_idx > 1.0
    assert cold_idx < 1.0
    # Critically: the two stores must NOT have been collapsed to the same
    # (~1.0) value, which is what the pre-fix groupby(...).mean() did.
    assert not np.isclose(hot_idx, cold_idx)
    assert np.isclose(hot_idx, 20.0 / 15.0)
    assert np.isclose(cold_idx, 10.0 / 15.0)


# ── 4. Outlier detection with zero prior variance ────────────────────────

def test_outlier_flagged_when_prior_history_has_zero_variance():
    # Four identical periods, then an obvious spike. std(prior) == 0 means
    # a z-score can't be computed, but the spike must still be caught
    # rather than silently passed through untrimmed.
    qtys = [10, 10, 10, 10, 500]
    df = pd.DataFrame({
        "store_id": "1", "sku": "SKU-A",
        "period_start": pd.date_range("2026-01-01", periods=5, freq="D"),
        "period_end": pd.date_range("2026-01-01", periods=5, freq="D"),
        "qty_sold": qtys,
    })
    out = corrected_sales.run(df, z_thresh=2.5, min_periods=3)
    last = out.iloc[-1]
    assert last["is_outlier"] == 1
    assert last["corrected_qty"] == 10


# ── 5. Period-over-period comparison (SQLRetriever) ──────────────────────

def test_period_over_period_compares_latest_vs_immediately_prior_period(monkeypatch):
    # Five periods of data, most recent bumped up. The comparison must use
    # only the last two periods (100 vs 130), not split the whole 5-period
    # range in half.
    report_df = pd.DataFrame({
        "store_id": ["1"] * 5,
        "period_start": pd.date_range("2026-01-01", periods=5, freq="D").astype(str),
        "actual_sales": [100.0, 100.0, 100.0, 100.0, 130.0],
    })

    class _FakeResult:
        def __init__(self, df):
            self.report_df = df

    monkeypatch.setattr(
        "retrieval.sql.retriever.resolve_default_source",
        lambda project_id, source_name: ("proj", "source"),
    )
    monkeypatch.setattr(
        "retrieval.sql.retriever.report_cache.get_report",
        lambda project_id, source_name: _FakeResult(report_df),
    )

    result = SQLRetriever().retrieve(store="1")
    assert result["status"] == "live"
    assert result["data"]["sales"] == 130.0
    assert result["data"]["previous_sales"] == 100.0
    assert np.isclose(result["data"]["sales_change_percent"], 30.0)
