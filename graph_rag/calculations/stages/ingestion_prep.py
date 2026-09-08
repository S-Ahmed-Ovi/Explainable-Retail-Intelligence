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
    cols = ["store_id", "sku", "period_start", "period_end", "qty_sold", "revenue"]
    if raw_sales.empty:
        return pd.DataFrame(columns=cols)

    df = raw_sales.copy()
    df["ts"] = pd.to_datetime(df["ts"])
    df["revenue"] = df["qty"] * df.get("sold_price_each", pd.Series(0, index=df.index)).fillna(0)

    period = df["ts"].dt.to_period(period_freq)
    df["period_start"] = period.apply(lambda p: p.start_time.date().isoformat())
    df["period_end"] = period.apply(lambda p: p.end_time.date().isoformat())

    agg = (
        df.groupby(["store_id", "sku", "period_start", "period_end"], as_index=False)
        .agg(qty_sold=("qty", "sum"), revenue=("revenue", "sum"))
    )
    return agg[cols]
