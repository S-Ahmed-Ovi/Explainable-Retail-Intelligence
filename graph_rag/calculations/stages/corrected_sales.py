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
    # Causal (expanding, prior-periods-only) outlier detection: a period's
    # z-score, and the median used to replace it, must come only from
    # periods strictly BEFORE it. Using the whole history's mean/std (as
    # before) lets periods that haven't happened yet influence whether an
    # earlier period gets flagged — look-ahead leakage that a live/online
    # system could never actually have had access to.
    qty = g["qty_sold"].reset_index(drop=True)
    is_outlier = np.zeros(len(qty), dtype=int)
    corrected = qty.to_numpy(dtype=float).copy()

    for i in range(len(qty)):
        history = qty.iloc[:i]
        if len(history) < min_periods:
            continue
        mean, std = history.mean(), history.std(ddof=0)
        if std == 0 or np.isnan(std):
            # Zero variance in the prior history (e.g. a perfectly steady
            # run of identical values) means a z-score can't be computed,
            # but a value that jumps well above that constant history is
            # still an obvious high-side spike -- it just can't be
            # evaluated on a std-dev scale. Fall back to a simple
            # magnitude check against the (non-zero) constant mean so
            # these spikes aren't silently let through untrimmed.
            if mean > 0 and qty.iloc[i] > mean * z_thresh:
                is_outlier[i] = 1
                corrected[i] = history.median()
            continue
        z = (qty.iloc[i] - mean) / std
        if z > z_thresh:
            is_outlier[i] = 1
            corrected[i] = history.median()

    g = g.copy()
    g["is_outlier"] = is_outlier
    g["corrected_qty"] = corrected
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
