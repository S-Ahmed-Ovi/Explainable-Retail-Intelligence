"""
Stage 6 — Out-of-Stock Detection (graduated).
Governed by business_rules.rules.OOS_DETECTION_RULE. OOS_RATIO_THRESHOLD
drives the binary is_oos ALERT flag; a separate continuous shortfall_weight
(0..1) drives lost-VOLUME math so a ratio of 0.71 vs 0.69 doesn't swing
between "0 lost" and "full shortfall".
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from graph_rag import config
from graph_rag.calculations.stages.eligibility import annotate_eligibility
from graph_rag.calculations.stages.promo_weighting import annotate_promo


def _shortfall_weight(ratio: np.ndarray, healthy: float, full_loss: float) -> np.ndarray:
    band = healthy - full_loss
    if band <= 0:
        return (ratio < healthy).astype(float)
    weight = (healthy - ratio) / band
    return np.clip(weight, 0.0, 1.0)


def run(
    expected_df: pd.DataFrame,
    actual_sales: pd.DataFrame,
    ranging_df: pd.DataFrame | None = None,
    exclusions_df: pd.DataFrame | None = None,
    promotions_df: pd.DataFrame | None = None,
    oos_thresh: float = config.OOS_RATIO_THRESHOLD,
    healthy_ratio: float = config.OOS_HEALTHY_RATIO,
    full_loss_ratio: float = config.OOS_FULL_LOSS_RATIO,
) -> pd.DataFrame:
    if expected_df.empty:
        return expected_df

    df = expected_df.merge(
        actual_sales, left_on=["store_id", "sku", "as_of_period"],
        right_on=["store_id", "sku", "period_start"], how="left",
    )
    df["actual_sales"] = df["qty_sold"].fillna(0)

    ratio = np.where(df["expected_sales"] > 0, df["actual_sales"] / df["expected_sales"], 1.0)
    raw_oos = (ratio < oos_thresh).astype(int)
    raw_weight = _shortfall_weight(ratio, healthy_ratio, full_loss_ratio)

    df = annotate_eligibility(df, ranging_df, exclusions_df)
    df = annotate_promo(df, promotions_df)

    has_baseline = df.get("baseline_status", pd.Series("ok", index=df.index)) == "ok"
    eligible = (
        df["is_ranged"].astype(bool)
        & (~df["is_excluded"].astype(bool))
        & (~df["is_promo_period"].astype(bool))
        & has_baseline
    )
    df["is_oos"] = np.where(eligible, raw_oos, 0)
    df["shortfall_weight"] = np.where(eligible, raw_weight, 0.0)
    df["is_eligible"] = eligible
    return df
