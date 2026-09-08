"""
Marks rows that fall inside a promotion window so OOS detection can
suppress false-positive OOS flags there. A promo-driven demand spike must
never be mistaken for an availability change; the baseline (built from
non-promo periods) understates expected demand during a promo, so a
'normal' promo week can otherwise look like a shortfall. This never changes
a number — it only prevents a false positive.
"""
from __future__ import annotations

import pandas as pd


def annotate_promo(df: pd.DataFrame, promotions_df: pd.DataFrame | None = None) -> pd.DataFrame:
    out = df.copy()
    out["is_promo_period"] = False
    if out.empty or promotions_df is None or promotions_df.empty:
        return out

    period_col = "as_of_period" if "as_of_period" in out.columns else "period_start"
    periods = pd.to_datetime(out[period_col])
    sid = out["store_id"].astype(str)
    sku = out["sku"].astype(str)

    for _, p in promotions_df.iterrows():
        start = pd.to_datetime(p.get("promo_start"), errors="coerce")
        end = pd.to_datetime(p.get("promo_end"), errors="coerce")
        if pd.isna(start) or pd.isna(end):
            continue
        in_window = (periods >= start) & (periods <= end)
        if pd.notna(p.get("store_id")):
            in_window &= sid == str(p["store_id"])
        if pd.notna(p.get("sku")):
            in_window &= sku == str(p["sku"])
        out.loc[in_window, "is_promo_period"] = True

    return out
