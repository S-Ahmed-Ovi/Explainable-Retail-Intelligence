"""
orchestration/answer_view.py

Decides, per question INTENT, exactly what is shown and what the explanation
may talk about -- so a "how many units" question shows units, an OSA question
shows OSA (or says it can't be determined), and nothing else leaks in.

Before this existed the backend always returned the same sales-change bundle
(sales / previous_sales / sales_change / sales_change_percent) and the frontend
rendered it as four "Sales" cards for every question (with a "$" sign on unit
counts). Now the backend returns an `answer_view`:

    badge          small status pill (never "Insufficient Evidence" unless a
                   root-cause question genuinely lacks evidence)
    headline       one-line answer
    metric_cards   ONLY the metrics relevant to this intent
    table / chart  the supporting evidence rows, straight from the database
    data_gaps      what data is missing (OSA / root cause) and what's needed
    diagnosis      root-cause result (diagnostic intent only)

and a scoped `facts` dict -- the only sales/availability figures handed to the
evidence package / LLM for this question.
"""
from __future__ import annotations

import datetime as _dt
from typing import Any, Optional

from graph_rag import config as _grconfig

AVAILABILITY_INTENTS = ("osa",)


# ------------------------------------------------------------------ helpers
def _period_word() -> str:
    return {"D": "day", "W": "week", "M": "month"}.get(str(_grconfig.PERIOD_FREQ).upper()[:1], "period")


def _plural(n: float, word: str) -> str:
    return f"{n:g} {word}" + ("" if n == 1 else "s")


def _d(iso: Optional[str], year: bool = False) -> str:
    if not iso:
        return ""

    try:
        day = _dt.date.fromisoformat(str(iso)[:10])
    except ValueError:
        return str(iso)

    if year:
        return f"{day.strftime('%b')} {day.day}, {day.year}"

    return f"{day.strftime('%b')} {day.day}"


def _range(first: Optional[str], last: Optional[str]) -> str:
    if not first or not last:
        return ""
    if first == last:
        return _d(first, year=True)
    return f"{_d(first)} – {_d(last, year=True)}"


def _card(key, label, value, fmt, caption=None, trend=None, accent="neutral") -> dict[str, Any]:
    return {"key": key, "label": label, "value": value, "format": fmt,
            "caption": caption, "trend": trend, "accent": accent}


def _trend(delta: Optional[float]) -> tuple[Optional[str], str]:
    if delta is None:
        return None, "neutral"
    if delta > 0:
        return "up", "positive"
    if delta < 0:
        return "down", "negative"
    return "flat", "neutral"


def _scope(entities: dict[str, Any], data: dict[str, Any]) -> dict[str, Any]:
    store = entities.get("store")
    product = data.get("product_name") or data.get("sku") or entities.get("product")
    if product and store:
        label = f"{product} in Store {store}"
    elif product:
        label = f"{product} (all stores)"
    elif store:
        label = f"Store {store}"
    else:
        label = "All stores"
    return {"store": store, "product": product, "sku": data.get("sku") or entities.get("product"), "label": label}


def _base_facts(scope: dict[str, Any], data: dict[str, Any]) -> dict[str, Any]:
    facts = {
        "store": scope["store"],
        "product_name": scope["product"],
        "sku": scope["sku"],
        "first_period": data.get("first_period"),
        "last_period": data.get("last_period"),
        "n_periods": data.get("n_periods"),
        "period_unit": _period_word(),
    }
    return {k: v for k, v in facts.items() if v is not None}


def _history_table(history, scope, with_revenue=False, title="Units sold by date"):
    cols = [{"key": "date", "label": "Date"}, {"key": "store", "label": "Store"},
            {"key": "product", "label": "Product"}, {"key": "units", "label": "Units", "format": "units"}]
    if with_revenue:
        cols.append({"key": "revenue", "label": "Revenue", "format": "currency2"})
    store = f"Store {scope['store']}" if scope["store"] else "All stores"
    product = scope["product"] or "All products"
    rows = []
    for h in history:
        row = {"date": _d(h["period"], year=True), "store": store, "product": product, "units": h["units"]}
        if with_revenue:
            row["revenue"] = h.get("revenue")
        rows.append(row)
    total = {"date": "Total", "store": "", "product": "", "units": sum(h["units"] for h in history)}
    if with_revenue:
        total["revenue"] = sum(h["revenue"] for h in history if h.get("revenue") is not None)
    return {"title": title, "columns": cols, "rows": rows, "total_row": total}


def _chart(history, unit="units", title="Units sold by date", key="units"):
    return {"type": "bar", "title": title, "unit": unit,
            "points": [{"label": _d(h["period"]), "value": h[key]} for h in history if h.get(key) is not None]}


def _change_cards(data, unit_word="units"):
    cur, prev = data.get("sales"), data.get("previous_sales")
    cards = []
    if prev is None:
        cards.append(_card("current_sales", "Sales (units)", cur, "units",
                           _range(data.get("first_period"), data.get("last_period"))))
        return cards
    change, pct = data.get("sales_change"), data.get("sales_change_percent")
    trend, accent = _trend(change)
    cards.append(_card("previous_sales", "Previous Sales", prev, "units", _d(data.get("previous_period"), True)))
    cards.append(_card("current_sales", "Current Sales", cur, "units", _d(data.get("current_period"), True)))
    cards.append(_card("sales_change", "Change", change, "units_signed", None, trend, accent))
    cards.append(_card("sales_change_percent", "Change %", pct, "percent_signed", None, trend, accent))
    return cards


def _change_facts(data):
    keys = {"sales": "units_current", "previous_sales": "units_previous", "sales_change": "units_change",
            "sales_change_percent": "units_change_percent", "current_period": "current_period",
            "previous_period": "previous_period"}
    return {new: data[old] for old, new in keys.items() if data.get(old) is not None}


def _availability_gap(av: dict[str, Any]) -> dict[str, Any]:
    return {
        "title": "On-shelf availability can't be determined from the connected data",
        "message": av.get("reason") or "No inventory / stock records are available in the connected data.",
        "tables_found": av.get("tables_found") or [],
        "required": av.get("required_data") or [],
    }


# ----------------------------------------------------- builder
def build_answer_view(
    intent: str,
    entities: dict[str, Any],
    retrieval_result: dict[str, Any],
    root_cause_result: dict[str, Any],
) -> dict[str, Any]:
    sql = retrieval_result.get("results", {}).get("sql", {})
    data = sql.get("data", {}) or {}
    availability = sql.get("availability") or {}
    status = sql.get("status")

    scope = _scope(entities, data)
    view: dict[str, Any] = {
        "intent": intent, "status": "answered", "badge": None, "headline": "",
        "scope": {"store": scope["store"], "product": scope["product"], "label": scope["label"],
                  "period": _range(data.get("first_period"), data.get("last_period"))},
        "metric_cards": [], "table": None, "chart": None, "data_gaps": None,
        "diagnosis": None, "notes": [],
    }
    facts: dict[str, Any] = {}

    # ---- availability questions can be answered (as "unavailable") even with no sales rows
    if intent == "osa" or (intent == "ranking" and entities.get("metric") in ("osa", "inventory", "stock")):
        return _availability_view(intent, view, facts, scope, data, availability, sql, entities)

    if status in ("not_configured", "error"):
        view.update(status="no_data", headline="No data source is available for this question",
                    badge={"label": "No Data", "tone": "warning"})
        view["notes"].append(sql.get("warning") or "The data source could not be queried.")
        facts.update(no_data=True, source_error=True, warning=sql.get("warning"))
        return {"view": view, "facts": facts}

    if intent != "ranking" and (status == "empty" or not data):
        view.update(status="no_data", badge={"label": "No Data Found", "tone": "warning"},
                    headline=f"No sales records found for {scope['label']}")
        view["notes"].append(sql.get("warning") or "No matching rows were found in the connected data.")
        facts.update(no_data=True, warning=sql.get("warning"), **{k: v for k, v in _base_facts(scope, {}).items()})
        return {"view": view, "facts": facts}

    facts.update(_base_facts(scope, data))
    history = data.get("sales_history") or []
    period = view["scope"]["period"]
    days = data.get("n_periods")

    if intent == "quantity":
        total = data.get("total_units_all_periods")
        view["badge"] = {"label": "Units Sold", "tone": "info"}
        view["headline"] = f"{scope['label']}: {total:,.0f} units sold"
        view["metric_cards"] = [_card("units_sold", "Units Sold", total, "units",
                                      f"{period} · {_plural(days, _period_word())}" if period else None)]
        view["table"] = _history_table(history, scope)
        view["chart"] = _chart(history)
        facts.update(total_units=total, sales_history=[{"period": h["period"], "units": h["units"]} for h in history])

    elif intent == "revenue":
        view["badge"] = {"label": "Revenue", "tone": "info"}
        if not data.get("revenue_available"):
            view["headline"] = f"Revenue for {scope['label']} can't be calculated"
            view["status"] = "data_unavailable"
            view["data_gaps"] = {
                "title": "No selling prices in the connected data",
                "message": "Revenue needs a price on each sale (or a product price list), and none was found.",
                "tables_found": [], "required": ["A price per unit on each sales record, or a product price table."],
            }
            facts.update(revenue_available=False, total_units=data.get("total_units_all_periods"))
        else:
            rev = data["total_revenue"]
            view["headline"] = f"{scope['label']}: ${rev:,.2f} in revenue"
            view["metric_cards"] = [_card("revenue", "Revenue", rev, "currency2",
                                          f"{period} · {data.get('total_units_all_periods'):,.0f} units")]
            view["table"] = _history_table(history, scope, with_revenue=True, title="Revenue by date")
            view["chart"] = _chart(history, "currency", "Revenue by date", "revenue")
            if not data.get("revenue_complete"):
                view["notes"].append("Some sales records have no price, so this revenue figure is understated.")
            facts.update(total_revenue=rev, total_units=data.get("total_units_all_periods"),
                         revenue_complete=data.get("revenue_complete"))

    elif intent in ("sales_change", "trend"):
        view["badge"] = {"label": "Sales Trend" if intent == "trend" else "Sales Change", "tone": "info"}
        view["metric_cards"] = _change_cards(data)
        chg = data.get("sales_change")
        if chg is None:
            view["headline"] = f"{scope['label']}: only one period of data, so no change can be measured"
        elif intent == "trend" and len(history) > 1 and history[0]["units"]:
            first, last = history[0]["units"], history[-1]["units"]
            overall = (last - first) / first * 100
            verb = "fell" if overall < 0 else "rose" if overall > 0 else "stayed flat"
            view["headline"] = (f"{scope['label']}: sales {verb} from {first:,.0f} to {last:,.0f} units "
                                f"({overall:+.1f}%) over the period")
        else:
            verb = "fell" if chg < 0 else "rose" if chg > 0 else "was unchanged"
            view["headline"] = (f"{scope['label']}: sales {verb} {abs(data['sales_change_percent']):g}%"
                                if chg else f"{scope['label']}: sales were unchanged")
        # A trend question wants the whole series; a "did sales change?"
        # question only needs the two periods that were compared.
        shown = history if intent == "trend" else history[-2:]
        if len(shown) > 1:
            view["chart"] = _chart(shown, title="Units sold by date" if intent == "trend" else "Previous vs current period")
            view["table"] = _history_table(shown, scope, title="Units sold by date" if intent == "trend"
                                           else "Periods compared")
        facts.update(_change_facts(data))
        facts.update(sales_history=[{"period": h["period"], "units": h["units"]} for h in history],
                     peak=data.get("peak"), largest_drop=data.get("largest_drop"),
                     total_units=data.get("total_units_all_periods"))
        if intent == "trend":
            facts["units_first"], facts["units_last"] = (history[0]["units"], history[-1]["units"]) if history else (None, None)

    elif intent == "diagnostic":
        rc_status = root_cause_result.get("status")
        top = root_cause_result.get("top_potential_cause")
        view["metric_cards"] = _change_cards(data)[:1] if data.get("previous_sales") is None else [
            c for c in _change_cards(data) if c["key"] in ("previous_sales", "current_sales", "sales_change_percent")]
        if availability.get("status") == "available":
            view["metric_cards"].append(_card(
                "osa", "On-Shelf Availability", availability["osa"] * 100, "percent",
                f"{availability['in_stock_observations']} of {availability['observations']} days in stock (inventory records)"))
        if rc_status == "analyzed":
            view["badge"] = {"label": "Potential Cause — Not Confirmed", "tone": "warning"}
            view["headline"] = f"{top['cause']} is a potential driver of the change in {scope['label']}"
        elif rc_status == "no_supported_cause":
            view["badge"] = {"label": "No Supported Cause Found", "tone": "neutral"}
            view["headline"] = f"The available data doesn't explain the sales change for {scope['label']}"
        else:
            view["status"] = "insufficient_evidence"
            view["badge"] = {"label": "Cause Cannot Be Determined", "tone": "neutral"}
            view["headline"] = f"The cause of the sales change for {scope['label']} can't be determined from the connected data"
            view["data_gaps"] = {
                "title": "Data needed to explain why sales changed",
                "message": "These factors could not be assessed with the connected data:",
                "tables_found": availability.get("tables_found") or [],
                "required": [f"{m['factor']}: {m['reason']}" for m in root_cause_result.get("missing_evidence", [])],
            }
        view["diagnosis"] = {
            "status": rc_status, "top": top, "candidates": root_cause_result.get("ranked_potential_causes", []),
            "observations": root_cause_result.get("observations", []),
            "ruled_out": root_cause_result.get("ruled_out", []),
            "missing_evidence": root_cause_result.get("missing_evidence", []),
        }
        view["chart"] = _chart(history, title="Units sold by date") if len(history) > 1 else None
        facts.update(_change_facts(data))
        facts.update(largest_drop=data.get("largest_drop"), root_cause_status=rc_status,
                     observations=root_cause_result.get("observations", []),
                     ruled_out=root_cause_result.get("ruled_out", []),
                     missing_evidence=[m["factor"] for m in root_cause_result.get("missing_evidence", [])])
        if availability.get("status") == "available":
            facts.update(osa=availability["osa"], osa_source="inventory records",
                         out_of_stock_periods=availability.get("out_of_stock_periods"),
                         in_stock_observations=availability["in_stock_observations"],
                         observations_count=availability["observations"],
                         avg_units_when_in_stock=availability.get("avg_units_when_in_stock"),
                         avg_units_when_out_of_stock=availability.get("avg_units_when_out_of_stock"))
        else:
            facts.update(osa_status="unavailable", osa_unavailable_reason=availability.get("reason"))

    elif intent == "product_list":
        prods = data.get("products") or []
        view["badge"] = {"label": "Products Sold", "tone": "info"}
        names = [p.get("product_name") or p["sku"] for p in prods]
        store_txt = f"Store {scope['store']}" if scope["store"] else "all stores"
        view["headline"] = f"{_plural(len(prods), 'product')} sold in {store_txt}"
        view["metric_cards"] = [
            _card("products_sold", "Products Sold", len(prods), "count", period or None),
            _card("units_sold", "Total Units", data.get("total_units_all_periods"), "units"),
        ]
        show_rev = any(p.get("revenue") is not None for p in prods)
        cols = [{"key": "product", "label": "Product"}, {"key": "sku", "label": "SKU"},
                {"key": "units", "label": "Units Sold", "format": "units"}]
        if show_rev:
            cols.append({"key": "revenue", "label": "Revenue", "format": "currency2"})
        view["table"] = {"title": f"Products sold in {store_txt}", "columns": cols, "total_row": None,
                         "rows": [{"product": p.get("product_name") or p["sku"], "sku": p["sku"],
                                   "units": p["units"], "revenue": p.get("revenue")} for p in prods]}
        facts.update(products=[{"product_name": p.get("product_name") or p["sku"], "sku": p["sku"], "units": p["units"]}
                               for p in prods], n_products=len(prods), total_units=data.get("total_units_all_periods"))

    elif intent == "lost_sales":
        view["badge"] = {"label": "Estimate", "tone": "warning"}
        lv, lvol = data.get("lost_sales_value"), data.get("lost_sales_volume")
        if lv is not None:
            view["metric_cards"].append(_card("lost_sales_value", "Est. Lost Sales Value", lv, "currency2", "Estimated"))
        if lvol is not None:
            view["metric_cards"].append(_card("lost_sales_volume", "Est. Lost Units", lvol, "units", "Estimated"))
        view["headline"] = (f"Estimated lost sales for {scope['label']}" if view["metric_cards"]
                            else f"No lost-sales estimate available for {scope['label']}")
        view["notes"].append("Estimated from sales history vs. expected demand — not measured from stock records.")
        for k in ("lost_sales_value", "lost_sales_volume", "lost_sales_value_basis", "lost_sales_volume_basis", "lost_sales_warning"):
            if data.get(k) is not None:
                facts[k] = data[k]

    elif intent == "comparison":
        items = data.get("comparison_items") or []
        view["badge"] = {"label": "Comparison", "tone": "info"}
        view["headline"] = f"Comparison in {'Store ' + scope['store'] if scope['store'] else 'all stores'}"
        rows = []
        for it in items:
            label = it.get("product_name") or it.get("sku")
            if it.get("status") == "live":
                view["metric_cards"].append(_card(f"cmp_{it.get('sku')}", label, it.get("sales"), "units",
                                                  f"{it.get('sales_change_percent'):+g}% vs previous period",
                                                  *_trend(it.get("sales_change")))) 
            rows.append({"product": label, "previous": it.get("previous_sales"), "current": it.get("sales"),
                         "change_percent": it.get("sales_change_percent")})
        view["table"] = {"title": "Units by product (latest vs previous period)", "total_row": None, "rows": rows,
                         "columns": [{"key": "product", "label": "Product"},
                                     {"key": "previous", "label": "Previous", "format": "units"},
                                     {"key": "current", "label": "Current", "format": "units"},
                                     {"key": "change_percent", "label": "Change %", "format": "percent_signed"}]}
        facts["comparison_items"] = items

    elif intent == "ranking":
        ranking = data.get("ranking") or []
        view["badge"] = {"label": "Store Ranking", "tone": "info"}
        direction = data.get("direction", "worst")
        view["headline"] = (f"Store {ranking[0]['store_id']} performs {direction}" if ranking else "No stores to rank")
        if ranking:
            view["metric_cards"] = [_card("top_store", f"{direction.title()} Store", f"Store {ranking[0]['store_id']}", "text",
                                          f"{ranking[0]['value']:g} units in {_d(data.get('period'), True)}")]
        view["table"] = {"title": "Stores ranked by units (latest period)", "total_row": None,
                         "columns": [{"key": "rank", "label": "#"}, {"key": "store", "label": "Store"},
                                     {"key": "value", "label": "Units", "format": "units"}],
                         "rows": [{"rank": i + 1, "store": f"Store {r['store_id']}", "value": r["value"]}
                                  for i, r in enumerate(ranking[:10])]}
        facts.update(ranking=ranking, direction=direction, metric_name=data.get("metric_name"), period=data.get("period"))

    else:  # analytical / general -> a compact summary, not a sales-change dump
        view["badge"] = {"label": "Sales Summary", "tone": "info"}
        total, rev = data.get("total_units_all_periods"), data.get("total_revenue")
        view["headline"] = f"{scope['label']}: {total:,.0f} units" + (f" · ${rev:,.2f} revenue" if rev is not None else "")
        view["metric_cards"] = [_card("units_sold", "Units Sold", total, "units", period or None)]
        if rev is not None:
            view["metric_cards"].append(_card("revenue", "Revenue", rev, "currency2", period or None))
        view["table"] = _history_table(history, scope) if history else None
        facts.update(total_units=total, total_revenue=rev, n_products=data.get("n_products"))

    return {"view": view, "facts": facts}


def _availability_view(intent, view, facts, scope, data, availability, sql, entities):
    if intent == "ranking":
        view["badge"] = {"label": "Store Ranking", "tone": "info"}

    if availability.get("status") != "available":
        view.update(status="data_unavailable",
                    badge={"label": "OSA Not Available", "tone": "warning"},
                    headline=f"On-shelf availability for {scope['label']} can't be determined from the connected data")
        view["data_gaps"] = _availability_gap(availability)
        facts.update(osa_status="unavailable", osa_unavailable_reason=availability.get("reason"),
                     required_data=availability.get("required_data"), tables_found=availability.get("tables_found"),
                     store=scope["store"], product_name=scope["product"])
        return {"view": view, "facts": {k: v for k, v in facts.items() if v is not None}}

    if intent == "ranking":
        ranking = data.get("ranking") or []
        view["headline"] = f"Store {ranking[0]['store_id']} has the {data.get('direction')} on-shelf availability" if ranking else "No stores to rank"
        view["table"] = {"title": "Stores ranked by measured OSA", "total_row": None,
                         "columns": [{"key": "rank", "label": "#"}, {"key": "store", "label": "Store"},
                                     {"key": "value", "label": "OSA", "format": "percent_frac"}],
                         "rows": [{"rank": i + 1, "store": f"Store {r['store_id']}", "value": r["value"]}
                                  for i, r in enumerate(ranking[:10])]}
        facts.update(ranking=ranking, direction=data.get("direction"), metric_name="osa")
        return {"view": view, "facts": facts}

    osa = availability["osa"]
    view["badge"] = {"label": "On-Shelf Availability", "tone": "info"}
    view["headline"] = f"{scope['label']}: on-shelf availability {osa * 100:.1f}%"
    view["metric_cards"] = [
        _card("osa", "On-Shelf Availability", osa * 100, "percent",
              f"{availability['in_stock_observations']} of {availability['observations']} days in stock"),
        _card("days_out_of_stock", "Days Out of Stock", availability["out_of_stock_observations"], "count",
              _range(availability.get("first_period"), availability.get("last_period"))),
    ]
    rows = [{"date": _d(r["period"], True), "in_stock": f"{r['in_stock']} of {r['observations']}",
             "on_hand": r["on_hand_qty"]} for r in availability.get("by_period", [])]
    view["table"] = {"title": "Stock records by date", "total_row": None, "rows": rows,
                     "columns": [{"key": "date", "label": "Date"}, {"key": "in_stock", "label": "In stock"},
                                 {"key": "on_hand", "label": "On hand (units)", "format": "units"}]}
    view["chart"] = {"type": "bar", "title": "On-shelf availability by date", "unit": "percent",
                     "points": [{"label": _d(r["period"]), "value": r["osa"] * 100} for r in availability.get("by_period", [])]}
    facts.update(store=scope["store"], product_name=scope["product"], osa=osa, osa_source="inventory records",
                 in_stock_observations=availability["in_stock_observations"], observations_count=availability["observations"],
                 out_of_stock_periods=availability.get("out_of_stock_periods"),
                 first_period=availability.get("first_period"), last_period=availability.get("last_period"))
    return {"view": view, "facts": {k: v for k, v in facts.items() if v is not None}}
