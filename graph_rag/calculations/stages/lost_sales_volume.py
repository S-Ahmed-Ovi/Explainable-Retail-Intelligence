"""
Stage 7 — Lost Sales Volume.
Governed by business_rules.rules.LOST_SALES_VOLUME_RULE:
shortfall_weight x max(Expected Sales - Actual Sales, 0).
"""
from __future__ import annotations

import numpy as np
import pandas as pd


def run(oos_df: pd.DataFrame) -> pd.DataFrame:
    if oos_df.empty:
        return oos_df
    df = oos_df.copy()
    weight = df["shortfall_weight"] if "shortfall_weight" in df.columns else df["is_oos"].astype(float)
    shortfall = np.maximum(df["expected_sales"].fillna(0) - df["actual_sales"], 0)
    # weight is already 0 for ineligible rows (unranged/excluded/promo/
    # insufficient_history -- see oos_detection.py), but expected_sales can
    # itself be NaN for insufficient_history rows; fillna(0) above only
    # protects the shortfall math, weight==0 makes the row's contribution
    # exactly 0 rather than NaN either way.
    df["lost_sales_volume"] = weight * shortfall
    return df
