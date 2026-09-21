from typing import Any, Optional

from graph_rag import config as grconfig


def _osa_confidence(avg_osa: float) -> float:
    """MEASURED OSA (0..1) -> 0..1 potential-driver confidence, using the
    approved OOS_HEALTHY_RATIO / OOS_FULL_LOSS_RATIO thresholds (0 at/above
    healthy, 1 at/below full-loss, linear between)."""
    healthy = grconfig.OOS_HEALTHY_RATIO
    full_loss = grconfig.OOS_FULL_LOSS_RATIO
    band = healthy - full_loss
    if band <= 0:
        return 1.0 if avg_osa < healthy else 0.0
    return max(0.0, min(1.0, (healthy - avg_osa) / band))


def _fmt_units(value: float) -> str:
    return f"{value:,.0f}" if float(value).is_integer() else f"{value:,.1f}"


class RootCauseAnalyzer:
    """
    Proposes root causes ONLY when the connected data supports them.

    * Out-of-stock / availability needs REAL inventory records. The sales-
      derived `osa_percent` proxy is never used as evidence (a sales dip can
      be plain low demand).
    * Everything else is reported honestly as an `observation` (fact),
      `ruled_out` (checked, not supported) or `missing_evidence` (cannot be
      assessed: data not connected).

    Previously graph-topology / business-rule keyword matches were emitted as
    scored "potential causes" with hard-coded confidences (0.6 / 0.5). Those
    are knowledge-base hints, not evidence about the analysed data.

    Result `status`: not_required | analyzed | no_supported_cause |
    insufficient_evidence.
    """

    def analyze(
        self,
        retrieval_result: dict[str, Any],
        calculation_trace: Optional[list[dict[str, Any]]] = None,
        intent: str = "diagnostic",
    ) -> dict[str, Any]:
        empty = {
            "status": "not_required",
            "sales_change_percent": None,
            "candidates": [],
            "ranked_potential_causes": [],
            "top_potential_cause": None,
            "observations": [],
            "ruled_out": [],
            "missing_evidence": [],
        }
        if intent != "diagnostic":
            return empty

        sql = retrieval_result.get("results", {}).get("sql", {})
        sql_data = sql.get("data", {})
        availability = sql.get("availability") or {}
        sales_change_percent = sql_data.get("sales_change_percent")

        candidates: list[dict[str, Any]] = []
        observations: list[str] = []
        ruled_out: list[str] = []
        missing: list[dict[str, Any]] = []

        drop = sql_data.get("largest_drop")
        if drop:
            observations.append(
                f"The sharpest single-period fall was on {drop['period']}: "
                f"{_fmt_units(drop['from_units'])} -> {_fmt_units(drop['to_units'])} units "
                f"(from {drop['from_period']})."
            )

        # ---- Factor 1: stock availability (needs real inventory data) ----
        if availability.get("status") == "available":
            osa = availability["osa"]
            oos_n = availability.get("out_of_stock_observations", 0)
            obs_n = availability.get("observations", 0)
            avg_in = availability.get("avg_units_when_in_stock")
            avg_out = availability.get("avg_units_when_out_of_stock")
            oos_periods = availability.get("out_of_stock_periods", [])
            association_holds = avg_in is None or avg_out is None or avg_out < avg_in

            if oos_n > 0 and association_holds:
                evidence = [
                    f"Inventory records show the product out of stock on {oos_n} of {obs_n} "
                    f"recorded day(s); measured on-shelf availability was {osa * 100:.1f}% "
                    f"(rule: {availability.get('rule')}).",
                ]
                if oos_periods:
                    shown = ", ".join(oos_periods[:6]) + (" ..." if len(oos_periods) > 6 else "")
                    evidence.append(f"Out-of-stock on: {shown}.")
                if avg_in is not None and avg_out is not None:
                    evidence.append(
                        f"Average daily sales were {_fmt_units(avg_in)} units on in-stock days "
                        f"vs {_fmt_units(avg_out)} units on out-of-stock days."
                    )
                candidates.append({
                    "cause": "Out-of-stock / product availability",
                    "type": "potential_cause",
                    "impact": None,
                    "confidence": round(_osa_confidence(osa), 2),
                    "evidence": evidence,
                    "grounded_in": "inventory_records",
                })
            elif oos_n == 0:
                ruled_out.append(
                    f"Stock availability does not explain the decline: inventory records show the "
                    f"product in stock on all {obs_n} recorded day(s)."
                )
            else:
                ruled_out.append(
                    "Stock availability is not supported as a cause: sales were not lower on "
                    "out-of-stock days than on in-stock days."
                )
        else:
            missing.append({
                "factor": "Stock availability (out-of-stock)",
                "reason": availability.get("reason")
                or "No inventory / stock records are available in the connected data.",
                "needed": availability.get("required_data")
                or ["Stock-on-hand records per store, product and date."],
            })

        # ---- Factor 2: selling price (observable from the sales rows) ----
        price = sql_data.get("price")
        if price:
            if price.get("changed"):
                observations.append(
                    f"The average selling price moved during the period (from {price['min']:.2f} "
                    f"to {price['max']:.2f}); the latest period averaged {price['latest']:.2f}. "
                    f"This may be relevant but cannot be tied to the sales change from the data alone."
                )
            else:
                ruled_out.append(
                    f"A price change does not explain the decline: the selling price was "
                    f"unchanged ({price['latest']:.2f}) across the period."
                )

        # ---- Factor 3: promotions (engine supports a feed; none connected) ----
        missing.append({
            "factor": "Promotions / discounts",
            "reason": "No promotion history is connected, so an ended or changed promotion cannot be checked.",
            "needed": ["A promotions table (store/product, start date, end date)."],
        })

        for c in candidates:
            if c.get("confidence") is not None:
                c["confidence_label"] = "Potential Driver Confidence"
        ranked = sorted(candidates, key=lambda c: c.get("confidence", 0), reverse=True)
        top = ranked[0] if ranked else None

        if top:
            status = "analyzed"
        elif availability.get("status") == "available":
            status = "no_supported_cause"
        else:
            status = "insufficient_evidence"

        return {
            "status": status,
            "sales_change_percent": sales_change_percent,
            "candidates": candidates,
            "ranked_potential_causes": ranked,
            "top_potential_cause": top,
            "observations": observations,
            "ruled_out": ruled_out,
            "missing_evidence": missing,
        }
