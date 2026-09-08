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
    df["lost_sales_volume"] = weight * np.maximum(df["expected_sales"] - df["actual_sales"], 0)
    return df
