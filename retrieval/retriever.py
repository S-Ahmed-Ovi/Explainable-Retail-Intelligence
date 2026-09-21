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
        intent: str | None = None,
    ) -> dict[str, Any]:
        """
        Retrieve information from the required sources.

        `intent` lets the SQL retriever fetch only the extra evidence the
        question needs (e.g. measured availability for OSA / root-cause).
        """

        results = {}

        store = entities.get("store")
        metric = entities.get("metric")
        rank = entities.get("rank")
        product = entities.get("product")
        products = entities.get("products")

        if "sql" in sources:
            results["sql"] = self.sql.retrieve(
                store=store,
                metric=metric,
                rank=rank,
                product=product,
                intent=intent,
            )

            # A comparison question ("Compare A and B...") named more
            # than one product -- fetch each one's own figures too, in
            # addition to the single-product lookup above (which still
            # runs, scoped to just the first product, for backward
            # compatibility with every other consumer of results["sql"]).
            if products and len(products) >= 2:
                results["sql"]["comparison"] = self.sql.retrieve_comparison(
                    products=products,
                    store=store,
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