
from typing import Any


class RootCauseAnalyzer:
    """
    Analyzes retrieved evidence and identifies candidate root causes.
    """

    def analyze(
        self,
        retrieval_result: dict[str, Any],
    ) -> dict[str, Any]:
        """
        Analyze retrieved SQL, graph, and vector information.

        Currently uses mock retrieval data.
        Later this will use Ovi's deterministic calculation outputs.
        """

        sql_data = (
            retrieval_result
            .get("results", {})
            .get("sql", {})
            .get("data", {})
        )

        graph_data = (
            retrieval_result
            .get("results", {})
            .get("graph", {})
        )

        vector_data = (
            retrieval_result
            .get("results", {})
            .get("vector", {})
        )

        candidates = []

        # ---------------------------------------------------------
        # Step 1: Read sales change
        # ---------------------------------------------------------

        sales_change_percent = sql_data.get(
            "sales_change_percent"
        )

        # ---------------------------------------------------------
        # Step 2: Add sales decline as a derived metric
        # ---------------------------------------------------------

        if sales_change_percent is not None:

            candidates.append(
                {
                    "cause": "Sales performance decline",
                    "type": "derived_metric",
                    "impact": sales_change_percent,
                    "confidence": 1.0,
                    "evidence": [
                        "SQL sales data"
                    ],
                }
            )

        # ---------------------------------------------------------
        # Step 3: Check graph relationships
        # ---------------------------------------------------------

        relationships = graph_data.get(
            "relationships",
            []
        )

        has_osa_dependency = any(
            relationship.get("to") == "OSA"
            for relationship in relationships
        )

        has_expected_sales_dependency = any(
            relationship.get("to") == "Expected Sales"
            for relationship in relationships
        )

        # ---------------------------------------------------------
        # Step 4: Check vector knowledge
        # ---------------------------------------------------------

        documents = vector_data.get(
            "documents",
            []
        )

        vector_titles = [
            document.get("title", "")
            for document in documents
        ]

        has_osa_rule = (
            "Out-of-Stock Sales Rule"
            in vector_titles
        )

        has_expected_sales_rule = (
            "Expected Sales Rule"
            in vector_titles
        )

        # ---------------------------------------------------------
        # Step 5: OSA potential cause
        # ---------------------------------------------------------

        if (
            has_osa_dependency
            and has_osa_rule
        ):

            candidates.append(
                {
                    "cause": "Out-of-stock / product availability",
                    "type": "potential_cause",
                    "impact": None,
                    "confidence": 0.6,
                    "evidence": [
                        "Sales depends on OSA in graph",
                        "Out-of-Stock Sales Rule from vector knowledge",
                    ],
                }
            )

        # ---------------------------------------------------------
        # Step 6: Expected Sales potential cause
        # ---------------------------------------------------------

        if (
            has_expected_sales_dependency
            and has_expected_sales_rule
        ):

            candidates.append(
                {
                    "cause": "Expected Sales performance gap",
                    "type": "potential_cause",
                    "impact": None,
                    "confidence": 0.5,
                    "evidence": [
                        "Sales depends on Expected Sales in graph",
                        "Expected Sales Rule from vector knowledge",
                    ],
                }
            )

        # ---------------------------------------------------------
        # Step 7: Separate potential causes
        # ---------------------------------------------------------

        potential_causes = [
            candidate
            for candidate in candidates
            if candidate.get("type") == "potential_cause"
        ]

        # ---------------------------------------------------------
        # Step 8: Rank potential causes by confidence
        # ---------------------------------------------------------

        ranked_causes = sorted(
            potential_causes,
            key=lambda candidate: candidate.get(
                "confidence",
                0
            ),
            reverse=True,
        )

        # ---------------------------------------------------------
        # Step 9: Select top potential cause
        # ---------------------------------------------------------

        top_cause = (
            ranked_causes[0]
            if ranked_causes
            else None
        )

        return {
            "status": "analyzed",

            "sales_change_percent": sales_change_percent,

            "candidates": candidates,

            "ranked_potential_causes": ranked_causes,

            "top_potential_cause": top_cause,
        }

