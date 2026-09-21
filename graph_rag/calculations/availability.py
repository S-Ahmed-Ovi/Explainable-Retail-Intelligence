"""
graph_rag/calculations/availability.py

Measured On-Shelf Availability (OSA) -- computed ONLY from real inventory
records, never inferred from sales.

Why this exists
---------------
The calculation engine's `osa_percent` column (stages/osa_percent.py) is
Actual Sales / (Actual Sales + Lost Sales Volume). Lost Sales Volume itself is
derived from a *sales shortfall vs. a demand baseline*, so that number is a
sales-based availability PROXY -- graph_rag/business_rules/data_dictionary.py
says so explicitly ("never 'measured OSA'"). A drop in sales can equally be low
demand, so presenting that proxy to a user as "OSA declined from 30.9% to
28.9%" states something the connected data never verified.

This module is the only source of a factual OSA figure for the chat pipeline:

    OSA = in-stock observations / total observations
    (an observation = one store x SKU x snapshot-date inventory record;
     "in stock" = on-hand quantity > 0)

If the connected data has no inventory records for the requested scope this
returns an explicit "unavailable" result -- with the reason and the data that
would be required -- instead of a number.
"""
from __future__ import annotations

from typing import Any, Optional

import pandas as pd

from graph_rag.business_rules import rules as br

# What a user must provide for OSA to be calculable. Shown verbatim in the
# "cannot be determined" answer, so keep it plain-language.
REQUIRED_DATA = [
    "An inventory / stock table with one record per store, product and date "
    "(a stock snapshot).",
    "On-hand quantity (or an in-stock / out-of-stock flag) on each record, so "
    "'available' vs 'out of stock' is observed rather than guessed.",
    "The same store and product identifiers (store id, SKU) that the sales "
    "table uses, so the two can be matched.",
]


def unavailable(reason: str, *, code: str, tables_found: Optional[list[str]] = None,
                detail: Optional[str] = None) -> dict[str, Any]:
    """The one canonical 'OSA cannot be determined' payload."""
    return {
        "status": "unavailable",
        "code": code,
        "reason": reason,
        "detail": detail,
        "tables_found": tables_found or [],
        "required_data": list(REQUIRED_DATA),
        "osa": None,
        "rule": br.INVENTORY_OSA_RULE.full_id,
    }


def _prepare(inventory_df: pd.DataFrame, store: Optional[str], sku: Optional[str]) -> pd.DataFrame:
    df = inventory_df.copy()
    df["store_id"] = df["store_id"].astype(str)
    df["sku"] = df["sku"].astype(str)
    if store:
        df = df[df["store_id"] == str(store)]
    if sku:
        df = df[df["sku"].str.upper() == str(sku).upper()]
    return df


def compute_osa(
    inventory_df: Optional[pd.DataFrame],
    period_sales_df: Optional[pd.DataFrame] = None,
    *,
    store: Optional[str] = None,
    sku: Optional[str] = None,
    tables_found: Optional[list[str]] = None,
) -> dict[str, Any]:
    """Measured OSA for the requested scope, or an 'unavailable' payload.

    `inventory_df` columns: store_id, sku, period_start (ISO date), on_hand_qty.
    `period_sales_df` columns: store_id, sku, period_start, qty_sold (optional;
    only used to contrast sales on in-stock vs out-of-stock days).
    """
    if inventory_df is None or inventory_df.empty:
        return unavailable(
            "No inventory / stock records are available in the connected data.",
            code="no_inventory_data",
            tables_found=tables_found,
        )

    df = _prepare(inventory_df, store, sku)
    if df.empty:
        scope = " / ".join(x for x in (f"store {store}" if store else "", f"product {sku}" if sku else "") if x)
        return unavailable(
            f"The inventory data has no records for {scope or 'the requested scope'}.",
            code="no_inventory_rows_in_scope",
            tables_found=tables_found,
        )

    df["on_hand_qty"] = pd.to_numeric(df["on_hand_qty"], errors="coerce")
    df = df.dropna(subset=["on_hand_qty"])
    if df.empty:
        return unavailable(
            "The inventory records have no usable on-hand quantities.",
            code="no_usable_on_hand",
            tables_found=tables_found,
        )

    # One observation per (store, sku, date): keep the last one recorded.
    df = df.sort_values("period_start").drop_duplicates(["store_id", "sku", "period_start"], keep="last")
    df["in_stock"] = df["on_hand_qty"] > 0

    observations = int(len(df))
    in_stock = int(df["in_stock"].sum())
    osa = in_stock / observations

    by_period = (
        df.groupby("period_start")
        .agg(observations=("in_stock", "size"), in_stock=("in_stock", "sum"), on_hand_qty=("on_hand_qty", "sum"))
        .reset_index()
        .sort_values("period_start")
    )
    by_period["osa"] = by_period["in_stock"] / by_period["observations"]
    by_period_rows = [
        {
            "period": str(r["period_start"]),
            "osa": float(r["osa"]),
            "in_stock": int(r["in_stock"]),
            "observations": int(r["observations"]),
            "on_hand_qty": float(r["on_hand_qty"]),
        }
        for _, r in by_period.iterrows()
    ]

    oos_dates = sorted(str(d) for d in df.loc[~df["in_stock"], "period_start"].unique())

    result: dict[str, Any] = {
        "status": "available",
        "osa": float(osa),
        "in_stock_observations": in_stock,
        "observations": observations,
        "out_of_stock_observations": observations - in_stock,
        "first_period": str(by_period["period_start"].iloc[0]),
        "last_period": str(by_period["period_start"].iloc[-1]),
        "out_of_stock_periods": oos_dates,
        "store_sku_pairs": int(df[["store_id", "sku"]].drop_duplicates().shape[0]),
        "by_period": by_period_rows,
        "formula": "in_stock_observations / total_observations",
        "rule": br.INVENTORY_OSA_RULE.full_id,
        "source": "inventory records (on_hand_qty > 0)",
        "tables_found": tables_found or [],
    }

    # Contrast sales on in-stock vs out-of-stock observations -- a factual
    # association from the data, not a causal claim.
    if period_sales_df is not None and not period_sales_df.empty:
        sales = period_sales_df.copy()
        sales["store_id"] = sales["store_id"].astype(str)
        sales["sku"] = sales["sku"].astype(str)
        sales = sales[["store_id", "sku", "period_start", "qty_sold"]]
        sales["period_start"] = sales["period_start"].astype(str)
        merged = df[["store_id", "sku", "period_start", "in_stock"]].copy()
        merged["period_start"] = merged["period_start"].astype(str)
        merged = merged.merge(sales, on=["store_id", "sku", "period_start"], how="left")
        # An inventory day with no sales row means nothing sold that day.
        merged["qty_sold"] = merged["qty_sold"].fillna(0.0)
        in_days = merged[merged["in_stock"]]
        out_days = merged[~merged["in_stock"]]
        if not in_days.empty and not out_days.empty:
            result["avg_units_when_in_stock"] = float(in_days["qty_sold"].mean())
            result["avg_units_when_out_of_stock"] = float(out_days["qty_sold"].mean())

    return result


def osa_by_store(
    inventory_df: Optional[pd.DataFrame],
    *,
    sku: Optional[str] = None,
    tables_found: Optional[list[str]] = None,
) -> dict[str, Any]:
    """Measured OSA per store (for ranking questions). Same rule as compute_osa."""
    if inventory_df is None or inventory_df.empty:
        return unavailable(
            "No inventory / stock records are available in the connected data.",
            code="no_inventory_data",
            tables_found=tables_found,
        )
    df = _prepare(inventory_df, None, sku)
    df["on_hand_qty"] = pd.to_numeric(df["on_hand_qty"], errors="coerce")
    df = df.dropna(subset=["on_hand_qty"])
    if df.empty:
        return unavailable(
            "The inventory data has no usable records for the requested scope.",
            code="no_inventory_rows_in_scope",
            tables_found=tables_found,
        )
    df = df.sort_values("period_start").drop_duplicates(["store_id", "sku", "period_start"], keep="last")
    df["in_stock"] = df["on_hand_qty"] > 0
    grouped = df.groupby("store_id")["in_stock"].agg(["sum", "size"]).reset_index()
    grouped["osa"] = grouped["sum"] / grouped["size"]
    return {
        "status": "available",
        "by_store": [
            {"store_id": str(r["store_id"]), "value": float(r["osa"]),
             "in_stock": int(r["sum"]), "observations": int(r["size"])}
            for _, r in grouped.iterrows()
        ],
        "rule": br.INVENTORY_OSA_RULE.full_id,
        "tables_found": tables_found or [],
    }
