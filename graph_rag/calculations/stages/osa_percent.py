"""
Stage 8 — On-Shelf Availability %.
Governed by business_rules.rules.OSA_PERCENT_RULE:
Actual Sales / (Actual Sales + Lost Sales Volume); 1.0 when denominator is 0.
"""
from __future__ import annotations

import numpy as np
import pandas as pd


def run(df: pd.DataFrame) -> pd.DataFrame:
    if df.empty:
        return df
    df = df.copy()
    denom = df["actual_sales"] + df["lost_sales_volume"]
    df["osa_percent"] = np.where(denom > 0, df["actual_sales"] / denom, 1.0)
    return df
