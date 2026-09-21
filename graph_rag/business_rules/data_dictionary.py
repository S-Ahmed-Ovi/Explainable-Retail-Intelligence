"""
graph_rag/business_rules/data_dictionary.py

Plain-language definitions of retail terminology and metric names, kept
separate from `rules.py` (which owns the *formulas*, parameters, and
versions). This module exists purely so the vector retriever (audit §19:
"embed useful semantic knowledge... retail terminology, data dictionary")
has real, versioned prose to search over for questions like "what does OOS
mean?" or "how do you estimate unavailable demand?" -- as opposed to
embedding raw calculation tables, which structured (SQL/graph) retrieval
should serve instead.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Term:
    term_id: str
    title: str
    definition: str


TERMS: list[Term] = [
    Term(
        "oos",
        "OOS (Out of Stock)",
        "A binary alert flag raised for a store/SKU/period when the ratio "
        "of actual sales to expected sales falls below the configured OOS "
        "ratio threshold, AND the row is eligible for an OOS signal (it is "
        "ranged at that store, not inside a recorded closure/exclusion "
        "window, and not inside a promotion window). OOS is a derived "
        "signal inferred from a sales shortfall, not a direct shelf audit "
        "observation, unless the source system supplies real shelf-check "
        "data.",
    ),
    Term(
        "osa",
        "OSA (On-Shelf Availability)",
        "Estimated availability, computed as actual sales divided by "
        "(actual sales + lost sales volume), i.e. what share of demand was "
        "actually met. This is a sales-based availability proxy inferred "
        "from the demand/shortfall model, not a physically measured shelf "
        "presence check -- it should be labeled 'estimated availability' "
        "or 'sales-based availability proxy', never 'measured OSA', unless "
        "the source data includes an actual shelf audit feed.",
    ),
    Term(
        "expected_sales",
        "Expected Sales",
        "Baseline Rate of Sale multiplied by the Trending Index for that "
        "store/SKU/period. Never the baseline alone -- trending adjusts "
        "for recent demand direction so a rising or falling trend doesn't "
        "get mistaken for an availability problem.",
    ),
    Term(
        "baseline",
        "Baseline Rate of Sale",
        "A recency-weighted trailing average of corrected quantity sold "
        "over a fixed prior window, computed only from periods strictly "
        "before the period being scored (never the current or a future "
        "period, to avoid look-ahead leakage). A store/SKU with too little "
        "of its own history blends toward the peer-group (same SKU, other "
        "stores) average; if there is no self-history AND no peer average "
        "either, the baseline is left unset (insufficient_history) rather "
        "than fabricated from the current period's own value.",
    ),
    Term(
        "lost_sales_volume",
        "Lost Sales Volume",
        "The estimated units of demand not captured due to unavailability: "
        "a continuous shortfall weight (0 to 1, based on how far the "
        "actual/expected ratio falls below a healthy threshold) multiplied "
        "by max(Expected Sales - Actual Sales, 0). Using a continuous "
        "weight instead of the binary OOS flag avoids a cliff-edge where a "
        "ratio of 0.71 gives zero lost sales but 0.69 gives the full "
        "shortfall.",
    ),
    Term(
        "lost_sales_value",
        "Lost Sales Value",
        "Lost Sales Volume multiplied by unit retail price. If price is "
        "missing for a SKU that has nonzero lost sales volume, the value "
        "is left NULL (never silently defaulted to $0) and surfaced as a "
        "data-quality gap, since a silent $0 would understate total lost "
        "value without any indication why.",
    ),
    Term(
        "ranging",
        "Ranging",
        "Whether a SKU is authorized to be sold/stocked at a given store. "
        "A SKU that isn't ranged at a store is expected to have zero "
        "sales there for reasons that have nothing to do with "
        "availability -- OOS detection must never fire for an unranged "
        "store/SKU combination.",
    ),
    Term(
        "promotion_suppression",
        "Why promotions suppress false OOS flags",
        "A promotion typically drives a real demand spike that the "
        "baseline (built from non-promotional periods) doesn't capture, "
        "so a healthy promo week can look like a shortfall by comparison "
        "to the baseline. Rows inside a promotion window (by date-range "
        "overlap with the store/SKU) are excluded from the binary OOS "
        "alert and from the shortfall-weight lost-volume calculation, so "
        "promotional demand spikes are never miscounted as stockouts.",
    ),
    Term(
        "exclusions",
        "Store closures / exclusion windows",
        "Recorded periods (e.g. a renovation closure) during which a "
        "store/SKU/date range is deliberately excluded from OOS detection, "
        "because zero sales during a planned closure reflects the closure, "
        "not an availability failure. Exclusion windows use the same "
        "date-range overlap logic as promotions.",
    ),
    Term(
        "outlier_correction",
        "Outlier correction (z-score)",
        "A period's raw quantity sold is replaced with the group's prior "
        "median if its z-score (computed only from periods strictly "
        "before it) exceeds the threshold on the HIGH side only. Low-side "
        "or zero-sales days are never trimmed, since a legitimate "
        "zero-sales day for a slow mover is normal daily variation, not an "
        "outlier -- trimming it would inflate the baseline and manufacture "
        "false OOS signals downstream.",
    ),
    Term(
        "tier",
        "Store Tier",
        "A grouping of stores by overall performance/health (e.g. "
        "'Perfect', 'Average', 'Vulnerable'), used to compare and rank "
        "groups of stores rather than only individual stores.",
    ),
    Term(
        "insufficient_history",
        "insufficient_history status",
        "A data-quality flag meaning a store/SKU's baseline could not be "
        "honestly computed for a given period, because it had neither its "
        "own prior sales history nor a usable peer-group average to blend "
        "toward. Rows flagged this way are excluded from OOS/lost-sales "
        "scoring for that period rather than assigned a fabricated "
        "baseline equal to their own current-period actual sales.",
    ),
]


def get_terms() -> list[Term]:
    return TERMS
