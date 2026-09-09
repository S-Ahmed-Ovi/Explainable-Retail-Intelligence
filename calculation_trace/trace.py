
from typing import Any


class CalculationTraceBuilder:
    """
    Builds a transparent calculation trace
    from retrieved business metrics.
    """

    def build(
        self,
        sql_data: dict[str, Any],
    ) -> list[dict[str, Any]]:
        """
        Build calculation steps for sales analysis.

        Currently works with mock SQL data.
        Later this can consume Ovi's deterministic
        calculation outputs.
        """

        trace = []

        # ---------------------------------------------------------
        # Get input values
        # ---------------------------------------------------------

        current_sales = sql_data.get("sales")
        previous_sales = sql_data.get("previous_sales")
        sales_change = sql_data.get("sales_change")
        sales_change_percent = sql_data.get(
            "sales_change_percent"
        )

        # ---------------------------------------------------------
        # Step 1: Sales Change
        # ---------------------------------------------------------

        if (
            current_sales is not None
            and previous_sales is not None
        ):

            calculated_sales_change = (
                current_sales - previous_sales
            )

            trace.append(
                {
                    "step": 1,
                    "metric": "Sales Change",
                    "formula": (
                        "current_sales - previous_sales"
                    ),
                    "inputs": {
                        "current_sales": current_sales,
                        "previous_sales": previous_sales,
                    },
                    "result": calculated_sales_change,
                    "stored_result": sales_change,
                }
            )

        # ---------------------------------------------------------
        # Step 2: Sales Change Percentage
        # ---------------------------------------------------------

        if (
            previous_sales is not None
            and previous_sales != 0
            and sales_change is not None
        ):

            calculated_percentage = (
                sales_change / previous_sales
            ) * 100

            trace.append(
                {
                    "step": 2,
                    "metric": "Sales Change %",
                    "formula": (
                        "(sales_change / previous_sales) * 100"
                    ),
                    "inputs": {
                        "sales_change": sales_change,
                        "previous_sales": previous_sales,
                    },
                    "result": calculated_percentage,
                    "stored_result": sales_change_percent,
                }
            )

        return trace

