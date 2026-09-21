"""
Regression tests for two validator bugs (validation/validator.py):

1. Rounding false-failure: retrieval/sql/retriever.py stores
   sales_change_percent rounded to 2 decimal places, but the validator
   compared it to the unrounded recomputation with a 0.0001 tolerance --
   tighter than ordinary 2-decimal rounding error -- so the check failed
   on almost every real (non-round) percentage.

2. Insufficient-data mislabeled as "failed": a single period of history
   (or no configured data source) legitimately has no sales_change to
   verify, but both sales-change checks unconditionally reported
   "failed" for that case, meaning every such question surfaced overall
   validation status "failed" even though no calculation actually ran
   incorrectly.
"""
from __future__ import annotations

from validation.validator import RetailIntelligenceValidator


def _retrieval_result(sql_data: dict) -> dict:
    return {
        "results": {
            "sql": {"data": sql_data},
            "graph": {"relationships": []},
            "vector": {"documents": []},
        }
    }


def test_correctly_rounded_percentage_is_not_flagged_as_failed():
    # 34 vs 120 -> exactly the case that used to false-fail:
    # unrounded -71.66666...%, stored (rounded) as -71.67%.
    sql_data = {
        "sales": 34.0,
        "previous_sales": 120.0,
        "sales_change": -86.0,
        "sales_change_percent": -71.67,
    }
    validator = RetailIntelligenceValidator()
    result = validator.validate(
        retrieval_result=_retrieval_result(sql_data),
        calculation_trace=[{"step": 1}],
        root_cause_result={},
        intent="analytical",
    )

    percent_check = next(c for c in result["checks"] if c["check"] == "Sales Change Percentage")
    assert percent_check["status"] == "passed"
    assert result["status"] == "passed"


def test_genuinely_wrong_percentage_is_still_flagged_as_failed():
    sql_data = {
        "sales": 34.0,
        "previous_sales": 120.0,
        "sales_change": -86.0,
        "sales_change_percent": -50.0,  # actually wrong, not just rounded
    }
    validator = RetailIntelligenceValidator()
    result = validator.validate(
        retrieval_result=_retrieval_result(sql_data),
        calculation_trace=[{"step": 1}],
        root_cause_result={},
        intent="analytical",
    )

    percent_check = next(c for c in result["checks"] if c["check"] == "Sales Change Percentage")
    assert percent_check["status"] == "failed"
    assert result["status"] == "failed"


def test_single_period_of_data_is_not_applicable_not_failed():
    # Mirrors retrieval/sql/retriever.py's single-period response shape:
    # previous_sales/sales_change/sales_change_percent are all None.
    sql_data = {
        "sales": 500.0,
        "previous_sales": None,
        "sales_change": None,
        "sales_change_percent": None,
    }
    validator = RetailIntelligenceValidator()
    result = validator.validate(
        retrieval_result=_retrieval_result(sql_data),
        calculation_trace=[{"step": 1}],
        root_cause_result={},
        intent="analytical",
    )

    change_check = next(c for c in result["checks"] if c["check"] == "Sales Change Calculation")
    percent_check = next(c for c in result["checks"] if c["check"] == "Sales Change Percentage")
    assert change_check["status"] == "not_applicable"
    assert percent_check["status"] == "not_applicable"
    # Neither should drag the overall status down to "failed".
    assert result["status"] == "passed"


def test_no_data_source_configured_is_not_applicable_not_failed():
    sql_data = {}  # e.g. SQLRetriever's "not_configured" status -> data={}
    validator = RetailIntelligenceValidator()
    result = validator.validate(
        retrieval_result=_retrieval_result(sql_data),
        calculation_trace=[],
        root_cause_result={},
        intent="general",
    )

    change_check = next(c for c in result["checks"] if c["check"] == "Sales Change Calculation")
    assert change_check["status"] == "not_applicable"
    assert result["status"] != "failed" or any(
        c["status"] == "failed" and c["check"] != "Sales Change Calculation"
        for c in result["checks"]
    )
