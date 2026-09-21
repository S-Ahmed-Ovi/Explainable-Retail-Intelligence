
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
        intent: str | None = None,
        scoped_facts: dict[str, Any] | None = None,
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

        # `scoped_facts` (built by orchestration/answer_view.py) holds only
        # the figures relevant to THIS question's intent. Without it (older
        # callers) every retrieved SQL figure is passed through, as before.
        fact_source = scoped_facts if scoped_facts is not None else sql_data

        # Add SQL facts
        for key, value in fact_source.items():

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

        # Audit fix: previously only `relationships` was kept, so the
        # source label GraphRetriever now attaches ("neo4j" vs
        # "graph_fallback_json") and the is_live_graph_db flag were
        # silently dropped before evidence ever reached the LLM -- which
        # made it impossible for the LLM (or this package's consumers) to
        # know whether "graph evidence" came from a real Neo4j query or
        # the local JSON fallback store. Every relationship is now tagged
        # with that same honest source so a claim like "Neo4j evidence
        # confirms..." can only be made when it's actually true.
        graph_source = graph_result.get("source", "graph_unknown")
        is_live_graph_db = graph_result.get("is_live_graph_db", False)
        graph_evidence = [
            {**rel, "source": graph_source, "is_live_graph_db": is_live_graph_db}
            for rel in graph_result.get("relationships", [])
        ]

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

        # Audit fix: tag each business-rule document with the actual
        # retrieval method (now real embedding similarity search --
        # "tfidf_truncated_svd" -- rather than the keyword-overlap ranking
        # this used to silently be) plus its similarity score, so
        # consumers can see how confident the semantic match was, not just
        # that *a* vector document was returned.
        vector_method = vector_result.get("method", "unknown")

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
                    "method": vector_method,
                    "similarity": document.get("similarity"),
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
            # Explicit intent, so the LLM explainer always knows which
            # question type it's answering without having to fall back
            # to inferring it from validation_result or from whatever
            # facts happen to be present (see llm/explainer.py's
            # _detect_intent, which still keeps those as a safety net
            # for any caller that doesn't pass intent here).
            "intent": intent,

            "facts": facts,

            "calculations": calculation_trace,

            "graph_evidence": graph_evidence,

            "business_rules": business_rules,

            "validation": validation_result,

            "root_cause": root_cause,

            "confidence": confidence,
        }

        return evidence_package

