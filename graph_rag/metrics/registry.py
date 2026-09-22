"""
graph_rag/metrics/registry.py

"The only place numbers are computed" is metrics/ + calculations/ together
(Architecture Doc Sec. 4). This module is the *registry* half: it declares
what each metric in the fixed dependency chain

    Sales -> Inventory -> OSA -> Baseline -> Expected Sales -> LSM -> Lost Sales

(Sec. 9) actually is — its name, the retail entity/node it corresponds to
in the Knowledge Graph (Diagram 4), the business rule that governs its
calculation, and what it depends on. calculations/engine.py drives the
actual math; this module is the metadata that lets the metric_registry
table (Sec. 5) and the Metric nodes in Neo4j (Sec. 6) exist without
duplicating logic in two places.
"""
from __future__ import annotations

from dataclasses import dataclass

from graph_rag.business_rules import rules as br


@dataclass(frozen=True)
class MetricDefinition:
    name: str                 # canonical metric name, e.g. "LostSalesVolume"
    graph_node_type: str      # Neo4j node label per Diagram 4
    depends_on: tuple[str, ...]
    governing_rule: str       # business_rules.rules.BusinessRule.full_id
    metric_type: str          # "fact" | "derived_metric" per Sec. 10 typing
    description: str


METRIC_CHAIN: tuple[MetricDefinition, ...] = (
    MetricDefinition(
        name="Sales", graph_node_type="Sales", depends_on=(),
        governing_rule="n/a (raw fact)", metric_type="fact",
        description="Actual units sold, aggregated per store/SKU/period from raw POS records.",
    ),
    MetricDefinition(
        name="CorrectedSales", graph_node_type="Sales", depends_on=("Sales",),
        governing_rule=br.OUTLIER_CORRECTION_RULE.full_id, metric_type="derived_metric",
        description="Sales with high-side demand-spike outliers replaced by the group median.",
    ),
    MetricDefinition(
        name="Inventory", graph_node_type="Inventory", depends_on=(),
        governing_rule="n/a (raw fact)", metric_type="fact",
        description="On-hand / availability signal used for ranging and eligibility gating.",
    ),
    MetricDefinition(
        name="Baseline", graph_node_type="Baseline", depends_on=("CorrectedSales",),
        governing_rule=br.BASELINE_RULE.full_id, metric_type="derived_metric",
        description="Recency-weighted trailing average rate of sale over the approved window.",
    ),
    MetricDefinition(
        name="TrendingIndex", graph_node_type="Baseline", depends_on=("Baseline",),
        governing_rule=br.TRENDING_INDEX_RULE.full_id, metric_type="derived_metric",
        description="A SKU's baseline relative to its cross-store peer-group average baseline.",
    ),
    MetricDefinition(
        name="ExpectedSales", graph_node_type="ExpectedSales",
        depends_on=("Baseline", "TrendingIndex"),
        governing_rule=br.EXPECTED_SALES_RULE.full_id, metric_type="derived_metric",
        description="Baseline Rate of Sale x Trending Index.",
    ),
    MetricDefinition(
        name="OSA", graph_node_type="OSA", depends_on=("ExpectedSales", "Sales"),
        governing_rule=br.OSA_PERCENT_RULE.full_id, metric_type="derived_metric",
        description="On-Shelf Availability % = Actual Sales / (Actual Sales + Lost Sales Volume).",
    ),
    MetricDefinition(
        name="LSM", graph_node_type="LSM", depends_on=("ExpectedSales", "Sales"),
        governing_rule=br.OOS_DETECTION_RULE.full_id, metric_type="derived_metric",
        description="Lost Sales Model: OOS eligibility + graduated shortfall_weight scoring.",
    ),
    MetricDefinition(
        name="LostSalesVolume", graph_node_type="LostSales", depends_on=("LSM", "ExpectedSales", "Sales"),
        governing_rule=br.LOST_SALES_VOLUME_RULE.full_id, metric_type="derived_metric",
        description="shortfall_weight x max(Expected Sales - Actual Sales, 0).",
    ),
    MetricDefinition(
        name="LostSalesValue", graph_node_type="LostSales", depends_on=("LostSalesVolume",),
        governing_rule=br.LOST_SALES_VALUE_RULE.full_id, metric_type="derived_metric",
        description="Lost Sales Volume x unit retail price; NULL (not zero) when price is unknown.",
    ),
)


def register_metric_chain(metadata_store, project_id: str) -> None:
    """Persist the metric registry for a project (Sec. 5: 'metric registry'
    lives in the metadata/configuration store). Idempotent."""
    for m in METRIC_CHAIN:
        metadata_store.register_metric(
            project_id=project_id,
            metric_name=m.name,
            version="1.0",
            definition={
                "graph_node_type": m.graph_node_type,
                "depends_on": list(m.depends_on),
                "governing_rule": m.governing_rule,
                "metric_type": m.metric_type,
                "description": m.description,
            },
        )
