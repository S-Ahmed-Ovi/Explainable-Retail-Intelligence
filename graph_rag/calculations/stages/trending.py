"""
Stage 4 — Trending Index.
Governed by business_rules.rules.TRENDING_INDEX_RULE: a SKU's baseline
relative to its cross-store peer-group average baseline for the same
period. Captures demand momentum shared across stores.
"""
from __future__ import annotations

import numpy as np
import pandas as pd


def run(baseline: pd.DataFrame) -> pd.DataFrame:
    if baseline.empty:
        return baseline

    df = baseline.copy()
    peer_avg = (
        df.groupby(["sku", "as_of_period"])["baseline_rate"]
        .mean()
        .reset_index()
        .rename(columns={"baseline_rate": "peer_avg_baseline"})
    )
    merged = df.merge(peer_avg, on=["sku", "as_of_period"])
    merged["trending_index"] = np.where(
        merged["peer_avg_baseline"] > 0,
        merged["baseline_rate"] / merged["peer_avg_baseline"],
        1.0,
    )
    # Keep this store's own trending_index — do NOT re-average back over
    # the peer group here. Averaging a store's (baseline / peer_avg) ratio
    # across all stores for a sku/period collapses the index to ~1 for
    # every store (each store's own contribution to the peer average
    # cancels itself out), destroying the store-level momentum signal the
    # rule exists to capture.
    return merged[["store_id", "sku", "as_of_period", "trending_index"]]
