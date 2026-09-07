
from typing import Any


class ValidationResult:
    """
    Represents the validation result of the
    retail intelligence analysis.
    """

    def __init__(
        self,
        status: str,
        checks: list[dict[str, Any]],
        warnings: list[str],
    ):
        self.status = status
        self.checks = checks
        self.warnings = warnings

    def to_dict(self) -> dict[str, Any]:
        """
        Convert validation result into dictionary.
        """

        return {
            "status": self.status,
            "checks": self.checks,
            "warnings": self.warnings,
        }


class RetailIntelligenceValidator:
    """
    Validates retrieved data, calculation trace,
    and root-cause evidence.

    Important:
    Validation does NOT prove that a potential cause
    is the actual cause.

    It only checks whether the available evidence
    is consistent and sufficiently supported.
    """

    def validate(
        self,
        retrieval_result: dict[str, Any],
        calculation_trace: list[dict[str, Any]],
        root_cause_result: dict[str, Any],
    ) -> dict[str, Any]:
        """
        Run all validation checks.
        """

        checks = []
        warnings = []

        # ---------------------------------------------------------
        # Get SQL data
        # ---------------------------------------------------------

        sql_data = (
            retrieval_result
            .get("results", {})
            .get("sql", {})
            .get("data", {})
        )

        # ---------------------------------------------------------
        # Get Graph data
        # ---------------------------------------------------------

        graph_data = (
            retrieval_result
            .get("results", {})
            .get("graph", {})
        )

        # ---------------------------------------------------------
        # Get Vector data
        # ---------------------------------------------------------

        vector_data = (
            retrieval_result
            .get("results", {})
            .get("vector", {})
        )

        # ---------------------------------------------------------
        # Get selected root cause
        # ---------------------------------------------------------

        top_cause = root_cause_result.get(
            "top_potential_cause"
        )

        # =========================================================
        # CHECK 1
        # Validate Sales Change Calculation
        # =========================================================

        current_sales = sql_data.get("sales")
        previous_sales = sql_data.get("previous_sales")
        stored_sales_change = sql_data.get("sales_change")

        if (
            current_sales is not None
            and previous_sales is not None
            and stored_sales_change is not None
        ):

            calculated_sales_change = (
                current_sales - previous_sales
            )

            passed = (
                calculated_sales_change
                == stored_sales_change
            )

            checks.append(
                {
                    "check": "Sales Change Calculation",
                    "status": (
                        "passed"
                        if passed
                        else "failed"
                    ),
                    "expected": calculated_sales_change,
                    "actual": stored_sales_change,
                }
            )

            if not passed:
                warnings.append(
                    "Sales change calculation does not match "
                    "the stored SQL result."
                )

        # =========================================================
        # CHECK 2
        # Validate Sales Change Percentage
        # =========================================================

        stored_percentage = sql_data.get(
            "sales_change_percent"
        )

        if (
            previous_sales is not None
            and previous_sales != 0
            and stored_sales_change is not None
            and stored_percentage is not None
        ):

            calculated_percentage = (
                stored_sales_change
                / previous_sales
            ) * 100

            passed = abs(
                calculated_percentage
                - stored_percentage
            ) < 0.0001

            checks.append(
                {
                    "check": "Sales Change Percentage",
                    "status": (
                        "passed"
                        if passed
                        else "failed"
                    ),
                    "expected": calculated_percentage,
                    "actual": stored_percentage,
                }
            )

            if not passed:
                warnings.append(
                    "Sales change percentage does not match "
                    "the calculated value."
                )

        # =========================================================
        # CHECK 3
        # Validate Calculation Trace
        # =========================================================

        trace_exists = len(calculation_trace) > 0

        checks.append(
            {
                "check": "Calculation Trace Exists",
                "status": (
                    "passed"
                    if trace_exists
                    else "failed"
                ),
                "trace_steps": len(calculation_trace),
            }
        )

        if not trace_exists:
            warnings.append(
                "No calculation trace was generated."
            )

        # =========================================================
        # CHECK 4
        # Validate Graph Evidence
        # =========================================================

        relationships = graph_data.get(
            "relationships",
            []
        )

        graph_evidence_exists = (
            len(relationships) > 0
        )

        checks.append(
            {
                "check": "Graph Evidence Exists",
                "status": (
                    "passed"
                    if graph_evidence_exists
                    else "failed"
                ),
                "relationship_count": len(
                    relationships
                ),
            }
        )

        if not graph_evidence_exists:
            warnings.append(
                "No graph relationships were retrieved."
            )

        # =========================================================
        # CHECK 5
        # Validate Vector Evidence
        # =========================================================

        documents = vector_data.get(
            "documents",
            []
        )

        vector_evidence_exists = (
            len(documents) > 0
        )

        checks.append(
            {
                "check": "Vector Evidence Exists",
                "status": (
                    "passed"
                    if vector_evidence_exists
                    else "failed"
                ),
                "document_count": len(documents),
            }
        )

        if not vector_evidence_exists:
            warnings.append(
                "No vector knowledge documents were retrieved."
            )

        # =========================================================
        # CHECK 6
        # Validate Root Cause
        # =========================================================

        root_cause_exists = (
            top_cause is not None
        )

        checks.append(
            {
                "check": "Potential Root Cause Exists",
                "status": (
                    "passed"
                    if root_cause_exists
                    else "failed"
                ),
                "cause": (
                    top_cause.get("cause")
                    if top_cause
                    else None
                ),
            }
        )

        if not root_cause_exists:
            warnings.append(
                "No potential root cause was identified."
            )

        # =========================================================
        # CHECK 7
        # Root Cause Must Be Potential Cause
        # =========================================================

        if top_cause:

            cause_type = top_cause.get(
                "type"
            )

            passed = (
                cause_type
                == "potential_cause"
            )

            checks.append(
                {
                    "check": "Root Cause Classification",
                    "status": (
                        "passed"
                        if passed
                        else "failed"
                    ),
                    "type": cause_type,
                }
            )

            if not passed:
                warnings.append(
                    "Selected root cause is not classified "
                    "as a potential cause."
                )

        # =========================================================
        # CHECK 8
        # Important Causal Safety Check
        # =========================================================

        causal_claim_warning = None

        if top_cause:

            causal_claim_warning = (
                "The selected root cause is a potential cause "
                "and is not proven to be the actual cause."
            )

            warnings.append(
                causal_claim_warning
            )

            checks.append(
                {
                    "check": "Causal Claim Safety",
                    "status": "warning",
                    "message": causal_claim_warning,
                }
            )

        # =========================================================
        # Determine Overall Validation Status
        # =========================================================

        failed_checks = [
            check
            for check in checks
            if check.get("status") == "failed"
        ]

        if failed_checks:
            overall_status = "failed"

        elif warnings:
            overall_status = "passed_with_warnings"

        else:
            overall_status = "passed"

        # =========================================================
        # Return Validation Result
        # =========================================================

        return ValidationResult(
            status=overall_status,
            checks=checks,
            warnings=warnings,
        ).to_dict()

