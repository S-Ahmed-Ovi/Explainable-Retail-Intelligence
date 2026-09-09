from typing import Any


class RetailIntelligenceValidator:
    """
    Validates retail intelligence analysis.

    Validation rules depend on question intent.

    Diagnostic:
        SQL + Calculation + Graph + Vector + Root Cause

    Analytical:
        SQL + Calculation only

    Comparison:
        SQL + Calculation
        Graph is optional

    General:
        Basic SQL + Calculation validation
    """

    def validate(
        self,
        retrieval_result: dict[str, Any],
        calculation_trace: list[dict[str, Any]],
        root_cause_result: dict[str, Any],
        intent: str = "general",
    ) -> dict[str, Any]:

        checks = []
        warnings = []

        results = retrieval_result.get(
            "results",
            {}
        )

        sql_result = results.get(
            "sql",
            {}
        )

        sql_data = sql_result.get(
            "data",
            {}
        )

        graph_result = results.get(
            "graph",
            {}
        )

        vector_result = results.get(
            "vector",
            {}
        )

        # =========================================================
        # 1. Validate Sales Change
        # =========================================================

        current_sales = sql_data.get(
            "sales"
        )

        previous_sales = sql_data.get(
            "previous_sales"
        )

        sales_change = sql_data.get(
            "sales_change"
        )

        if (
            current_sales is not None
            and previous_sales is not None
            and sales_change is not None
        ):

            expected_change = (
                current_sales - previous_sales
            )

            if sales_change == expected_change:

                checks.append({
                    "check": "Sales Change Calculation",
                    "status": "passed",
                    "expected": expected_change,
                    "actual": sales_change,
                })

            else:

                checks.append({
                    "check": "Sales Change Calculation",
                    "status": "failed",
                    "expected": expected_change,
                    "actual": sales_change,
                })

        else:

            checks.append({
                "check": "Sales Change Calculation",
                "status": "failed",
                "expected": "current_sales - previous_sales",
                "actual": sales_change,
            })

        # =========================================================
        # 2. Validate Sales Change Percentage
        # =========================================================

        sales_change_percent = sql_data.get(
            "sales_change_percent"
        )

        if (
            previous_sales is not None
            and previous_sales != 0
            and sales_change is not None
            and sales_change_percent is not None
        ):

            expected_percent = (
                sales_change
                / previous_sales
            ) * 100

            # Floating point tolerance
            percentage_valid = abs(
                sales_change_percent
                - expected_percent
            ) < 0.0001

            if percentage_valid:

                checks.append({
                    "check": "Sales Change Percentage",
                    "status": "passed",
                    "expected": expected_percent,
                    "actual": sales_change_percent,
                })

            else:

                checks.append({
                    "check": "Sales Change Percentage",
                    "status": "failed",
                    "expected": expected_percent,
                    "actual": sales_change_percent,
                })

        else:

            checks.append({
                "check": "Sales Change Percentage",
                "status": "failed",
                "expected": "sales_change / previous_sales * 100",
                "actual": sales_change_percent,
            })

        # =========================================================
        # 3. Calculation Trace
        # =========================================================

        if calculation_trace:

            checks.append({
                "check": "Calculation Trace Exists",
                "status": "passed",
                "trace_steps": len(
                    calculation_trace
                ),
            })

        else:

            checks.append({
                "check": "Calculation Trace Exists",
                "status": "failed",
                "trace_steps": 0,
            })

        # =========================================================
        # 4. Graph Evidence
        # =========================================================

        graph_required = intent == "diagnostic"

        graph_relationships = graph_result.get(
            "relationships",
            []
        )

        graph_count = len(
            graph_relationships
        )

        if graph_required:

            if graph_count > 0:

                checks.append({
                    "check": "Graph Evidence Exists",
                    "status": "passed",
                    "relationship_count": graph_count,
                })

            else:

                checks.append({
                    "check": "Graph Evidence Exists",
                    "status": "failed",
                    "relationship_count": 0,
                })

                warnings.append(
                    "No graph relationships were retrieved."
                )

        else:

            checks.append({
                "check": "Graph Evidence",
                "status": "not_required",
                "relationship_count": graph_count,
            })

        # =========================================================
        # 5. Vector Evidence
        # =========================================================

        vector_required = intent == "diagnostic"

        vector_documents = vector_result.get(
            "documents",
            []
        )

        vector_count = len(
            vector_documents
        )

        if vector_required:

            if vector_count > 0:

                checks.append({
                    "check": "Vector Evidence Exists",
                    "status": "passed",
                    "document_count": vector_count,
                })

            else:

                checks.append({
                    "check": "Vector Evidence Exists",
                    "status": "failed",
                    "document_count": 0,
                })

                warnings.append(
                    "No vector knowledge documents were retrieved."
                )

        else:

            checks.append({
                "check": "Vector Evidence",
                "status": "not_required",
                "document_count": vector_count,
            })

        # =========================================================
        # 6. Potential Root Cause
        # =========================================================

        top_potential_cause = (
            root_cause_result.get(
                "top_potential_cause"
            )
        )

        root_cause_required = (
            intent == "diagnostic"
        )

        if root_cause_required:

            if top_potential_cause:

                checks.append({
                    "check": "Potential Root Cause Exists",
                    "status": "passed",
                    "cause": top_potential_cause.get(
                        "cause"
                    ),
                })

            else:

                checks.append({
                    "check": "Potential Root Cause Exists",
                    "status": "failed",
                    "cause": None,
                })

                warnings.append(
                    "No potential root cause was identified."
                )

        else:

            checks.append({
                "check": "Potential Root Cause",
                "status": "not_required",
                "cause": (
                    top_potential_cause.get("cause")
                    if top_potential_cause
                    else None
                ),
            })

        # =========================================================
        # 7. Root Cause Classification
        # =========================================================

        if root_cause_required:

            if top_potential_cause:

                cause_type = top_potential_cause.get(
                    "type"
                )

                if cause_type:

                    checks.append({
                        "check": "Root Cause Classification",
                        "status": "passed",
                        "type": cause_type,
                    })

                else:

                    checks.append({
                        "check": "Root Cause Classification",
                        "status": "failed",
                        "type": None,
                    })

            else:

                checks.append({
                    "check": "Root Cause Classification",
                    "status": "failed",
                    "type": None,
                })

        else:

            checks.append({
                "check": "Root Cause Classification",
                "status": "not_required",
            })

        # =========================================================
        # 8. Causal Claim Safety
        # =========================================================

        if root_cause_required:

            if top_potential_cause:

                cause_type = top_potential_cause.get(
                    "type"
                )

                if cause_type == "potential_cause":

                    checks.append({
                        "check": "Causal Claim Safety",
                        "status": "warning",
                        "message": (
                            "The selected root cause is a "
                            "potential cause and is not proven "
                            "to be the actual cause."
                        ),
                    })

                    warnings.append(
                        "The selected root cause is a potential "
                        "cause and is not proven to be the actual cause."
                    )

                else:

                    checks.append({
                        "check": "Causal Claim Safety",
                        "status": "passed",
                    })

            else:

                checks.append({
                    "check": "Causal Claim Safety",
                    "status": "warning",
                    "message": (
                        "No potential cause was identified."
                    ),
                })

        else:

            checks.append({
                "check": "Causal Claim Safety",
                "status": "not_required",
            })

        # =========================================================
        # Final Status
        # =========================================================

        failed_checks = [
            check
            for check in checks
            if check.get("status") == "failed"
        ]

        warning_checks = [
            check
            for check in checks
            if check.get("status") == "warning"
        ]

        # ---------------------------------------------------------
        # Overall status
        # ---------------------------------------------------------

        if failed_checks:

            status = "failed"

        elif warning_checks:

            status = "passed_with_warnings"

        else:

            status = "passed"

        # =========================================================
        # Return validation result
        # =========================================================

        return {
            "status": status,
            "intent": intent,
            "checks": checks,
            "warnings": warnings,
        }