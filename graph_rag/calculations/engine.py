"""
graph_rag/calculations/engine.py

Owns metrics/, calculations/, business_rules/ — "the only place numbers and
rule logic are produced" (Task Distribution Sec. 2). Runs the fixed
dependency chain from Architecture Doc Sec. 9:

    Sales -> Inventory -> OSA -> Baseline -> Expected Sales -> LSM -> Lost Sales

deterministically (Rule 3/4: the LLM never computes numbers), and emits one
Calculation record (records.Calculation) per derived value, each carrying
input data, formula, parameters, business rule, scope, output value,
timestamp, and lineage — exactly the contract the retrieval/LLM layers
consume (Task Distribution Sec. 5).

The row-level math is a direct, verified port of the impulse_lsm reference
pipeline (stages 1-9), which already has a passing test suite against real
POS/inventory fixtures — reused rather than re-derived (see
calculations/README.md for why each formula and threshold was chosen).
"""
from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from graph_rag import config
from graph_rag.business_rules import rules as br
from graph_rag.calculations.records import Calculation
from graph_rag.calculations.stages import (
    ingestion_prep,
    corrected_sales,
    baseline as baseline_stage,
    trending,
    expected_sales as expected_sales_stage,
    oos_detection,
    lost_sales_volume,
    osa_percent,
    lost_sales_value,
)


@dataclass
class CalculationResult:
    report_df: pd.DataFrame
    calculations: list[Calculation]
    # Period-level aggregation of the raw sales rows (store, sku, period ->
    # qty_sold, revenue, priced_qty). This is the exact aggregation every
    # downstream stage starts from, exposed so quantity / revenue questions
    # read the same numbers instead of re-deriving them.
    period_sales: pd.DataFrame | None = None


class CalculationEngine:
    """Deterministic Python calculation engine. No LLM call anywhere in this
    class (Architectural Rule #3)."""

    def __init__(self, project_id: str) -> None:
        self.project_id = project_id

    def run(
        self,
        raw_sales: pd.DataFrame,
        ranging_df: pd.DataFrame | None = None,
        exclusions_df: pd.DataFrame | None = None,
        promotions_df: pd.DataFrame | None = None,
        product_prices: pd.DataFrame | None = None,
    ) -> CalculationResult:
        calcs: list[Calculation] = []

        period_sales = ingestion_prep.run(raw_sales)
        corrected = corrected_sales.run(period_sales)
        baseline = baseline_stage.run(corrected)
        trend = trending.run(baseline)
        expected = expected_sales_stage.run(baseline, trend)

        actual_sales = period_sales[["store_id", "sku", "period_start", "qty_sold"]]
        oos = oos_detection.run(expected, actual_sales, ranging_df, exclusions_df, promotions_df)
        with_volume = lost_sales_volume.run(oos)
        with_osa = osa_percent.run(with_volume)

        prices = product_prices if product_prices is not None else pd.DataFrame(columns=["sku", "unit_retail_price"])
        final_df = lost_sales_value.run(with_osa, prices)

        # ── emit Calculation records for every (store, sku, period) row ──
        # Baseline calc ids are needed first since Expected Sales' lineage
        # points back to them (mirrors the Sec. 12 worked example exactly:
        # Lost Sales -> Calculation -> Expected Sales -> Baseline calculation
        # -> raw Sales -> Business rule).
        baseline_calc_ids: dict[tuple[str, str, str], str] = {}
        for _, row in baseline.iterrows():
            is_insufficient = bool(pd.isna(row["baseline_rate"]))
            calc = Calculation(
                metric_name="Baseline",
                project_id=self.project_id,
                store_id=str(row["store_id"]), sku=str(row["sku"]),
                period_start=row["as_of_period"], period_end=row["as_of_period"],
                formula=br.BASELINE_RULE.full_id,
                parameters=br.BASELINE_RULE.parameters,
                business_rule=br.BASELINE_RULE.rule_id,
                business_rule_version=br.BASELINE_RULE.version,
                # Cold-start rows (no prior self-history, no peer average)
                # carry no fabricated baseline -- output_value is None and
                # value_type is flagged evidence_gap, matching the
                # LostSalesValue "missing price" pattern below, instead of
                # ever leaking the current period's own actual into its
                # own baseline (audit finding #23).
                output_value=None if is_insufficient else float(row["baseline_rate"]),
                input_refs=[f"sales:{row['store_id']}:{row['sku']}"],
                value_type="evidence_gap" if is_insufficient else "derived_metric",
            )
            calcs.append(calc)
            baseline_calc_ids[(str(row["store_id"]), str(row["sku"]), row["as_of_period"])] = calc.calculation_id

        expected_calc_ids: dict[tuple[str, str, str], str] = {}
        for _, row in expected.iterrows():
            key = (str(row["store_id"]), str(row["sku"]), row["as_of_period"])
            is_insufficient = bool(pd.isna(row["expected_sales"]))
            calc = Calculation(
                metric_name="ExpectedSales",
                project_id=self.project_id,
                store_id=key[0], sku=key[1],
                period_start=row["as_of_period"], period_end=row["as_of_period"],
                formula=br.EXPECTED_SALES_RULE.full_id,
                parameters={"trending_index": float(row["trending_index"])},
                business_rule=br.EXPECTED_SALES_RULE.rule_id,
                business_rule_version=br.EXPECTED_SALES_RULE.version,
                output_value=None if is_insufficient else float(row["expected_sales"]),
                lineage=[baseline_calc_ids[key]] if key in baseline_calc_ids else [],
                value_type="evidence_gap" if is_insufficient else "derived_metric",
            )
            calcs.append(calc)
            expected_calc_ids[key] = calc.calculation_id

        for _, row in final_df.iterrows():
            key = (str(row["store_id"]), str(row["sku"]), row["period_start"])
            lineage = [expected_calc_ids[key]] if key in expected_calc_ids else []

            lsm_calc = Calculation(
                metric_name="LSM",
                project_id=self.project_id,
                store_id=key[0], sku=key[1],
                period_start=row["period_start"], period_end=row["period_start"],
                formula=br.OOS_DETECTION_RULE.full_id,
                parameters=br.OOS_DETECTION_RULE.parameters,
                business_rule=br.OOS_DETECTION_RULE.rule_id,
                business_rule_version=br.OOS_DETECTION_RULE.version,
                output_value=float(row.get("shortfall_weight", 0.0)),
                lineage=lineage,
                value_type="derived_metric",
            )
            calcs.append(lsm_calc)

            lsv_calc = Calculation(
                metric_name="LostSalesVolume",
                project_id=self.project_id,
                store_id=key[0], sku=key[1],
                period_start=row["period_start"], period_end=row["period_start"],
                formula=br.LOST_SALES_VOLUME_RULE.full_id,
                parameters={},
                business_rule=br.LOST_SALES_VOLUME_RULE.rule_id,
                business_rule_version=br.LOST_SALES_VOLUME_RULE.version,
                output_value=float(row["lost_sales_volume"]),
                input_refs=[f"actual_sales:{key[0]}:{key[1]}:{key[2]}"],
                lineage=lineage + [lsm_calc.calculation_id],
                value_type="derived_metric",
            )
            calcs.append(lsv_calc)

            osa_calc = Calculation(
                metric_name="OSA",
                project_id=self.project_id,
                store_id=key[0], sku=key[1],
                period_start=row["period_start"], period_end=row["period_start"],
                formula=br.OSA_PERCENT_RULE.full_id,
                parameters={},
                business_rule=br.OSA_PERCENT_RULE.rule_id,
                business_rule_version=br.OSA_PERCENT_RULE.version,
                output_value=float(row["osa_percent"]),
                lineage=[lsv_calc.calculation_id],
                value_type="derived_metric",
            )
            calcs.append(osa_calc)

            lsval = row.get("lost_sales_value")
            lsv_value_calc = Calculation(
                metric_name="LostSalesValue",
                project_id=self.project_id,
                store_id=key[0], sku=key[1],
                period_start=row["period_start"], period_end=row["period_start"],
                formula=br.LOST_SALES_VALUE_RULE.full_id,
                parameters={"retail_price": None if pd.isna(row.get("retail_price")) else float(row.get("retail_price"))},
                business_rule=br.LOST_SALES_VALUE_RULE.rule_id,
                business_rule_version=br.LOST_SALES_VALUE_RULE.version,
                output_value=None if pd.isna(lsval) else float(lsval),
                lineage=[lsv_calc.calculation_id],
                value_type="derived_metric" if not pd.isna(lsval) else "evidence_gap",
            )
            calcs.append(lsv_value_calc)

        return CalculationResult(report_df=final_df, calculations=calcs, period_sales=period_sales)
