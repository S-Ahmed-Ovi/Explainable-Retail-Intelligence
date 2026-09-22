"""
calculation_trace/trace.py

Builds a transparent calculation trace for the chat pipeline (orchestration
/pipeline.py -> api/routes/ask.py).

IMPORTANT -- this used to be the wiring gap between the deterministic
calculation engine (graph_rag.calculations.engine.CalculationEngine) and the
chat pipeline: it only ever re-derived a bare `sales_change` number from the
SQL retriever's aggregate, and never touched the actual Baseline /
ExpectedSales / OOS / LostSalesVolume / OSA / LostSalesValue Calculation
records the engine produces (each with its own formula, business rule,
version, and lineage -- see graph_rag/calculations/records.py). That meant
/ask's "explanation" could name "out-of-stock" as a potential cause (via
graph topology / keyword matching in root_cause/analyzer.py) but could never
say *how much* OSA had dropped or *how much* revenue that cost --
information that already exists, computed once, in graph_rag.report_cache
and is already served correctly by /api/v1/calculated-report
(api/routes/calculated_report.py). This module now pulls those same real
records for the store in scope, so root_cause/analyzer.py and the LLM
explanation are grounded in the actual computed values, not just relationship
topology.
"""
from __future__ import annotations

from typing import Any, Optional

from db_project.defaults import resolve_default_source
from graph_rag import report_cache
from graph_rag.business_rules import rules as br

_RULES_BY_ID = {r.rule_id: r for r in br.get_approved_rules()}

# Mirrors the dependency chain graph_rag/calculations/engine.py emits.
_METRIC_ORDER = ["Baseline", "ExpectedSales", "LSM", "LostSalesVolume", "OSA", "LostSalesValue"]

# Rate-like metrics (a percentage/ratio/index) are meaningfully averaged
# across every scoped store/sku/period row. Volume/value metrics
# (LostSalesVolume, LostSalesValue) are meaningfully summed instead --
# "average lost sales per period" understates the total business impact
# a diagnostic question is actually asking about.
_SUM_METRICS = {"LostSalesVolume", "LostSalesValue"}


def _describe(business_rule: str) -> str:
    rule = _RULES_BY_ID.get(business_rule)
    return rule.description if rule else ""


class CalculationTraceBuilder:
    """
    Builds a transparent calculation trace from retrieved business metrics.
    """

    # Which calculation-engine records are relevant to which question.
    # None (legacy callers) keeps every record. The engine's "OSA" record is
    # NEVER surfaced for a specific intent: it is a sales-based availability
    # proxy (graph_rag/business_rules/data_dictionary.py), not measured OSA.
    _ENGINE_METRICS_BY_INTENT = {
        "diagnostic": {"Baseline", "ExpectedSales"},
        "lost_sales": {"Baseline", "ExpectedSales", "LSM", "LostSalesVolume", "LostSalesValue"},
    }
    _SALES_CHANGE_INTENTS = {"sales_change", "trend", "diagnostic", "analytical", "general", None}

    def build(
        self,
        sql_data: dict[str, Any],
        store: Optional[str] = None,
        product: Optional[str] = None,
        project_id: Optional[str] = None,
        source_name: Optional[str] = None,
        intent: Optional[str] = None,
        availability: Optional[dict[str, Any]] = None,
    ) -> list[dict[str, Any]]:
        """
        Build the calculation steps that actually back THIS question's answer:

          quantity     -> the units sum          revenue  -> qty x price sum
          sales_change / trend / diagnostic -> period-over-period arithmetic
          osa          -> measured OSA (only when real inventory exists)
          product_list -> units by product
          lost_sales / diagnostic -> the relevant calculation-engine records

        Previously every question got the sales-change arithmetic plus every
        engine record, regardless of what was asked.
        """
        trace: list[dict[str, Any]] = []
        data = sql_data or {}

        def add(step: dict[str, Any]) -> None:
            step["step"] = len(trace) + 1
            trace.append(step)

        history = data.get("sales_history") or []
        first, last = data.get("first_period"), data.get("last_period")

        if intent == "quantity" and data.get("total_units_all_periods") is not None:
            add({
                "metric": "Units Sold",
                "formula": "sum(units sold in each period)",
                "inputs": {h["period"]: h["units"] for h in history},
                "result": data["total_units_all_periods"],
                "source": "sales_records",
            })

        if intent in ("revenue", "analytical", "general") and data.get("total_revenue") is not None:
            add({
                "metric": "Revenue",
                "formula": "sum(quantity x selling price) over every sale",
                "inputs": {"units_sold": data.get("total_units_all_periods"), "periods": data.get("n_periods")},
                "result": data["total_revenue"],
                "source": "sales_records",
            })

        if intent == "product_list" and data.get("products"):
            for prod in data["products"]:
                add({
                    "metric": f"Units: {prod.get('product_name') or prod.get('sku')}",
                    "formula": "sum(units sold) grouped by product",
                    "inputs": {"sku": prod.get("sku")},
                    "result": prod["units"],
                    "source": "sales_records",
                })

        if intent == "osa" and availability and availability.get("status") == "available":
            add({
                "metric": "On-Shelf Availability",
                "formula": availability.get("formula", "in_stock_observations / total_observations"),
                "business_rule": availability.get("rule"),
                "inputs": {
                    "in_stock_observations": availability.get("in_stock_observations"),
                    "total_observations": availability.get("observations"),
                },
                "result": availability.get("osa"),
                "source": "inventory_records",
            })

        # ── sales-change arithmetic (validator re-verifies these exact steps) ──
        if intent in self._SALES_CHANGE_INTENTS:
            current_sales = data.get("sales")
            previous_sales = data.get("previous_sales")
            sales_change = data.get("sales_change")
            sales_change_percent = data.get("sales_change_percent")

            if current_sales is not None and previous_sales is not None:
                add({
                    "metric": "Sales Change",
                    "formula": "current_sales - previous_sales",
                    "inputs": {"current_sales": current_sales, "previous_sales": previous_sales},
                    "result": current_sales - previous_sales,
                    "stored_result": sales_change,
                })

            if previous_sales is not None and previous_sales != 0 and sales_change is not None:
                add({
                    "metric": "Sales Change %",
                    "formula": "(sales_change / previous_sales) * 100",
                    "inputs": {"sales_change": sales_change, "previous_sales": previous_sales},
                    "result": (sales_change / previous_sales) * 100,
                    "stored_result": sales_change_percent,
                })

        # ── availability evidence used by a root-cause question ──
        if intent == "diagnostic" and availability and availability.get("status") == "available":
            add({
                "metric": "On-Shelf Availability",
                "formula": availability.get("formula", "in_stock_observations / total_observations"),
                "business_rule": availability.get("rule"),
                "inputs": {
                    "in_stock_observations": availability.get("in_stock_observations"),
                    "total_observations": availability.get("observations"),
                },
                "result": availability.get("osa"),
                "source": "inventory_records",
            })

        # ── real calculation-engine records, only those relevant here ──
        if intent is None or intent in self._ENGINE_METRICS_BY_INTENT:
            engine = self._engine_steps(
                store, project_id, source_name, start_step=len(trace) + 1, product=product, intent=intent
            )
            trace.extend(engine)

        return trace

    # ------------------------------------------------------------------
    # Real data path -- reads graph_rag.report_cache (the same cache
    # SQLRetriever/GraphRetriever already trigger for this project/source),
    # never a fresh recomputation.
    # ------------------------------------------------------------------
    def _engine_steps(
        self,
        store: Optional[str],
        project_id: Optional[str],
        source_name: Optional[str],
        start_step: int,
        product: Optional[str] = None,
        intent: Optional[str] = None,
    ) -> list[dict[str, Any]]:
        project_id, source_name = resolve_default_source(project_id, source_name)
        if not project_id or not source_name:
            return []

        try:
            result = report_cache.get_report(project_id, source_name, wait=False)
        except (TimeoutError, RuntimeError):
            # Still computing, or the underlying pipeline errored -- the
            # SQL/graph retrieval steps already surface that status; this
            # step just contributes nothing rather than raising.
            return []

        calcs = result.calculations
        if store:
            calcs = [c for c in calcs if c.store_id == str(store)]
        if product:
            calcs = [c for c in calcs if str(getattr(c, "sku", "")).upper() == str(product).upper()]
        if not calcs:
            return []

        # Scope to the most recent period only -- the same "current
        # period" retrieval/sql/retriever.py compares against the period
        # immediately before it for sales_change. Averaging/summing a
        # metric like OSA across a store's ENTIRE history would dilute a
        # single acute stockout day into a near-1.0 all-time average,
        # hiding exactly the signal a diagnostic "why did sales drop"
        # question is asking about. Scoping to the latest period keeps
        # this evidence about the same window sales_change already
        # describes (still one or more rows if the store carries several
        # SKUs in that period).
        latest_period = max(c.period_start for c in calcs)
        calcs = [c for c in calcs if c.period_start == latest_period]

        by_metric: dict[str, list] = {}
        for c in calcs:
            by_metric.setdefault(c.metric_name, []).append(c)

        steps: list[dict[str, Any]] = []
        step_no = start_step
        allowed = self._ENGINE_METRICS_BY_INTENT.get(intent)
        for metric_name in _METRIC_ORDER:
            if allowed is not None and metric_name not in allowed:
                continue
            group = by_metric.get(metric_name)
            if not group:
                continue
            values = [c.output_value for c in group if c.output_value is not None]
            if not values:
                aggregate_value = None
            elif metric_name in _SUM_METRICS:
                aggregate_value = sum(values)
            else:
                aggregate_value = sum(values) / len(values)
            sample = group[0]
            steps.append({
                "step": step_no,
                "metric": metric_name,
                "formula": sample.formula,
                "business_rule": sample.business_rule,
                "business_rule_version": sample.business_rule_version,
                "description": _describe(sample.business_rule),
                "result": aggregate_value,
                "aggregation": "sum" if metric_name in _SUM_METRICS else "average",
                "n_records": len(group),
                "scope": (
                    {k: v for k, v in {"store": store, "sku": product}.items() if v}
                    or {"project_id": project_id}
                ),
                "source": "calculation_engine",
            })
            step_no += 1
        return steps
