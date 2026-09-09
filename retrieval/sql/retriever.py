from typing import Any


class SQLRetriever:
    """
    Retrieves exact numeric business data from SQL.
    """

    def retrieve(
        self,
        store: str | None = None,
        metric: str | None = None,
    ) -> dict[str, Any]:
        """
        Retrieve structured numeric data.

        Currently this is mock data.
        Later this will connect to the existing db_project.
        """

        return {
            "source": "sql",
            "store": store,
            "metric": metric,
            "data": {
                "sales": 85000,
                "previous_sales": 100000,
                "sales_change": -15000,
                "sales_change_percent": -15.0,
            },
            "status": "mock",
        }