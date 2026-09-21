"""
Stage 5 — Expected Sales.
Governed by business_rules.rules.EXPECTED_SALES_RULE:
Expected Sales = Baseline Rate of Sale x Trending Index. Never baseline alone.
"""
from __future__ import annotations

import numpy as np
import pandas as pd


def run(baseline: pd.DataFrame, trending: pd.DataFrame) -> pd.DataFrame:
    if baseline.empty:
        return pd.DataFrame()

    # trending is now per (store_id, sku, as_of_period) — merge on all
    # three keys so each store keeps its own trending_index instead of a
    # sku/period value being broadcast across every store.
    df = baseline.merge(trending, on=["store_id", "sku", "as_of_period"], how="left")
    df["trending_index"] = df["trending_index"].fillna(1.0)
    df["expected_sales"] = df["baseline_rate"] * df["trending_index"]
    # baseline_rate is NaN exactly when baseline.run() marked this row
    # "insufficient_history" (cold start, no leakage fallback). Propagate
    # that status rather than let a NaN expected_sales silently become a
    # NaN/0 OOS or lost-sales figure a few stages downstream with no
    # explanation attached.
    if "baseline_status" not in df.columns:
        df["baseline_status"] = np.where(df["expected_sales"].notna(), "ok", "insufficient_history")
    return df
