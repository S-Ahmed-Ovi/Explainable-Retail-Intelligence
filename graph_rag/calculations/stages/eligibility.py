"""
Determines which (store, sku, period) rows are ELIGIBLE for an OOS signal.
Never treat zero sales as OOS for an item that isn't ranged at that store,
and never flag a period inside a recorded closure/disruption exclusion
window. Only produces boolean flags — never changes a numeric result.

Unlike the impulse_lsm reference (which read `raw_ranging` /
`adjustment_exclusions` from its own local SQLite db), this version accepts
the equivalent data as DataFrames, since in graph_rag those tables live in
the *customer's* database and are pulled in via db_project + the schema
mapping, not a bespoke local store (Architectural Rule #2: don't duplicate
connection logic).
"""
from __future__ import annotations

import pandas as pd


def annotate_eligibility(
    df: pd.DataFrame,
    ranging_df: pd.DataFrame | None = None,
    exclusions_df: pd.DataFrame | None = None,
) -> pd.DataFrame:
    if df.empty:
        df = df.copy()
        df["is_ranged"] = []
        df["is_excluded"] = []
        return df

    period_col = "as_of_period" if "as_of_period" in df.columns else "period_start"
    out = df.copy()
    out["_sid"] = out["store_id"].astype(str)
    out["_sku"] = out["sku"].astype(str)

    # --- Ranging ---
    if ranging_df is not None and not ranging_df.empty:
        active = ranging_df[ranging_df.get("is_active", 1).astype(bool)] if "is_active" in ranging_df.columns else ranging_df
        pairs = set(zip(active["store_id"].astype(str), active["sku"].astype(str)))
        out["is_ranged"] = [(sid, sku) in pairs for sid, sku in zip(out["_sid"], out["_sku"])]
    else:
        # No ranging feed available -> can't prove unranged, don't block anything.
        out["is_ranged"] = True

    # --- Exclusions (closures / disruptions) ---
    out["is_excluded"] = False
    if exclusions_df is not None and not exclusions_df.empty:
        periods = pd.to_datetime(out[period_col])
        for _, ex in exclusions_df.iterrows():
            start = pd.to_datetime(ex.get("period_start"), errors="coerce")
            end = pd.to_datetime(ex.get("period_end"), errors="coerce")
            if pd.isna(start) or pd.isna(end):
                continue
            in_window = (periods >= start) & (periods <= end)
            if pd.notna(ex.get("store_id")):
                in_window &= out["_sid"] == str(ex["store_id"])
            if pd.notna(ex.get("sku")):
                in_window &= out["_sku"] == str(ex["sku"])
            out.loc[in_window, "is_excluded"] = True

    return out.drop(columns=["_sid", "_sku"])
