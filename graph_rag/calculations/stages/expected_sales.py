"""
Stage 5 — Expected Sales.
Governed by business_rules.rules.EXPECTED_SALES_RULE:
Expected Sales = Baseline Rate of Sale x Trending Index. Never baseline alone.
"""
from __future__ import annotations

import pandas as pd


def run(baseline: pd.DataFrame, trending: pd.DataFrame) -> pd.DataFrame:
    if baseline.empty:
        return pd.DataFrame()

    df = baseline.merge(trending, on=["sku", "as_of_period"], how="left")
    df["trending_index"] = df["trending_index"].fillna(1.0)
    df["expected_sales"] = df["baseline_rate"] * df["trending_index"]
    return df
