"""
graph_rag/business_rules/rules.py

"The only place a rule is defined or looked up" (Architecture Doc Sec. 4,
component responsibility table). Nothing in calculations/ or metrics/ is
allowed to hardcode a threshold — every parameter a Calculation record
persists under "Business rule" (Sec. 9) must have come from here, so it is
versioned, auditable, and traceable exactly like the worked example in
Sec. 12 ("Business rule: Baseline definition (approved, versioned)").

Each rule is deliberately generic/parametric rather than a hardcoded
formula, per Sec. 9's note: "Actual formulas are intentionally not invented
here; they are represented generically until the business provides
definitions." What IS fixed, and is defined below, is the calculation
METHOD each metric uses and the threshold values that govern it — these
came from the impulse_lsm reference implementation, whose thresholds were
already tuned and tested against real POS + inventory data (see
calculations/README.md for the worked justification of each number).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from graph_rag import config


@dataclass(frozen=True)
class BusinessRule:
    rule_id: str
    version: str
    description: str
    parameters: dict[str, Any]
    status: str = "approved"

    @property
    def full_id(self) -> str:
        return f"{self.rule_id}.{self.version}"


# ── the approved rule set ───────────────────────────────────────────────
# Bumping a version here (and only here) is how a formula/threshold change
# is tracked. calculations/engine.py imports these constants by name; it
# never reads a raw number from config.py directly for anything that
# affects a stored metric value.

OUTLIER_CORRECTION_RULE = BusinessRule(
    rule_id="outlier_correction_zscore",
    version="v1.0",
    description=(
        "A period's raw quantity sold is replaced by the store/SKU group's "
        "median if its z-score exceeds the threshold on the HIGH side only "
        "(demand spikes: bulk buys, data glitches). Low-side / zero-sales "
        "days are never trimmed — a legitimate zero-sales day for a "
        "slow-moving item is normal at daily granularity and must not be "
        "reclassified as an outlier, or the baseline would be inflated and "
        "manufacture false out-of-stock signals downstream."
    ),
    parameters={
        "z_score_threshold": config.Z_SCORE_OUTLIER_THRESHOLD,
        "trim_direction": "high_only",
        "replacement": "group_median",
    },
)

BASELINE_RULE = BusinessRule(
    rule_id="baseline_trailing_window",
    version=config.BASELINE_RULE_VERSION,
    description=(
        "Baseline rate of sale is a recency-weighted trailing average of "
        "corrected quantity sold over the most recent BASELINE_WINDOW_PERIODS "
        "periods (linearly increasing weights, so the most recent period "
        "counts most). A store/SKU with fewer than MIN_PERIODS_FOR_BASELINE "
        "periods of its own history blends toward the peer-group "
        "(same SKU, other stores) average for that period, since a "
        "near-empty self-history is not a reliable baseline on its own."
    ),
    parameters={
        "window_periods": config.BASELINE_WINDOW_PERIODS,
        "min_periods_for_self_baseline": config.MIN_PERIODS_FOR_BASELINE,
        "weighting": "linear_recency",
        "new_item_fallback": "peer_group_average",
        "period_frequency": config.PERIOD_FREQ,
    },
)

TRENDING_INDEX_RULE = BusinessRule(
    rule_id="trending_index_peer_ratio",
    version="v1.0",
    description=(
        "Trending index for a SKU/period is its baseline rate divided by the "
        "peer-group (same SKU, all stores) average baseline for that period. "
        "This captures demand momentum that is common across stores (e.g. "
        "seasonality, a viral trend) so Expected Sales is never 'baseline "
        "alone' — always baseline times this index."
    ),
    parameters={"fallback_index_when_no_peer_average": 1.0},
)

EXPECTED_SALES_RULE = BusinessRule(
    rule_id="expected_sales_baseline_x_trend",
    version="v1.0",
    description="Expected Sales = Baseline Rate of Sale x Trending Index. Never baseline alone.",
    parameters={},
)

OOS_DETECTION_RULE = BusinessRule(
    rule_id="lsm_graduated_oos",
    version=config.LSM_RULE_VERSION,
    description=(
        "A store/SKU/period is only eligible for an OOS signal if it is "
        "ranged at that store, not inside a recorded closure/disruption "
        "exclusion window, and not inside a promotion window (a promo demand "
        "spike must never be mistaken for an availability change). Where "
        "eligible: the binary is_oos alert fires when actual/expected sales "
        "ratio drops below OOS_RATIO_THRESHOLD. Separately, a continuous "
        "shortfall_weight (0..1) drives how much of the expected-vs-actual "
        "gap counts as lost volume — 0 at/above OOS_HEALTHY_RATIO, 1 at/below "
        "OOS_FULL_LOSS_RATIO, linear in between — so a ratio of 0.71 vs 0.69 "
        "does not swing the lost-sales number between zero and the full gap."
    ),
    parameters={
        "oos_alert_ratio_threshold": config.OOS_RATIO_THRESHOLD,
        "shortfall_healthy_ratio": config.OOS_HEALTHY_RATIO,
        "shortfall_full_loss_ratio": config.OOS_FULL_LOSS_RATIO,
        "eligibility_gates": ["is_ranged", "not_excluded", "not_promo_period"],
    },
)

LOST_SALES_VOLUME_RULE = BusinessRule(
    rule_id="lost_sales_volume_shortfall_weighted",
    version="v1.0",
    description=(
        "Lost Sales Volume = shortfall_weight x max(Expected Sales - Actual "
        "Sales, 0). Never negative; never counted for ineligible rows."
    ),
    parameters={},
)

OSA_PERCENT_RULE = BusinessRule(
    rule_id="osa_percent_actual_over_actual_plus_lost",
    version="v1.0",
    description=(
        "On-Shelf Availability % = Actual Sales / (Actual Sales + Lost Sales "
        "Volume). Defined as 1.0 (100%) when the denominator is zero (no "
        "expected demand existed to be unavailable for)."
    ),
    parameters={},
)

INVENTORY_OSA_RULE = BusinessRule(
    rule_id="osa_inventory_in_stock_ratio",
    version="v1.0",
    description=(
        "Measured On-Shelf Availability % = in-stock observations / total "
        "observations, where an observation is one (store, SKU, snapshot "
        "date) inventory record and it counts as in stock when on-hand "
        "quantity > 0. Requires a real inventory/stock table (store, SKU, "
        "snapshot date, on-hand quantity) in the connected data; it is never "
        "estimated from sales. When that data is absent OSA is reported as "
        "unavailable, not approximated."
    ),
    parameters={"in_stock_condition": "on_hand_qty > 0"},
)

LOST_SALES_VALUE_RULE = BusinessRule(
    rule_id="lost_sales_value_reject_missing_price",
    version="v1.0",
    description=(
        "Lost Sales Value = Lost Sales Volume x unit retail price. If a SKU "
        "has lost volume but no known retail price, the value is left NULL "
        "and surfaced as a data-quality warning rather than silently "
        "defaulted to zero, which would understate financial impact without "
        "any signal that data is missing."
    ),
    parameters={},
)


def get_approved_rules() -> list[BusinessRule]:
    return [
        OUTLIER_CORRECTION_RULE,
        BASELINE_RULE,
        TRENDING_INDEX_RULE,
        EXPECTED_SALES_RULE,
        OOS_DETECTION_RULE,
        LOST_SALES_VOLUME_RULE,
        OSA_PERCENT_RULE,
        INVENTORY_OSA_RULE,
        LOST_SALES_VALUE_RULE,
    ]


def register_default_rules(metadata_store, project_id: str) -> None:
    """Persist the approved rule set for a project into the metadata store
    (Architecture Doc Sec. 5: 'business-rule definitions' live in the
    metadata/configuration store). Idempotent — safe to call every run."""
    for rule in get_approved_rules():
        metadata_store.upsert_business_rule(
            project_id=project_id,
            rule_id=rule.rule_id,
            version=rule.version,
            definition={"description": rule.description, "parameters": rule.parameters},
            status=rule.status,
        )
