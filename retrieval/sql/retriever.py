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

        `intent == "best_selling_product"` ("what is the best sales
        product?") returns the product with the highest total UNITS sold
        (qty_sold) -- see _retrieve_best_selling_product().

        The other product-performance intents are handled by
        _retrieve_product_performance():
          least_selling_product  lowest positive total units sold
          mid_selling_product    products in the middle of the units distribution
          best_revenue_product   highest total revenue
          least_revenue_product  lowest positive total revenue

        `intent == "sales_improvement"` ("how can I improve sales?") is
        handled by _retrieve_sales_improvement(): it reuses
        _retrieve_from_report() for the base sales/revenue/availability
        figures for the scope, then adds declining-product and
        worst-performing-store signals -- read from the same real data,
        nothing invented or hardcoded.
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
            if intent == "best_selling_product":
                return self._retrieve_best_selling_product(project_id, source_name, store=store, metric=metric)
            if intent in (
                "least_selling_product", "mid_selling_product",
                "best_revenue_product", "least_revenue_product",
            ):
                return self._retrieve_product_performance(
                    project_id, source_name, store=store, metric=metric, intent=intent
                )
            if intent == "sales_improvement":
                return self._retrieve_sales_improvement(project_id, source_name, store=store, metric=metric)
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
        if intent in ("osa", "diagnostic", "sales_improvement") or metric in _AVAILABILITY_METRICS:
            envelope["availability"] = self._availability(result, store, product, sales)

        return envelope

    # ------------------------------------------------------------------
    # Best-selling product path -- "What is the best sales product?"
    #
    # "Best sales product" = the product with the highest TOTAL UNITS SOLD
    # (qty_sold), summed over every period in scope. It is deliberately NOT
    # ranked by revenue / price: a cheap, high-volume item must beat an
    # expensive, low-volume one.
    #
    # This reuses _retrieve_from_report() -- which already groups the
    # canonical sales frame (_sales_frame) by SKU, sums qty_sold, maps
    # SKU -> product_name from products_df and sorts by
    # (units desc, sku asc) -- instead of duplicating that aggregation.
    # Store scoping is applied by that same call, before the SKU grouping.
    # ------------------------------------------------------------------
    def _retrieve_best_selling_product(
        self,
        project_id: str,
        source_name: str,
        store: Optional[str],
        metric: Optional[str],
    ) -> dict[str, Any]:
        base = self._retrieve_from_report(
            project_id, source_name, store=store, metric=metric, product=None, intent="best_selling_product"
        )

        # not-configured / empty / error style payloads pass through in the
        # project's normal format (never crash, never invent numbers).
        if base.get("status") != "live":
            return base

        base_data = base.get("data") or {}
        products = base_data.get("products") or []

        # Only products that actually sold something can be "best selling".
        ranking = [
            {
                "sku": p["sku"],
                "product_name": p.get("product_name") or p["sku"],  # keep SKU if no name is available
                "units": p["units"],
            }
            for p in products
            if p.get("units") is not None and pd.notna(p["units"]) and p["units"] > 0
        ]

        if not ranking:
            return self._empty(
                store, metric, project_id, source_name,
                "No product-level sales data is available for this scope.",
            )

        best = ranking[0]  # already sorted by units desc, sku asc

        data: dict[str, Any] = {
            "metric_name": "units_sold",
            "best_product": dict(best),
            "best_product_sku": best["sku"],
            "best_product_name": best["product_name"],
            "best_product_units": best["units"],
            "n_products": len(ranking),
            "total_units_all_products": base_data.get("total_units_all_periods"),
            "ranking": ranking,
            "period_start": base_data.get("first_period"),
            "period_end": base_data.get("last_period"),
        }

        return {
            "source": "sql",
            "store": store,
            "metric": metric,
            "data": data,
            "status": "live",
            "project_id": project_id,
            "source_name": source_name,
        }

    # ------------------------------------------------------------------
    # Product-performance paths (everything except best_selling_product,
    # which keeps its own method above):
    #
    #   least_selling_product  lowest POSITIVE total units sold
    #   mid_selling_product    products whose total units fall between the
    #                          25th and 75th percentile of all products'
    #                          total units (needs at least 3 products)
    #   best_revenue_product   highest total revenue
    #   least_revenue_product  lowest POSITIVE total revenue
    #
    # Like the best-selling path this reuses _retrieve_from_report(), whose
    # data["products"] is already grouped by SKU from the canonical sales
    # frame (store filter applied first, product names from products_df).
    # Nothing is hardcoded or invented; ties are broken by SKU ascending.
    # ------------------------------------------------------------------
    def _retrieve_product_performance(
        self,
        project_id: str,
        source_name: str,
        store: Optional[str],
        metric: Optional[str],
        intent: str,
    ) -> dict[str, Any]:
        base = self._retrieve_from_report(
            project_id, source_name, store=store, metric=metric, product=None, intent=intent
        )

        # not-configured / empty / error payloads pass through unchanged.
        if base.get("status") != "live":
            return base

        base_data = base.get("data") or {}
        rows = [
            {
                "sku": p["sku"],
                "product_name": p.get("product_name") or p["sku"],  # keep SKU if no name
                "units": p["units"],
                "revenue": p.get("revenue"),
            }
            for p in (base_data.get("products") or [])
            if p.get("units") is not None and pd.notna(p["units"]) and p["units"] > 0
        ]

        if not rows:
            return self._empty(
                store, metric, project_id, source_name,
                "No product-level sales data is available for this scope.",
            )

        def envelope(data: dict[str, Any]) -> dict[str, Any]:
            data.setdefault("period_start", base_data.get("first_period"))
            data.setdefault("period_end", base_data.get("last_period"))
            return {
                "source": "sql", "store": store, "metric": metric, "data": data,
                "status": "live", "project_id": project_id, "source_name": source_name,
            }

        # ---------------- least-selling: lowest positive units ----------------
        if intent == "least_selling_product":
            ranked = sorted(rows, key=lambda r: (r["units"], r["sku"]))  # lowest first
            ranking = [{"sku": r["sku"], "product_name": r["product_name"], "units": r["units"]} for r in ranked]
            least = ranking[0]
            return envelope({
                "metric_name": "units_sold",
                "least_product": dict(least),
                "least_product_sku": least["sku"],
                "least_product_name": least["product_name"],
                "least_product_units": least["units"],
                "n_products": len(ranking),
                "total_units_all_products": base_data.get("total_units_all_periods"),
                "ranking": ranking,
            })

        # ---------------- mid-selling: middle of the units distribution ----------------
        if intent == "mid_selling_product":
            ordered = sorted(rows, key=lambda r: (-r["units"], r["sku"]))  # highest first
            ranking = [{"sku": r["sku"], "product_name": r["product_name"], "units": r["units"]} for r in ordered]
            units = pd.Series([r["units"] for r in ordered], dtype="float64")
            data: dict[str, Any] = {
                "metric_name": "units_sold",
                "n_products": len(ranking),
                "median_units": float(units.median()),
                "ranking": ranking,
                "mid_definition": (
                    "products whose total units sold fall between the 25th and 75th "
                    "percentile of all products' total units sold"
                ),
            }
            if len(ranking) < 3:
                data.update({
                    "mid_products": [], "n_mid_products": 0,
                    "lower_bound_units": None, "upper_bound_units": None,
                    "mid_note": "At least 3 products with sales are needed to define a middle range.",
                })
            else:
                lo, hi = float(units.quantile(0.25)), float(units.quantile(0.75))
                mid = [r for r in ranking if lo <= r["units"] <= hi]
                data.update({
                    "mid_products": mid, "n_mid_products": len(mid),
                    "lower_bound_units": lo, "upper_bound_units": hi,
                })
            return envelope(data)

        # ---------------- revenue: best / least ----------------
        # Revenue comes only from real prices (never guessed). If no product
        # carries a price, say so instead of ranking on nothing.
        rev_rows = [
            r for r in rows
            if r["revenue"] is not None and pd.notna(r["revenue"]) and r["revenue"] > 0
        ]
        if not base_data.get("revenue_available") or not rev_rows:
            return envelope({
                "metric_name": "revenue",
                "revenue_available": False,
                "n_products": len(rows),
            })

        best = intent == "best_revenue_product"
        ranked = sorted(rev_rows, key=(lambda r: (-r["revenue"], r["sku"])) if best
                        else (lambda r: (r["revenue"], r["sku"])))
        ranking = [
            {"sku": r["sku"], "product_name": r["product_name"], "revenue": r["revenue"], "units": r["units"]}
            for r in ranked
        ]
        top = ranking[0]
        prefix = "best_revenue_product" if best else "least_revenue_product"
        return envelope({
            "metric_name": "revenue",
            "revenue_available": True,
            "revenue_complete": base_data.get("revenue_complete"),
            prefix: dict(top),
            f"{prefix}_sku": top["sku"],
            f"{prefix}_name": top["product_name"],
            f"{prefix}_revenue": top["revenue"],
            "n_products": len(ranking),
            "total_revenue": base_data.get("total_revenue"),
            "ranking": ranking,
        })

    # ------------------------------------------------------------------
    # Sales-improvement path -- "How can I improve sales?"
    #
    # Reuses _retrieve_from_report() for the base sales / revenue /
    # availability figures for the scope (store, if named; whole chain
    # otherwise), then adds two more evidence-only signals read from the
    # same canonical sales frame / ranking calculation:
    #
    #   declining_products  products whose units sold fell from the
    #                       previous to the current period
    #   worst_store         the lowest-selling store (only computed when
    #                       the question is chain-wide, i.e. no store
    #                       was named -- a single-store question already
    #                       has its store, so ranking other stores
    #                       against each other doesn't apply)
    #
    # Nothing here is a recommendation -- it is evidence for
    # orchestration/answer_view.py to turn into cautious, evidence-worded
    # opportunities. No product/store/number is invented.
    # ------------------------------------------------------------------
    @staticmethod
    def _declining_products(sales: pd.DataFrame, names: dict[str, str]) -> list[dict[str, Any]]:
        """Products whose units sold fell from the period immediately
        before the latest one to the latest one. Empty if fewer than two
        periods are available for this scope."""
        periods = sorted(sales["period_start"].unique())
        if len(periods) < 2:
            return []

        current_period, previous_period = periods[-1], periods[-2]
        current = sales[sales["period_start"] == current_period].groupby("sku")["qty_sold"].sum()
        previous = sales[sales["period_start"] == previous_period].groupby("sku")["qty_sold"].sum()

        declining: list[dict[str, Any]] = []
        for sku in sorted(set(current.index) | set(previous.index)):
            cur_units = float(current.get(sku, 0.0))
            prev_units = float(previous.get(sku, 0.0))
            if prev_units > 0 and cur_units < prev_units:
                declining.append({
                    "sku": sku,
                    "product_name": names.get(str(sku).upper()) or sku,
                    "current_units": cur_units,
                    "previous_units": prev_units,
                    "change_percent": round((cur_units - prev_units) / prev_units * 100.0, 2),
                })

        declining.sort(key=lambda r: (r["change_percent"], r["sku"]))  # sharpest decline first
        return declining

    def _retrieve_sales_improvement(
        self,
        project_id: str,
        source_name: str,
        store: Optional[str],
        metric: Optional[str],
    ) -> dict[str, Any]:
        base = self._retrieve_from_report(
            project_id, source_name, store=store, metric=metric, product=None, intent="sales_improvement"
        )

        # not-configured / empty / error payloads pass through unchanged.
        if base.get("status") != "live":
            return base

        data = base.get("data") or {}

        result = report_cache.get_report(project_id, source_name)
        sales = self._sales_frame(result)
        if store:
            sales = sales[sales["store_id"] == str(store)]

        products_df = getattr(result, "products_df", None)
        names: dict[str, str] = {}
        if products_df is not None and not products_df.empty:
            names = {
                str(r["sku"]).upper(): str(r["product_name"])
                for _, r in products_df.iterrows()
                if pd.notna(r.get("product_name"))
            }

        data["declining_products"] = self._declining_products(sales, names)
        data["top_products"] = (data.get("products") or [])[:5]

        # Store-level opportunity: only when the question is chain-wide.
        # A question already scoped to one store has nothing else to rank
        # it against, so this reuses the existing ranking calculation only
        # when no store was named -- never recomputed from scratch.
        if not store:
            try:
                worst = self._retrieve_ranking(project_id, source_name, metric="sales", rank="worst")
            except Exception:
                worst = {}
            if worst.get("status") == "live":
                ranking = (worst.get("data") or {}).get("ranking") or []
                if ranking:
                    data["worst_store"] = ranking[0]

        return base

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
        