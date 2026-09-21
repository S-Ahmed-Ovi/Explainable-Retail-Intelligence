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

        availability = sql_result.get("availability") or {}

        # Sales-change arithmetic is only part of the answer for these
        # intents; for a units / revenue / OSA / product-list question it
        # is not being asserted, so checking it is irrelevant noise.
        sales_change_relevant = intent in (
            "sales_change", "trend", "diagnostic", "analytical", "general", None,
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

        if not sales_change_relevant:

            checks.append({
                "check": "Sales Change Calculation",
                "status": "not_required",
            })

        elif (
            current_sales is not None
            and previous_sales is not None
            and sales_change is not None
        ):

            expected_change = (
                current_sales - previous_sales
            )

            # Floating point tolerance -- current/previous sales sums can
            # accumulate tiny binary floating-point error even when no
            # rounding was applied, so an exact `==` comparison is too
            # strict for a "did this add up" check.
            if abs(sales_change - expected_change) < 1e-6:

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

            # No sales_change to verify -- e.g. no data source configured
            # yet, or only a single period of history is available (see
            # retrieval/sql/retriever.py, which explicitly returns None
            # for these). This is a legitimate "nothing to check" state,
            # not a calculation that ran and produced the wrong answer --
            # marking it "failed" made every such question surface as a
            # validation failure even though no calculation error occurred.
            checks.append({
                "check": "Sales Change Calculation",
                "status": "not_applicable",
                "reason": "Insufficient sales data (no configured source, or fewer than two periods of history) to verify sales_change.",
                "actual": sales_change,
            })

        # =========================================================
        # 2. Validate Sales Change Percentage
        # =========================================================

        sales_change_percent = sql_data.get(
            "sales_change_percent"
        )

        if not sales_change_relevant:

            checks.append({
                "check": "Sales Change Percentage",
                "status": "not_required",
            })

        elif (
            previous_sales is not None
            and previous_sales != 0
            and sales_change is not None
            and sales_change_percent is not None
        ):

            expected_percent = (
                sales_change
                / previous_sales
            ) * 100

            # Floating point tolerance. retrieval/sql/retriever.py stores
            # sales_change_percent rounded to 2 decimal places
            # (`round(sales_change_percent, 2)`), so comparing it against
            # the unrounded `expected_percent` with a 0.0001 tolerance was
            # tighter than the retriever's own rounding error and made
            # this check fail on almost every real (non-round) percentage
            # -- e.g. -71.67 (stored, rounded) vs -71.66666... (unrounded)
            # differ by ~0.0033, well past 0.0001. 0.01 comfortably covers
            # standard 2-decimal-place rounding while still catching a
            # genuinely wrong calculation.
            percentage_valid = abs(
                sales_change_percent
                - expected_percent
            ) < 0.01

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

            # Same reasoning as the "Sales Change Calculation" check above:
            # missing inputs here mean there was nothing to compute (no
            # source configured, previous_sales is zero, or fewer than two
            # periods of history), not a computed value that turned out
            # wrong.
            checks.append({
                "check": "Sales Change Percentage",
                "status": "not_applicable",
                "reason": "Insufficient sales data (no configured source, zero previous_sales, or fewer than two periods of history) to verify sales_change_percent.",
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

        elif intent in ("osa", "ranking") or (
            intent == "diagnostic" and availability.get("status") != "available"
        ):

            # Nothing was calculated because the data needed for the
            # calculation is not connected / not applicable -- not a
            # calculation that failed.
            checks.append({
                "check": "Calculation Trace Exists",
                "status": "not_applicable",
                "trace_steps": 0,
                "message": "No calculation was possible for this question with the connected data.",
            })

        else:

            checks.append({
                "check": "Calculation Trace Exists",
                "status": "failed",
                "trace_steps": 0,
            })

        # =========================================================
        # 3b. Availability evidence (measured from real inventory only)
        # =========================================================

        if intent in ("osa", "diagnostic") or availability:

            if availability.get("status") == "available":

                checks.append({
                    "check": "Inventory Evidence Available",
                    "status": "passed",
                    "observations": availability.get("observations"),
                })

            else:

                checks.append({
                    "check": "Inventory Evidence Available",
                    "status": "warning",
                    "message": (
                        availability.get("reason")
                        or "No inventory / stock records are available in the connected data."
                    ),
                })

                warnings.append(
                    "Availability (OSA) cannot be determined: no inventory data is connected."
                )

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

            elif root_cause_result.get("status") in (
                "insufficient_evidence", "no_supported_cause"
            ):

                # The analysis ran correctly and honestly concluded that the
                # connected data cannot support a cause. That is a data
                # limitation to surface, not a broken analysis.
                checks.append({
                    "check": "Potential Root Cause Exists",
                    "status": "warning",
                    "cause": None,
                    "message": "The connected data does not support identifying a cause.",
                })

                warnings.append(
                    "No cause could be established from the connected data."
                )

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

            elif root_cause_result.get("status") in (
                "insufficient_evidence", "no_supported_cause"
            ):

                checks.append({
                    "check": "Root Cause Classification",
                    "status": "not_applicable",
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