from __future__ import annotations

from typing import Any, Optional

import pandas as pd

# db_project is the existing, already-built database connection layer
# (Architecture Doc Sec. 2). SQLRetriever is a *client* of it, exactly like
# every other consumer -- it never opens a raw connection or re-implements
# a driver (Architectural Rule #2). It never assumes a customer's table
# names either: real numbers come from graph_rag's schema-discovery ->
# calculation pipeline (graph_rag.report_cache), the same one that powers
# /api/v1/calculated-report, which maps whatever tables/columns a customer
# actually has onto the canonical Sales entity.
from db_project.defaults import resolve_default_source
from graph_rag import report_cache
from graph_rag.calculations import availability as availability_calc

# Metrics that mean "is the product on the shelf / in stock?". These are
# answered ONLY from real inventory records (graph_rag.calculations.
# availability) -- never from the sales-derived `osa_percent` proxy column.
_AVAILABILITY_METRICS = {"osa", "inventory", "stock"}


class SQLRetriever:
    """
    Retrieves exact numeric business data (sales, period-over-period
    change) from the customer's connected database or uploaded file.
    """

    def __init__(
        self,
        project_id: str | None = None,
        source_name: str | None = None,
    ) -> None:
        self._project_id = project_id
        self._source_name = source_name

    # Which report_df column backs each requested *sales-type* metric, and
    # how it is aggregated (used by cross-store ranking).
    #
    # OSA / inventory / stock are deliberately NOT here any more. They used to
    # map to the engine's `osa_percent` column, which is Actual Sales /
    # (Actual Sales + Lost Sales Volume) -- a sales-based availability PROXY
    # (see graph_rag/business_rules/data_dictionary.py: "never 'measured
    # OSA'"). With no inventory table connected, that produced confident OSA
    # figures ("declined from 30.9% to 28.9%") that nothing in the database
    # supports. Availability now comes only from real inventory records.
    _METRIC_COLUMNS: dict[str, tuple[str, str]] = {
        "sales": ("actual_sales", "sum"),
    }

    def retrieve(
        self,
        store: str | None = None,
        metric: str | None = None,
        rank: str | None = None,
        product: str | None = None,
        intent: str | None = None,
    ) -> dict[str, Any]:
        """
        Retrieve structured numeric data.

        `intent` (optional) tells the retriever what the question is really
        about, so extra evidence that only some questions need (measured
        availability for an OSA / root-cause question) is fetched only for
        them; the base sales figures are always returned.

        Requires a project/source to have been registered (via db_project,
        e.g. through the /projects/{id}/sources API, which also accepts a
        CSV/Excel/JSON/Parquet upload). There is no mock/demo fallback: if
        no source is configured, or the query/calculation fails, this
        returns a "not_configured"/"error" status with an empty data
        payload so callers never mistake placeholder numbers for real
        business data.

        `rank` ("worst" or "best"), when set, requests a cross-store
        ranking instead of a single scoped lookup -- see
        _retrieve_ranking(). `product` (a sku, e.g. "SKU-1002") scopes
        the lookup to a single product -- previously this parameter
        didn't exist at all, so a question naming a specific product
        silently returned the whole chain's numbers instead.
        """
        project_id, source_name = resolve_default_source(self._project_id, self._source_name)

        if not project_id or not source_name:
            return {
                "source": "sql",
                "store": store,
                "metric": metric,
                "data": {},
                "status": "not_configured",
                "warning": (
                    "No data source connected yet. Connect a database or upload "
                    "a file via the Settings page (or POST /api/v1/projects/"
                    "{project_id}/sources/sql, /sources/nosql, or "
                    "/uploads/{filename}/use) -- it becomes active immediately, "
                    "no restart needed. You can also pass ?project_id=&source_name= "
                    "explicitly to target a specific one."
                ),
            }

        try:
            if rank:
                return self._retrieve_ranking(project_id, source_name, metric=metric, rank=rank, product=product)
            return self._retrieve_from_report(
                project_id, source_name, store=store, metric=metric, product=product, intent=intent
            )
        except Exception as exc:
            return {
                "source": "sql",
                "store": store,
                "metric": metric,
                "data": {},
                "status": "error",
                "warning": f"Failed to compute sales data from source '{source_name}': {exc}",
                "project_id": project_id,
                "source_name": source_name,
            }

    # ------------------------------------------------------------------
    # Period-level sales frame: the ONE place quantity / revenue / change /
    # trend / product-list figures are read from, so every answer about
    # "sales" is computed from the same rows.
    # ------------------------------------------------------------------
    @staticmethod
    def _sales_frame(result: Any) -> pd.DataFrame:
        """store_id, sku, period_start(str), qty_sold, revenue, priced_qty.

        Prefers the engine's own period aggregation of the raw sales rows
        (IngestionRunResult.period_sales_df). Falls back to the report frame's
        `actual_sales` (units only, no revenue) for results that don't carry
        it -- revenue is then simply unavailable, never guessed.
        """
        ps = getattr(result, "period_sales_df", None)
        if ps is not None and not ps.empty:
            df = ps.copy()
        else:
            rep = result.report_df.copy()
            df = pd.DataFrame({
                "store_id": rep["store_id"],
                "sku": rep["sku"] if "sku" in rep.columns else "",
                "period_start": rep["period_start"],
                "qty_sold": rep["actual_sales"],
                "revenue": float("nan"),
                "priced_qty": float("nan"),
            })
        df["store_id"] = df["store_id"].astype(str)
        df["sku"] = df["sku"].astype(str)
        df["period_start"] = df["period_start"].astype(str)
        for col in ("qty_sold", "revenue", "priced_qty"):
            df[col] = pd.to_numeric(df[col], errors="coerce")
        return df

    @staticmethod
    def _empty(store, metric, project_id, source_name, warning: str | None = None) -> dict[str, Any]:
        out: dict[str, Any] = {
            "source": "sql", "store": store, "metric": metric, "data": {}, "status": "empty",
            "project_id": project_id, "source_name": source_name,
        }
        if warning:
            out["warning"] = warning
        return out

    def _availability(self, result: Any, store: Optional[str], product: Optional[str],
                      sales: pd.DataFrame) -> dict[str, Any]:
        """Measured OSA for the scope from REAL inventory records, or an
        explicit 'unavailable' payload (with reason + required data)."""
        tables = list(getattr(result, "source_tables", None) or [])
        inventory_df = getattr(result, "inventory_df", None)
        if inventory_df is None:
            status = getattr(result, "inventory_status", None) or {}
            return availability_calc.unavailable(
                status.get("reason") or "No inventory / stock records are available in the connected data.",
                code=status.get("code") or "no_inventory_table",
                tables_found=tables,
            )
        return availability_calc.compute_osa(
            inventory_df, sales, store=store, sku=product, tables_found=tables,
        )

    @staticmethod
    def _series_facts(history: list[dict[str, Any]]) -> dict[str, Any]:
        """Deterministic facts read off the period series: peak, sharpest
        single-period drop. Pure arithmetic on retrieved numbers."""
        facts: dict[str, Any] = {"peak": None, "largest_drop": None}
        if not history:
            return facts
        peak = max(history, key=lambda h: h["units"])
        facts["peak"] = {"period": peak["period"], "units": peak["units"]}
        worst = None
        for prev, cur in zip(history, history[1:]):
            drop = prev["units"] - cur["units"]
            if drop > 0 and (worst is None or drop > worst["drop_units"]):
                worst = {
                    "from_period": prev["period"], "period": cur["period"],
                    "from_units": prev["units"], "to_units": cur["units"], "drop_units": drop,
                    "change_percent": round((cur["units"] - prev["units"]) / prev["units"] * 100.0, 2)
                    if prev["units"] else None,
                }
        facts["largest_drop"] = worst
        return facts

    @staticmethod
    def _price_facts(by_period: pd.DataFrame) -> dict[str, Any] | None:
        """Average selling price per period (revenue / priced units) and
        whether it moved. Only where price data exists."""
        priced = by_period[by_period["priced_qty"] > 0]
        if priced.empty:
            return None
        avg = (priced["revenue"] / priced["priced_qty"]).astype(float)
        lo, hi = float(avg.min()), float(avg.max())
        changed = lo > 0 and (hi - lo) / lo > 0.005
        return {
            "min": round(lo, 4), "max": round(hi, 4), "changed": bool(changed),
            "latest": round(float(avg.iloc[-1]), 4),
            "previous": round(float(avg.iloc[-2]), 4) if len(avg) >= 2 else None,
        }

    # ------------------------------------------------------------------
    # Real data path -- runs the shared schema-discovery + calculation
    # pipeline (graph_rag.report_cache), never a hardcoded raw query.
    # ------------------------------------------------------------------
    def _retrieve_from_report(
        self,
        project_id: str,
        source_name: str,
        store: Optional[str],
        metric: Optional[str],
        product: Optional[str] = None,
        intent: Optional[str] = None,
    ) -> dict[str, Any]:
        result = report_cache.get_report(project_id, source_name)
        report_df = result.report_df

        if report_df is None or report_df.empty:
            return self._empty(store, metric, project_id, source_name)

        sales = self._sales_frame(result)
        if store:
            sales = sales[sales["store_id"] == str(store)]
            if sales.empty:
                return self._empty(store, metric, project_id, source_name, f"No rows for store '{store}'.")
        if product:
            sales = sales[sales["sku"].str.upper() == str(product).upper()]
            if sales.empty:
                return self._empty(store, metric, project_id, source_name, f"No rows for product '{product}'.")

        by_period = (
            sales.groupby("period_start")
            .agg(units=("qty_sold", "sum"), revenue=("revenue", "sum"), priced_qty=("priced_qty", "sum"))
            .reset_index()
            .sort_values("period_start")
        )
        periods = list(by_period["period_start"])

        total_units = float(by_period["units"].sum())
        priced_total = by_period["priced_qty"].sum(min_count=1)
        revenue_available = bool(pd.notna(priced_total) and priced_total > 0)
        # Revenue is only trustworthy when every unit carried a price.
        revenue_complete = bool(revenue_available and priced_total >= total_units - 1e-9)
        total_revenue = round(float(by_period["revenue"].sum()), 2) if revenue_available else None

        history = [
            {
                "period": str(r["period_start"]),
                "units": float(r["units"]),
                "revenue": round(float(r["revenue"]), 2) if revenue_available else None,
            }
            for _, r in by_period.iterrows()
        ]

        data: dict[str, Any] = {
            "total_units_all_periods": total_units,
            "total_revenue": total_revenue,
            "revenue_available": revenue_available,
            "revenue_complete": revenue_complete,
            "first_period": periods[0],
            "last_period": periods[-1],
            "n_periods": len(periods),
            "sales_history": history,
        }
        data.update(self._series_facts(history))
        data["price"] = self._price_facts(by_period) if revenue_available else None

        # ---- per-product breakdown (product-list questions) ----
        products_df = getattr(result, "products_df", None)
        names: dict[str, str] = {}
        if products_df is not None and not products_df.empty:
            names = {
                str(r["sku"]).upper(): str(r["product_name"])
                for _, r in products_df.iterrows()
                if pd.notna(r.get("product_name"))
            }
        per_sku = (
            sales.groupby("sku")
            .agg(units=("qty_sold", "sum"), revenue=("revenue", "sum"), priced_qty=("priced_qty", "sum"))
            .reset_index()
            .sort_values(["units", "sku"], ascending=[False, True])
        )
        data["products"] = [
            {
                "sku": str(r["sku"]),
                "product_name": names.get(str(r["sku"]).upper()),
                "units": float(r["units"]),
                "revenue": round(float(r["revenue"]), 2) if pd.notna(r["priced_qty"]) and r["priced_qty"] > 0 else None,
            }
            for _, r in per_sku.iterrows()
        ]
        data["n_products"] = len(data["products"])

        if product:
            data["sku"] = str(product).upper()
            if names.get(str(product).upper()):
                data["product_name"] = names[str(product).upper()]

        envelope: dict[str, Any] = {
            "source": "sql",
            "store": store,
            "metric": metric,
            "product": product,
            "data": data,
            "status": "live",
            "project_id": project_id,
            "source_name": source_name,
        }

        # ---- latest period vs. the single period immediately before it ----
        # Standard period-over-period definition -- not an arbitrary split of
        # the range in half (which changes meaning with however much history
        # happens to be loaded).
        if len(periods) < 2:
            data.update({
                "sales": total_units,
                "previous_sales": None,
                "sales_change": None,
                "sales_change_percent": None,
                "current_period": periods[-1],
                "previous_period": None,
            })
            envelope["warning"] = "Only one period of data is available; period-over-period change is undefined."
        else:
            current_sales = float(history[-1]["units"])
            previous_sales = float(history[-2]["units"])
            sales_change = current_sales - previous_sales
            pct = (sales_change / previous_sales * 100.0) if previous_sales else 0.0
            data.update({
                "sales": current_sales,
                "previous_sales": previous_sales,
                "sales_change": sales_change,
                "sales_change_percent": round(pct, 2),
                "current_period": periods[-1],
                "previous_period": periods[-2],
            })
            envelope["current_period_range"] = [periods[-1], periods[-1]]
            envelope["previous_period_range"] = [periods[-2], periods[-2]]

        # ---- measured availability: only for questions that need it ----
        if intent in ("osa", "diagnostic") or metric in _AVAILABILITY_METRICS:
            envelope["availability"] = self._availability(result, store, product, sales)

        return envelope

    # ------------------------------------------------------------------
    # Comparison path -- "Compare A and B sales in Store X" needs each
    # named product's own current/previous/change figures side by
    # side, not a single scoped lookup. Reuses the exact same
    # period-over-period definition as _retrieve_from_report (most
    # recent period vs. the one immediately before it) so the numbers
    # are directly comparable and consistent with every other answer.
    # ------------------------------------------------------------------
    def retrieve_comparison(
        self,
        products: list[dict[str, str]],
        store: str | None = None,
    ) -> dict[str, Any]:
        """
        Retrieve per-product sales figures for a comparison question.

        `products` is the entity-extraction output: a list of
        {"sku": ..., "product_name": ...} dicts, in question order.
        Never invents a comparison for a product that isn't in the
        data -- each item reports its own status.
        """
        project_id, source_name = resolve_default_source(self._project_id, self._source_name)

        if not project_id or not source_name:
            return {
                "source": "sql",
                "store": store,
                "status": "not_configured",
                "items": [],
                "warning": (
                    "No data source connected yet. Connect a database or upload "
                    "a file via the Settings page."
                ),
            }

        try:
            result = report_cache.get_report(project_id, source_name)
        except Exception as exc:
            return {
                "source": "sql",
                "store": store,
                "status": "error",
                "items": [],
                "warning": f"Failed to compute comparison data from source '{source_name}': {exc}",
            }

        df = result.report_df
        if df is None or df.empty:
            return {"source": "sql", "store": store, "status": "empty", "items": []}

        products_df = getattr(result, "products_df", None)

        items: list[dict[str, Any]] = []
        for entry in products:
            sku = entry.get("sku")
            product_name = entry.get("product_name")
            if not sku:
                continue

            item_df = df.copy()
            if store:
                item_df = item_df[item_df["store_id"].astype(str) == str(store)]
            item_df = item_df[item_df["sku"].astype(str).str.upper() == str(sku).upper()]

            if not product_name and products_df is not None and not products_df.empty:
                match = products_df[products_df["sku"].astype(str).str.upper() == str(sku).upper()]
                if not match.empty:
                    product_name = str(match.iloc[0].get("product_name"))

            if item_df.empty:
                items.append({
                    "sku": sku,
                    "product_name": product_name,
                    "status": "empty",
                    "sales": None,
                    "previous_sales": None,
                    "sales_change_percent": None,
                })
                continue

            periods = sorted(item_df["period_start"].astype(str).unique())
            if len(periods) < 2:
                items.append({
                    "sku": sku,
                    "product_name": product_name,
                    "status": "insufficient_history",
                    "sales": float(item_df["actual_sales"].sum()),
                    "previous_sales": None,
                    "sales_change_percent": None,
                })
                continue

            current_periods = {periods[-1]}
            previous_periods = {periods[-2]}
            current_sales = float(
                item_df[item_df["period_start"].astype(str).isin(current_periods)]["actual_sales"].sum()
            )
            previous_sales = float(
                item_df[item_df["period_start"].astype(str).isin(previous_periods)]["actual_sales"].sum()
            )
            change_percent = (
                round((current_sales - previous_sales) / previous_sales * 100.0, 2)
                if previous_sales else 0.0
            )

            items.append({
                "sku": sku,
                "product_name": product_name,
                "status": "live",
                "sales": current_sales,
                "previous_sales": previous_sales,
                "sales_change": current_sales - previous_sales,
                "sales_change_percent": change_percent,
            })

        return {
            "source": "sql",
            "store": store,
            "status": "live" if items else "empty",
            "items": items,
        }

    # ------------------------------------------------------------------
    # Ranking path -- "which store performs worst/best on <metric>?"
    # Groups the same real report_df (via report_cache, never a fresh
    # recomputation) by store_id over the latest period and sorts.
    # There is no "store tier" or other pre-baked category anywhere in
    # this data model (raw_sales only carries store_id, sku, ts, qty,
    # sold_price_each -- see IngestionPipeline._resolve_sales_query),
    # so ranking individual stores against each other is the grouping
    # that's actually supported by the data, rather than a category
    # column that doesn't exist.
    # ------------------------------------------------------------------
    def _retrieve_ranking(
        self,
        project_id: str,
        source_name: str,
        metric: Optional[str],
        rank: str,
        product: Optional[str] = None,
    ) -> dict[str, Any]:
        result = report_cache.get_report(project_id, source_name)
        df = result.report_df

        if df is None or df.empty:
            return {
                "source": "sql",
                "store": None,
                "metric": metric,
                "data": {},
                "status": "empty",
                "project_id": project_id,
                "source_name": source_name,
            }

        # ---- availability ranking: measured from inventory, or unavailable ----
        if metric in _AVAILABILITY_METRICS:
            tables = list(getattr(result, "source_tables", None) or [])
            inventory_df = getattr(result, "inventory_df", None)
            if inventory_df is None:
                status = getattr(result, "inventory_status", None) or {}
                avail = availability_calc.unavailable(
                    status.get("reason") or "No inventory / stock records are available in the connected data.",
                    code=status.get("code") or "no_inventory_table",
                    tables_found=tables,
                )
            else:
                avail = availability_calc.osa_by_store(inventory_df, sku=product, tables_found=tables)

            envelope = {
                "source": "sql", "store": None, "metric": metric, "status": "live",
                "project_id": project_id, "source_name": source_name, "availability": avail,
                "data": {"metric_name": "osa", "direction": rank},
            }
            if avail.get("status") == "available":
                rows = sorted(avail["by_store"], key=lambda r: r["value"], reverse=(rank != "worst"))
                ranking = [{"store_id": r["store_id"], "value": round(r["value"], 4)} for r in rows]
                envelope["data"].update({
                    "metric_column": "on_hand_qty > 0 (inventory)",
                    "ranking": ranking,
                    "top_store": ranking[0]["store_id"] if ranking else None,
                    "top_value": ranking[0]["value"] if ranking else None,
                })
            return envelope

        resolved_metric = metric if metric in self._METRIC_COLUMNS else "sales"
        column, agg = self._METRIC_COLUMNS[resolved_metric]

        if column not in df.columns:
            return {
                "source": "sql",
                "store": None,
                "metric": metric,
                "data": {},
                "status": "error",
                "project_id": project_id,
                "source_name": source_name,
                "warning": f"Column '{column}' for metric '{resolved_metric}' is not present in this report.",
            }

        if product and "sku" in df.columns:
            df = df[df["sku"].astype(str).str.upper() == str(product).upper()]
            if df.empty:
                return self._empty(None, metric, project_id, source_name, f"No rows for product '{product}'.")

        periods = sorted(df["period_start"].astype(str).unique())
        latest_period = periods[-1]
        latest_df = df[df["period_start"].astype(str) == latest_period]

        by_store = (
            latest_df.groupby("store_id")[column]
            .agg(agg)
            .reset_index()
            .rename(columns={column: "value"})
        )

        ascending = rank == "worst"
        by_store = by_store.sort_values("value", ascending=ascending)

        ranking = [
            {"store_id": str(row["store_id"]), "value": round(float(row["value"]), 4)}
            for _, row in by_store.iterrows()
        ]

        return {
            "source": "sql",
            "store": None,
            "metric": metric,
            "data": {
                "metric_name": resolved_metric,
                "metric_column": column,
                "direction": rank,
                "period": latest_period,
                "ranking": ranking,
                "top_store": ranking[0]["store_id"] if ranking else None,
                "top_value": ranking[0]["value"] if ranking else None,
            },
            "status": "live",
            "project_id": project_id,
            "source_name": source_name,
        }
