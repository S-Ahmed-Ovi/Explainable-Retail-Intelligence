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
        # Window ends BEFORE the current period — a period's own baseline
        # must never be computed from itself (or from any later period),
        # or the baseline "predicts" the very demand it's being compared
        # against downstream (look-ahead leakage).
        window_slice = g.iloc[max(0, i - window): i]
        if window_slice.empty:
            # No prior history at all (first period ever seen for this
            # store/SKU): no self-baseline can be formed yet. Leave NaN so
            # the peer-group blend below (or, failing that, an explicit
            # data-quality gap) is the source of truth instead of quietly
            # reusing the current period's own value.
            baseline = np.nan
        else:
            weights = np.arange(1, len(window_slice) + 1)
            baseline = np.average(window_slice["corrected_qty"], weights=weights)
        rows.append({
            "store_id": g.loc[i, "store_id"], "sku": g.loc[i, "sku"],
            "as_of_period": g.loc[i, "period_start"].date().isoformat(),
            "baseline_rate": baseline,
            "n_periods_seen": len(window_slice),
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

    # Cold start, no leakage allowed: a store/SKU's very first observed
    # period has neither prior self-history nor (if every peer is equally
    # new) a peer average to blend toward. Earlier code used to fall back
    # to that SAME period's own corrected_qty as its baseline -- i.e.
    # "current actual -> current baseline" -- which is exactly the
    # look-ahead leakage rule #23 in the audit prohibits: it would make
    # Expected Sales trivially equal Actual Sales for that row (OSA=100%,
    # zero lost sales) by construction, not by evidence, and it would be
    # indistinguishable downstream from a row with a real, honest
    # baseline. Instead we leave baseline_rate as NaN and flag the reason
    # explicitly via a `baseline_status` column so every downstream stage
    # (and the evidence layer / LLM) can see "insufficient_history" rather
    # than silently getting a fabricated number.
    out["baseline_status"] = np.where(out["baseline_rate"].notna(), "ok", "insufficient_history")

    return out.drop(columns=["n_periods_seen"])
