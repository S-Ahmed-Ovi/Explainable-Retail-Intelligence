"""
graph_rag/calculations/records.py

The Calculation record — the single contract the whole platform is built
around (Architecture Doc Sec. 9 table; Task Distribution Sec. 5: "The
Calculation record contract -- the data-intelligence layer produces it, retrieval and LLM
layers consume it"). Every field below is one row of that table:

    input data | formula | parameters | business rule | scope
    | output value | calculation timestamp | lineage

Nothing downstream is allowed to guess how a number was produced — Root
Cause Analysis and LLM Explanation walk this record (and its lineage
pointers) instead (Rule 11, Sec. 16).
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Optional


def _new_calc_id(metric_name: str, project_id: str, store_id: str, sku: str,
                  period_start: str, formula: str) -> str:
    """Deterministic id: re-running the same calculation for the same
    scope + formula version yields the same id (idempotent upserts into
    Neo4j), while a formula-version bump or different scope yields a new
    node instead of silently overwriting history."""
    raw = f"{project_id}|{metric_name}|{store_id}|{sku}|{period_start}|{formula}"
    return "calc_" + hashlib.sha256(raw.encode()).hexdigest()[:24]


@dataclass
class Calculation:
    """One concrete execution of a formula (Diagram 4's Calculation node)."""

    metric_name: str
    project_id: str
    store_id: str
    sku: str
    period_start: str
    period_end: str
    formula: str                       # business rule full_id, e.g. "baseline_trailing_window.v1.2"
    parameters: dict[str, Any]
    business_rule: str                 # rule_id (without version) for the Business Rule node
    business_rule_version: str
    output_value: Optional[float]
    input_refs: list[str] = field(default_factory=list)   # ids of raw/derived records consumed
    lineage: list[str] = field(default_factory=list)       # upstream Calculation ids that fed this one
    value_type: str = "derived_metric"  # Fact | Derived metric | Confirmed business rule | Evidence | Potential cause (Sec. 10)
    calculation_timestamp: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )
    calculation_id: str = ""

    def __post_init__(self) -> None:
        if not self.calculation_id:
            self.calculation_id = _new_calc_id(
                self.metric_name, self.project_id, self.store_id, self.sku,
                self.period_start, self.formula,
            )

    def to_dict(self) -> dict[str, Any]:
        return {
            "calculation_id": self.calculation_id,
            "metric_name": self.metric_name,
            "project_id": self.project_id,
            "store_id": self.store_id,
            "sku": self.sku,
            "period_start": self.period_start,
            "period_end": self.period_end,
            "formula": self.formula,
            "parameters": self.parameters,
            "business_rule": self.business_rule,
            "business_rule_version": self.business_rule_version,
            "output_value": self.output_value,
            "input_refs": self.input_refs,
            "lineage": self.lineage,
            "value_type": self.value_type,
            "calculation_timestamp": self.calculation_timestamp,
        }

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), default=str)
