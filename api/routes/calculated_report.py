"""
api/routes/calculated_report.py

Serves /api/v1/calculated-report and its per-row lineage sub-resource from
REAL data, by running the existing graph_rag pipeline end-to-end:

    db_project (registered SQL source)
        -> schema discovery + retail-entity mapping (graph_rag.schema)
        -> raw Sales pulled through db_project only (never a raw driver)
        -> CalculationEngine (graph_rag.calculations) -- the exact
           Baseline -> Trending -> Expected Sales -> OOS -> Lost Sales
           chain, each step emitting a Calculation record with lineage

This mirrors what api/routes/ask.py already does for the /ask endpoint,
so the same registered database (or uploaded file) powers both endpoints.
Computation is non-blocking -- see _get_report_or_processing below.
"""
from __future__ import annotations

import math
from typing import Any, Optional

from fastapi import APIRouter, HTTPException, Query

from db_project.defaults import resolve_default_source
from graph_rag import report_cache
from graph_rag.business_rules import rules as br

router = APIRouter()

_RULES_BY_ID = {r.rule_id: r for r in br.get_approved_rules()}

# Order the per-row Calculation records are shown in the lineage panel --
# mirrors the dependency chain in graph_rag/calculations/engine.py.
_LINEAGE_ORDER = ["Baseline", "ExpectedSales", "LSM", "LostSalesVolume", "OSA", "LostSalesValue"]


def _nn(value: Any) -> Any:
    """None-safe float coercion -- pandas NaN must never leak into JSON."""
    if value is None:
        return None
    try:
        f = float(value)
    except (TypeError, ValueError):
        return value
    return None if math.isnan(f) else f


def _resolve_project_source(project_id: Optional[str], source_name: Optional[str]) -> tuple[str, str]:
    project_id, source_name = resolve_default_source(project_id, source_name)
    if not project_id or not source_name:
        raise HTTPException(
            status_code=400,
            detail=(
                "No data source connected yet. Connect a database or upload a "
                "CSV/XLSX/JSON/Parquet file via the Settings page (or "
                "POST /api/v1/projects/{project_id}/sources/sql, /sources/nosql, "
                "or /uploads/{filename}/use) -- it becomes the active source "
                "immediately, no restart needed. You can also pass "
                "?project_id=&source_name= explicitly to target a specific one."
            ),
        )
    return project_id, source_name


def _get_report_or_processing(project_id: str, source_name: str, refresh: bool = False):
    """
    Non-blocking: returns the computed report if ready. If the pipeline is
    still running (first request for this source, or a forced refresh),
    returns None immediately instead of blocking the HTTP request -- and by
    extension any reverse proxy/load balancer in front of it -- for
    however long a customer's dataset takes to ingest. Callers should
    return the "processing" shape below and let the client poll again.
    """
    status = report_cache.get_status(project_id, source_name, refresh=refresh)
    if status["status"] == "error":
        raise HTTPException(
            status_code=400,
            detail=f"Could not compute the calculated report from source '{source_name}': {status['error']}",
        )
    if status["status"] == "running":
        return None
    return status["result"]


def _describe(business_rule: str) -> str:
    rule = _RULES_BY_ID.get(business_rule)
    return rule.description if rule else ""


def _row_dict(store_id: str, sku: str, period_start: str, r: dict, calculation_id: str) -> dict:
    return {
        "store_id": store_id,
        "sku": sku,
        "period_start": period_start,
        "expected_sales": _nn(r.get("expected_sales")),
        "actual_sales": _nn(r.get("actual_sales")),
        "is_oos": bool(r.get("is_oos")),
        "shortfall_weight": _nn(r.get("shortfall_weight")),
        "lost_sales_volume": _nn(r.get("lost_sales_volume")),
        "osa_percent": _nn(r.get("osa_percent")),
        "lost_sales_value": _nn(r.get("lost_sales_value")),
        "calculation_id": calculation_id,
    }


@router.get("/calculated-report")
def get_calculated_report(
    project_id: Optional[str] = Query(default=None),
    source_name: Optional[str] = Query(default=None),
    store: Optional[str] = Query(default=None),
    sku: Optional[str] = Query(default=None),
    oos_only: bool = Query(default=False),
    refresh: bool = Query(default=False, description="Force re-running discovery + calculations against the live DB"),
):
    """
    Every store x SKU x period the calculation engine has scored, computed
    live from the registered database.

    Non-blocking: the first call for a given source (or one with
    refresh=true) starts computation in the background and immediately
    returns {"status": "processing"} rather than holding the connection
    open for however long a real dataset takes to ingest -- poll this same
    endpoint again (e.g. every 2s) until it returns the report. Falls back
    to nothing silently -- if the DB isn't reachable this raises a 400 with
    the real error, it never serves mock numbers.
    """
    project_id, source_name = _resolve_project_source(project_id, source_name)
    result = _get_report_or_processing(project_id, source_name, refresh=refresh)
    if result is None:
        return {"status": "processing", "project_id": project_id, "source_name": source_name}
    df = result.report_df

    if df.empty:
        return {"status": "done", "rows": [], "stores": [], "skus": []}

    # Each row's "identity" calc is its LostSalesValue record -- last link
    # in the per-row lineage chain -- so the lineage endpoint can look the
    # whole chain back up from calculation_id alone.
    calc_id_by_key: dict[tuple[str, str, str], str] = {
        (c.store_id, c.sku, c.period_start): c.calculation_id
        for c in result.calculations
        if c.metric_name == "LostSalesValue"
    }

    rows = []
    for _, r in df.iterrows():
        s, k, p = str(r["store_id"]), str(r["sku"]), str(r["period_start"])
        if store and s != store:
            continue
        if sku and k != sku:
            continue
        if oos_only and not bool(r.get("is_oos")):
            continue
        rows.append(_row_dict(s, k, p, r.to_dict(), calc_id_by_key.get((s, k, p), f"calc_{s}_{k}_{p}")))

    stores = sorted(df["store_id"].astype(str).unique().tolist())
    skus = sorted(df["sku"].astype(str).unique().tolist())

    return {"status": "done", "rows": rows, "stores": stores, "skus": skus}


@router.get("/calculated-report/{calculation_id}/lineage")
def get_row_lineage(
    calculation_id: str,
    project_id: Optional[str] = Query(default=None),
    source_name: Optional[str] = Query(default=None),
):
    """
    Full calculation lineage for one row, walked back from its
    LostSalesValue Calculation record through Baseline -> Expected Sales ->
    OOS/Shortfall -> Lost Sales Volume -> OSA -> Lost Sales Value -- the
    exact records graph_rag.calculations.engine emitted for this
    store/SKU/period, each with its real formula, business rule, version,
    parameters, and output value (no placeholder math).
    """
    project_id, source_name = _resolve_project_source(project_id, source_name)
    result = _get_report_or_processing(project_id, source_name)
    if result is None:
        return {"status": "processing", "project_id": project_id, "source_name": source_name}

    by_id = {c.calculation_id: c for c in result.calculations}
    anchor = by_id.get(calculation_id)
    if anchor is None:
        raise HTTPException(status_code=404, detail=f"Unknown calculation_id '{calculation_id}'")

    key = (anchor.store_id, anchor.sku, anchor.period_start)
    calcs_by_metric = {
        c.metric_name: c
        for c in result.calculations
        if (c.store_id, c.sku, c.period_start) == key
    }
    ordered = [calcs_by_metric[m] for m in _LINEAGE_ORDER if m in calcs_by_metric]

    steps = [
        {
            "step": i + 1,
            "metric": c.metric_name,
            "formula": c.formula,
            "business_rule": c.business_rule,
            "business_rule_version": c.business_rule_version,
            "description": _describe(c.business_rule),
            "inputs": c.parameters,
            "result": _nn(c.output_value) if c.metric_name != "LSM" else c.output_value,
        }
        for i, c in enumerate(ordered)
    ]

    df = result.report_df
    match = df[
        (df["store_id"].astype(str) == key[0])
        & (df["sku"].astype(str) == key[1])
        & (df["period_start"].astype(str) == key[2])
    ]
    row_data = match.iloc[0].to_dict() if len(match) else {}
    lsv_calc = calcs_by_metric.get("LostSalesValue", anchor)
    row = _row_dict(key[0], key[1], key[2], row_data, lsv_calc.calculation_id)

    evidence = [
        f"sales:{key[0]}:{key[1]}:{key[2]} -- raw POS record pulled live via db_project source '{source_name}'",
        f"calculation:{anchor.calculation_id} -- {anchor.metric_name} computed {anchor.calculation_timestamp}",
    ]

    return {"status": "done", "row": row, "steps": steps, "evidence": evidence}
