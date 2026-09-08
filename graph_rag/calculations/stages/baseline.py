"""
Stage 3 — Baseline Rate of Sale.
Governed by business_rules.rules.BASELINE_RULE: a linearly recency-weighted
trailing average over the approved window, blended toward the cross-store
peer average when a store/SKU has too little of its own history.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from graph_rag import config


def _self_weighted_baseline(g: pd.DataFrame, window: int) -> list[dict]:
    rows = []
    for i in range(len(g)):
        window_slice = g.iloc[max(0, i - window + 1): i + 1]
        weights = np.arange(1, len(window_slice) + 1)
        baseline = np.average(window_slice["corrected_qty"], weights=weights)
        rows.append({
            "store_id": g.loc[i, "store_id"], "sku": g.loc[i, "sku"],
            "as_of_period": g.loc[i, "period_start"].date().isoformat(),
            "baseline_rate": baseline,
            "n_periods_seen": i + 1,
        })
    return rows


def run(corrected: pd.DataFrame, window: int = config.BASELINE_WINDOW_PERIODS,
        min_periods: int = config.MIN_PERIODS_FOR_BASELINE) -> pd.DataFrame:
    if corrected.empty:
        return corrected

    df = corrected.copy()
    df["period_start"] = pd.to_datetime(df["period_start"])
    df = df.sort_values(["store_id", "sku", "period_start"])

    rows: list[dict] = []
    for (_store_id, _sku), g in df.groupby(["store_id", "sku"]):
        rows.extend(_self_weighted_baseline(g.reset_index(drop=True), window))
    out = pd.DataFrame(rows)
    if out.empty:
        return out

    short = out["n_periods_seen"] < min_periods
    if short.any():
        peer_avg = out.groupby(["sku", "as_of_period"])["baseline_rate"].transform("mean")
        out.loc[short, "baseline_rate"] = peer_avg[short].where(
            peer_avg[short].notna(), out.loc[short, "baseline_rate"]
        )

    return out.drop(columns=["n_periods_seen"])
