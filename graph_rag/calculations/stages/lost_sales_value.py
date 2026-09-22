"""
Stage 9 — Lost Sales Value.
Governed by business_rules.rules.LOST_SALES_VALUE_RULE: missing/zero retail
price is rejected and surfaced as NULL, never silently defaulted to zero.
"""
from __future__ import annotations

import numpy as np
import pandas as pd


def run(scored_df: pd.DataFrame, product_prices: pd.DataFrame) -> pd.DataFrame:
    if scored_df.empty:
        return scored_df

    merged = scored_df.merge(product_prices, on="sku", how="left")
    missing_price = merged["unit_retail_price"].isna() & (merged["lost_sales_volume"] > 0)
    n_missing = int(missing_price.sum())

    merged["lost_sales_value"] = np.where(
        merged["unit_retail_price"].notna(),
        merged["lost_sales_volume"] * merged["unit_retail_price"],
        np.nan,
    )
    # `merged` may already carry a `period_start` column inherited from the
    # oos_detection merge (actual_sales joined on period_start == as_of_period).
    # That duplicate must be dropped before renaming as_of_period, or pandas
    # silently creates two columns sharing the label "period_start" and any
    # single-column lookup (row["period_start"]) returns a Series, not a
    # scalar. as_of_period is the authoritative period key going forward.
    if "period_start" in merged.columns:
        merged = merged.drop(columns=["period_start"])
    merged = merged.rename(columns={"unit_retail_price": "retail_price", "as_of_period": "period_start"})

    if n_missing:
        print(f"stage9: WARNING -- {n_missing} rows have lost sales but no retail "
              f"price in the mapped Product source; lost_sales_value left NULL "
              f"(reject-and-surface rule, never defaulted to zero).")

    keep = ["store_id", "sku", "period_start", "expected_sales", "actual_sales",
            "is_oos", "shortfall_weight", "lost_sales_volume", "osa_percent",
            "retail_price", "lost_sales_value"]
    return merged[[c for c in keep if c in merged.columns]]
