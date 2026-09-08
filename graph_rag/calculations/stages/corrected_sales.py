"""
Stage 2 — Corrected Sales.
Governed by business_rules.rules.OUTLIER_CORRECTION_RULE. Only trims
HIGH-side spikes (z > +threshold) — a legitimate zero-sales day for a
slow-moving item is normal at daily granularity and must not be treated as
an outlier, or the baseline would be inflated and manufacture false
out-of-stock signals downstream (see rule docstring for the full reasoning).
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from graph_rag import config


def _trim_group(g: pd.DataFrame, z_thresh: float, min_periods: int) -> pd.DataFrame:
    if len(g) < min_periods:
        g["is_outlier"] = 0
        g["corrected_qty"] = g["qty_sold"]
        return g
    mean, std = g["qty_sold"].mean(), g["qty_sold"].std(ddof=0)
    if std == 0 or np.isnan(std):
        g["is_outlier"] = 0
        g["corrected_qty"] = g["qty_sold"]
        return g
    z = (g["qty_sold"] - mean) / std
    g["is_outlier"] = (z > z_thresh).astype(int)
    median = g["qty_sold"].median()
    g["corrected_qty"] = np.where(g["is_outlier"] == 1, median, g["qty_sold"])
    return g


def run(period_sales: pd.DataFrame, z_thresh: float = config.Z_SCORE_OUTLIER_THRESHOLD,
        min_periods: int = config.MIN_PERIODS_FOR_BASELINE) -> pd.DataFrame:
    if period_sales.empty:
        return period_sales

    df = period_sales.copy()
    df = df.groupby(["store_id", "sku"], group_keys=False)[df.columns].apply(
        lambda g: _trim_group(g.reset_index(drop=True), z_thresh, min_periods)
    )
    return df[["store_id", "sku", "period_start", "period_end", "qty_sold", "is_outlier", "corrected_qty"]]
