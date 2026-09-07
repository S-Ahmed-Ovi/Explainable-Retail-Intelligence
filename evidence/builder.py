
from typing import Any


class EvidenceBuilder:
    """
    Builds a structured evidence package from the
    outputs of SQL, Graph, Vector, Calculation Trace,
    Root Cause Analysis, and Validation.
    """

    def build(
        self,
        retrieval_result: dict[str, Any],
        calculation_trace: list[dict[str, Any]],
        root_cause_result: dict[str, Any],
        validation_result: dict[str, Any],
    ) -> dict[str, Any]:
        """
        Build the final evidence package.

        The evidence package will later be passed to
        the LLM for explanation generation.

        Important:
        The LLM should explain this evidence.
        It should NOT invent facts outside this package.
        """

        # ---------------------------------------------------------
        # Get retrieval results
        # ---------------------------------------------------------

        retrieval_results = retrieval_result.get(
            "results",
            {}
        )

        # ---------------------------------------------------------
        # SQL Evidence
        # ---------------------------------------------------------

        sql_result = retrieval_results.get(
            "sql",
            {}
        )

        sql_data = sql_result.get(
            "data",
            {}
        )

        facts = []

        # Add SQL facts
        for key, value in sql_data.items():

            facts.append(
                {
                    "source": "sql",
                    "metric": key,
                    "value": value,
                }
            )

        # ---------------------------------------------------------
        # Graph Evidence
        # ---------------------------------------------------------

        graph_result = retrieval_results.get(
            "graph",
            {}
        )

        graph_evidence = graph_result.get(
            "relationships",
            []
        )

        # ---------------------------------------------------------
        # Vector / Business Rule Evidence
        # ---------------------------------------------------------

        vector_result = retrieval_results.get(
            "vector",
            {}
        )

        documents = vector_result.get(
            "documents",
            []
        )

        business_rules = []

        for document in documents:

            business_rules.append(
                {
                    "title": document.get(
                        "title"
                    ),
                    "content": document.get(
                        "content"
                    ),
                    "source": "vector",
                }
            )

        # ---------------------------------------------------------
        # Root Cause
        # ---------------------------------------------------------

        root_cause = root_cause_result.get(
            "top_potential_cause"
        )

        # ---------------------------------------------------------
        # Confidence
        # ---------------------------------------------------------

        confidence = None

        if root_cause:

            confidence = root_cause.get(
                "confidence"
            )

        # ---------------------------------------------------------
        # Build Evidence Package
        # ---------------------------------------------------------

        evidence_package = {
            "facts": facts,

            "calculations": calculation_trace,

            "graph_evidence": graph_evidence,

            "business_rules": business_rules,

            "validation": validation_result,

            "root_cause": root_cause,

            "confidence": confidence,
        }

        return evidence_package

