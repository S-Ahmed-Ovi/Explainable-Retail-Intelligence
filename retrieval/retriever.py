from typing import Any

from retrieval.sql.retriever import SQLRetriever
from retrieval.graph.retriever import GraphRetriever
from retrieval.vector.retriever import VectorRetriever


class RetrievalManager:
    """
    Coordinates SQL, Graph, and Vector retrieval.
    """

    def __init__(self):
        self.sql = SQLRetriever()
        self.graph = GraphRetriever()
        self.vector = VectorRetriever()

    def retrieve(
        self,
        question: str,
        entities: dict[str, Any],
        sources: list[str],
    ) -> dict[str, Any]:
        """
        Retrieve information from the required sources.
        """

        results = {}

        store = entities.get("store")
        metric = entities.get("metric")

        if "sql" in sources:
            results["sql"] = self.sql.retrieve(
                store=store,
                metric=metric,
            )

        if "graph" in sources:
            results["graph"] = self.graph.retrieve(
                store=store,
                metric=metric,
            )

        if "vector" in sources:
            results["vector"] = self.vector.retrieve(
                question=question,
            )

        return {
            "sources_used": sources,
            "results": results,
        }