"""
Stage 1 — Ingestion Prep.
Aggregates raw POS sales rows (store_id, sku, ts, qty, sold_price_each) into
one row per (store, sku, period). Pure transform: input is whatever
db_project pulled from the customer's mapped Sales table (graph_rag.schema),
output feeds every downstream stage.
"""
from __future__ import annotations

import pandas as pd

from graph_rag import config


def run(raw_sales: pd.DataFrame, period_freq: str = config.PERIOD_FREQ) -> pd.DataFrame:
    cols = ["store_id", "sku", "period_start", "period_end", "qty_sold", "revenue", "priced_qty"]
    if raw_sales.empty:
        return pd.DataFrame(columns=cols)

    df = raw_sales.copy()
    df["ts"] = pd.to_datetime(df["ts"])
    # DB drivers return DECIMAL columns as decimal.Decimal objects -- coerce
    # both to plain numbers so sums/products are well-defined.
    df["qty"] = pd.to_numeric(df["qty"], errors="coerce")
    price = pd.to_numeric(df["sold_price_each"], errors="coerce") if "sold_price_each" in df.columns \
        else pd.Series(float("nan"), index=df.index)
    df["revenue"] = df["qty"] * price.fillna(0)
    # How much of the quantity actually carried a price. Revenue is only a
    # trustworthy figure where this equals qty_sold; otherwise it's understated
    # (missing price is treated as 0 above) and must be reported as partial.
    df["priced_qty"] = df["qty"].where(price.notna(), 0.0)

    period = df["ts"].dt.to_period(period_freq)
    df["period_start"] = period.apply(lambda p: p.start_time.date().isoformat())
    df["period_end"] = period.apply(lambda p: p.end_time.date().isoformat())

    agg = (
        df.groupby(["store_id", "sku", "period_start", "period_end"], as_index=False)
        .agg(qty_sold=("qty", "sum"), revenue=("revenue", "sum"), priced_qty=("priced_qty", "sum"))
    )
    return agg[cols]
