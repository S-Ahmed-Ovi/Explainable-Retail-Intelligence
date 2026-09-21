"""
Regression tests for the "question-aware answers" fixes:

  Bug 1/3/4  every question got the same sales-change bundle / cards -> now the
             intent decides the calculation, the cards, and the facts.
  Bug 2      OSA was shown from a sales-derived proxy with no inventory data ->
             OSA only from real inventory; otherwise "cannot be determined".

Ground truth used throughout (mirrors the manually-verified example): Store 101 +
Bread 500g sold 15 + 17 + 16 + 18 + 5 + 4 + 3 = 78 units at 2.50 = 195.00.
"""
from __future__ import annotations

from unittest import mock

import pandas as pd
import pytest

from graph_rag.calculations import availability as av
from graph_rag.schema.mapping import map_schema_to_retail_entities
from orchestration.answer_view import build_answer_view
from orchestration.pipeline import RetailIntelligencePipeline
from llm.explainer import LLMExplainer

UNITS = [15, 17, 16, 18, 5, 4, 3]
DAYS = [f"2026-09-{d:02d}" for d in range(8, 15)]


def _period_sales():
    rows = []
    for d, u in zip(DAYS, UNITS):                                # Store 101 / Bread
        rows.append({"store_id": "101", "sku": "SKU-1002", "period_start": d, "period_end": d,
                     "qty_sold": float(u), "revenue": u * 2.5, "priced_qty": float(u)})
    for d in DAYS:                                               # Store 101 / Milk (other product)
        rows.append({"store_id": "101", "sku": "SKU-1001", "period_start": d, "period_end": d,
                     "qty_sold": 30.0, "revenue": 30 * 1.99, "priced_qty": 30.0})
    for d in DAYS:                                               # Store 102 / Bread (other store)
        rows.append({"store_id": "102", "sku": "SKU-1002", "period_start": d, "period_end": d,
                     "qty_sold": 20.0, "revenue": 50.0, "priced_qty": 20.0})
    return pd.DataFrame(rows)


def _inventory(out_of_stock_last=3):
    rows = []
    for i, d in enumerate(DAYS):
        on_hand = 0 if i >= len(DAYS) - out_of_stock_last else 40 - 5 * i
        rows.append({"store_id": "101", "sku": "SKU-1002", "period_start": d, "on_hand_qty": on_hand})
    return pd.DataFrame(rows)


class _Result:
    def __init__(self, inventory=None):
        ps = _period_sales()
        self.period_sales_df = ps
        self.report_df = pd.DataFrame({
            "store_id": ps["store_id"], "sku": ps["sku"], "period_start": ps["period_start"],
            "actual_sales": ps["qty_sold"], "osa_percent": 0.31,      # sales-derived PROXY: must never surface
        })
        self.products_df = pd.DataFrame([
            {"sku": "SKU-1002", "product_name": "Bread 500g"}, {"sku": "SKU-1001", "product_name": "Milk 1 Liter"}])
        self.calculations = []
        self.inventory_df = inventory
        self.inventory_status = {"code": "ok" if inventory is not None else "no_inventory_table",
                                 "reason": "" if inventory is not None else "No table with stock-on-hand quantities was found."}
        self.source_tables = ["products", "sales", "stores"]


def _run(question, inventory=None):
    result = _Result(inventory)
    with mock.patch("retrieval.sql.retriever.resolve_default_source", return_value=("p", "s")), \
         mock.patch("retrieval.sql.retriever.report_cache.get_report", return_value=result), \
         mock.patch("orchestration.pipeline.RetailIntelligencePipeline._extract_products",
                    side_effect=lambda q, ql: ([{"sku": "SKU-1002", "product_name": "Bread 500g"}]
                                               if "bread" in ql else [])), \
         mock.patch("calculation_trace.trace.resolve_default_source", return_value=(None, None)):
        return RetailIntelligencePipeline().run(question)


def _card_keys(out):
    return [c["key"] for c in out["answer_view"]["metric_cards"]]


# --------------------------------------------------------------- intent detection
@pytest.mark.parametrize("question,intent", [
    ("How many units of Bread 500g were sold in Store 101?", "quantity"),
    ("Show me the sales trend for Bread 500g in Store 101.", "trend"),
    ("Did Bread 500g sales decrease in Store 101?", "sales_change"),
    ("Why did Bread 500g sales decrease in Store 101?", "diagnostic"),
    ("What is the on-shelf availability for Bread 500g in Store 101?", "osa"),
    ("What was the sales revenue for Bread 500g in Store 101?", "revenue"),
    ("What products were sold in Store 101?", "product_list"),
    ("Did sales go down vs last week for Bread 500g?", "sales_change"),
    ("What's the OSA for Bread 500g?", "osa"),
    ("Was Bread 500g out of stock in Store 101?", "osa"),
    ("How many Bread 500g did Store 101 sell?", "quantity"),
    ("Show revenue over time for Bread 500g", "revenue"),
    ("Compare Bread 500g and Milk 1 Liter", "comparison"),
    ("Which store performs worst?", "ranking"),
])
def test_intent_detection(question, intent):
    p = RetailIntelligencePipeline()
    assert p.detect_intent(p.understand_question(question)) == intent


# --------------------------------------------------------------- Bug 1 / 3: cards match the question
def test_quantity_question_shows_only_units_and_correct_total():
    out = _run("How many units of Bread 500g were sold in Store 101?")
    view = out["answer_view"]
    assert _card_keys(out) == ["units_sold"]
    assert view["metric_cards"][0]["value"] == 78 and view["metric_cards"][0]["format"] == "units"
    # evidence rows straight from the data: date / store / product / units, scoped correctly
    rows = view["table"]["rows"]
    assert [r["units"] for r in rows] == [float(u) for u in UNITS]
    assert {r["store"] for r in rows} == {"Store 101"} and {r["product"] for r in rows} == {"Bread 500g"}
    assert view["table"]["total_row"]["units"] == 78
    # no sales-change cards, no sales-change facts handed to the explanation
    assert not {"previous_sales", "current_sales", "sales_change", "sales_change_percent"} & set(_card_keys(out))
    fact_names = {f["metric"] for f in out["evidence_package"]["facts"]}
    assert not {"units_change", "units_previous", "units_current", "osa"} & fact_names
    assert "78 units" in out["explanation"]["explanation"]
    assert "%" not in out["explanation"]["explanation"]
    assert view["badge"]["label"] != "Insufficient Evidence"


def test_revenue_question_shows_revenue_only():
    out = _run("What was the sales revenue for Bread 500g in Store 101?")
    assert _card_keys(out) == ["revenue"]
    assert out["answer_view"]["metric_cards"][0]["value"] == 195.0
    assert "195.00" in out["explanation"]["explanation"]


def test_sales_change_question_shows_previous_current_change_and_percent():
    out = _run("Did Bread 500g sales decrease in Store 101?")
    cards = {c["key"]: c["value"] for c in out["answer_view"]["metric_cards"]}
    assert cards == {"previous_sales": 4.0, "current_sales": 3.0, "sales_change": -1.0, "sales_change_percent": -25.0}
    assert all(c["format"] != "currency" for c in out["answer_view"]["metric_cards"])   # units, never "$"
    assert out["explanation"]["explanation"].startswith("Yes")


def test_trend_question_returns_full_series():
    out = _run("Show me the sales trend for Bread 500g in Store 101.")
    assert [p["value"] for p in out["answer_view"]["chart"]["points"]] == [float(u) for u in UNITS]
    assert len(out["answer_view"]["table"]["rows"]) == 7


def test_product_list_scoped_to_store_and_sorted():
    out = _run("What products were sold in Store 101?")
    rows = out["answer_view"]["table"]["rows"]
    assert [(r["product"], r["units"]) for r in rows] == [("Milk 1 Liter", 210.0), ("Bread 500g", 78.0)]
    assert _card_keys(out) == ["products_sold", "units_sold"]


# --------------------------------------------------------------- Bug 2: OSA needs real evidence
def test_osa_without_inventory_is_unavailable_and_never_a_number():
    out = _run("What is the on-shelf availability for Bread 500g in Store 101?")
    view, text = out["answer_view"], out["explanation"]["explanation"]
    assert view["status"] == "data_unavailable"
    assert view["metric_cards"] == [] and view["chart"] is None
    assert view["badge"]["label"] == "OSA Not Available"
    assert view["data_gaps"]["required"] and "products" in view["data_gaps"]["tables_found"]
    assert "31" not in text and "%" not in text                    # the 0.31 proxy never leaks
    assert "cannot" in text.lower() or "can't" in text.lower()
    assert out["explanation"]["mode"] == "deterministic"           # never left to an LLM
    assert not {"osa", "sales", "previous_sales"} & {f["metric"] for f in out["evidence_package"]["facts"]}


def test_osa_with_real_inventory_is_calculated_from_it():
    out = _run("What is the on-shelf availability for Bread 500g in Store 101?", inventory=_inventory())
    view = out["answer_view"]
    osa_card = next(c for c in view["metric_cards"] if c["key"] == "osa")
    assert abs(osa_card["value"] - 4 / 7 * 100) < 1e-6              # 4 of 7 days in stock
    assert view["data_gaps"] is None and view["status"] == "answered"
    assert "57.1%" in out["explanation"]["explanation"]
    assert "previous_sales" not in _card_keys(out)                  # no sales cards next to OSA


# --------------------------------------------------------------- Bug 2 / 4: root cause only with evidence
def test_why_question_without_inventory_says_cause_cannot_be_determined():
    out = _run("Why did Bread 500g sales decrease in Store 101?")
    view, text = out["answer_view"], out["explanation"]["explanation"]
    assert out["root_cause_analysis"]["status"] == "insufficient_evidence"
    assert out["root_cause_analysis"]["top_potential_cause"] is None
    assert view["badge"]["label"] == "Cause Cannot Be Determined"
    assert "can't tell you why" in text
    assert "unchanged (2.50)" in text                               # price factor genuinely checked from sales rows
    assert "100%" not in text and "confidence" not in text.lower()
    # "no supported cause" is an honest, data-limited answer: a warning, not a failed analysis
    checks = {c["check"]: c["status"] for c in out["validation"]["checks"]}
    assert checks["Potential Root Cause Exists"] == "warning"
    assert checks["Root Cause Classification"] == "not_applicable"
    assert checks["Inventory Evidence Available"] == "warning"


def test_why_question_with_inventory_finds_evidence_backed_cause():
    out = _run("Why did Bread 500g sales decrease in Store 101?", inventory=_inventory())
    rc = out["root_cause_analysis"]
    assert rc["status"] == "analyzed"
    top = rc["top_potential_cause"]
    assert top["grounded_in"] == "inventory_records" and 0 < top["confidence"] <= 1
    assert any("out of stock" in e for e in top["evidence"])
    assert out["answer_view"]["badge"]["label"] == "Potential Cause — Not Confirmed"
    assert "potential cause, not a proven one" in out["explanation"]["explanation"]


def test_why_question_with_inventory_but_no_stockouts_finds_no_cause():
    out = _run("Why did Bread 500g sales decrease in Store 101?", inventory=_inventory(out_of_stock_last=0))
    assert out["root_cause_analysis"]["status"] == "no_supported_cause"
    assert out["answer_view"]["badge"]["label"] == "No Supported Cause Found"


# --------------------------------------------------------------- validation is question-aware
def test_validator_does_not_check_sales_change_for_a_units_question():
    out = _run("How many units of Bread 500g were sold in Store 101?")
    statuses = {c["check"]: c["status"] for c in out["validation"]["checks"]}
    assert statuses["Sales Change Calculation"] == "not_required"
    assert statuses["Calculation Trace Exists"] == "passed"
    assert [s["metric"] for s in out["calculation_trace"]] == ["Units Sold"]


# --------------------------------------------------------------- availability calculation
def test_compute_osa_formula_and_scope():
    inv = pd.concat([_inventory(), pd.DataFrame([{"store_id": "102", "sku": "SKU-1002", "period_start": DAYS[0], "on_hand_qty": 9}])])
    r = av.compute_osa(inv, _period_sales(), store="101", sku="SKU-1002")
    assert (r["in_stock_observations"], r["observations"]) == (4, 7)
    assert r["out_of_stock_periods"] == DAYS[4:]
    assert r["avg_units_when_in_stock"] == pytest.approx(sum(UNITS[:4]) / 4)
    assert r["avg_units_when_out_of_stock"] == pytest.approx(sum(UNITS[4:]) / 3)
    assert av.compute_osa(inv, None, store="999")["status"] == "unavailable"
    assert av.compute_osa(None)["status"] == "unavailable"


# --------------------------------------------------------------- robustness fixes found while testing
def test_schema_mapping_prefers_sku_over_product_id_regardless_of_column_order():
    saved = []

    class Store:
        def save_schema_mapping(self, m):
            saved.append(m)

    # `product_id` declared BEFORE `sku` used to win the `sku` field (column-order tie-break),
    # silently disabling product-name lookup.
    map_schema_to_retail_entities({"products": ["product_id", "sku", "product_name"]}, "p", "s", Store())
    sku_map = next(m for m in saved if m.retail_entity == "Product" and m.retail_field == "sku")
    assert sku_map.raw_column == "sku"


def test_explanations_read_like_prose_not_templates():
    out = _run("How many units of Bread 500g were sold in Store 101?")
    text = out["explanation"]["explanation"]
    for label in ("Answer:", "Summary:", "Supporting facts:", "Limitation:", "What happened:"):
        assert label not in text


def test_explainer_never_calls_llm_for_unavailable_osa():
    explainer = LLMExplainer()
    explainer.client = mock.Mock()                       # would blow up / be recorded if used
    pkg = {"intent": "osa", "facts": [{"source": "sql", "metric": "osa_status", "value": "unavailable"},
                                      {"source": "sql", "metric": "store", "value": "101"}]}
    result = explainer.explain("What is the OSA in store 101?", pkg)
    explainer.client.chat.completions.create.assert_not_called()
    assert result["mode"] == "deterministic"


def test_groq_prompt_only_contains_facts_relevant_to_the_question():
    """The LLM path must not be handed sales-change / OSA figures for a units question."""
    out = _run("How many units of Bread 500g were sold in Store 101?")
    explainer = LLMExplainer()
    prompt = explainer.build_prompt("How many units of Bread 500g were sold in Store 101?", out["evidence_package"])
    text = prompt["user_prompt"]
    assert "total_units" in text and "78" in text
    for leaked in ("units_change", "units_previous", "osa_percent", "sales_change_percent"):
        assert leaked not in text
