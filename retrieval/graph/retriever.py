from __future__ import annotations

from typing import Any, Optional

# graph_rag.lineage.graph_builder is the Neo4j knowledge-graph builder
# (Architecture Doc Sec. 6, Diagram 4). GraphRetriever only *reads* from it
# (Task Distribution Sec. 3: retrieval/graph fetches evidence, never writes)
# -- it works the same whether backed by live Neo4j or the local JSON
# fallback store, with zero code changes either way.
from graph_rag.lineage.graph_builder import GraphBuilder
from db_project.defaults import resolve_default_source
from graph_rag import report_cache


class GraphRetriever:
    """
    Retrieves relationships and dependencies from the knowledge graph
    (Neo4j, or its local JSON fallback store).
    """

    def __init__(self, project_id: str | None = None) -> None:
        self._project_id = project_id

    def retrieve(
        self,
        store: str | None = None,
        metric: str | None = None,
    ) -> dict[str, Any]:
        """
        Retrieve graph relationships for a store.

        Requires a project to be configured. There is no mock/demo
        fallback: with no project or store, or on a lookup failure, this
        returns an empty relationship list with an explanatory status
        instead of fabricated relationships. If ingestion hasn't populated
        the graph for this project/source yet, it is run once here (the
        same schema-discovery -> calculation pipeline used by
        /api/v1/calculated-report and the SQL retriever) so the graph is
        never left empty just because /ask was called before the report
        page.
        """
        project_id, source_name = resolve_default_source(self._project_id, None)

        if not project_id or not store:
            return {
                "source": "graph",
                "store": store,
                "metric": metric,
                "relationships": [],
                "status": "not_configured",
                "warning": (
                    "No data source connected yet. Connect a database or upload "
                    "a file via the Settings page before requesting relationships."
                ),
            }

        try:
            relationships, source_label = self._read_relationships(project_id, store)
            if not relationships and source_name:
                # Graph likely hasn't been populated yet for this
                # project/source -- run the real ingestion pipeline once
                # (cached thereafter) and retry.
                report_cache.get_report(project_id, source_name)
                relationships, source_label = self._read_relationships(project_id, store)

            # Audit fix: the source label must say honestly whether this
            # evidence came from a live Neo4j query or the local JSON
            # fallback store -- previously this was hardcoded to "graph"/
            # "live" either way, so the LLM (and anything reading the
            # evidence bundle) had no way to know Neo4j was never actually
            # reached. "neo4j" here means a real Cypher query executed
            # against a live database just now.
            return {
                "source": source_label,
                "store": store,
                "metric": metric,
                "relationships": relationships,
                "status": "live" if relationships else "empty",
                "project_id": project_id,
                "is_live_graph_db": source_label == "neo4j",
            }
        except Exception as exc:
            return {
                "source": "graph_error",
                "store": store,
                "metric": metric,
                "relationships": [],
                "status": "error",
                "is_live_graph_db": False,
                "warning": f"Failed to read graph for project '{project_id}': {exc}",
            }

    @staticmethod
    def _read_relationships(project_id: str, store: str) -> tuple[list[dict[str, Any]], str]:
        with GraphBuilder(project_id) as builder:
            source_label = builder.source_label
            raw = builder.get_relationships("Store", store) or []
            enriched: list[dict[str, Any]] = []
            for rel in raw:
                # SCOPED_TO edges point from a Calculation id to this Store
                # (graph_rag.lineage.graph_builder.upsert_calculation). Resolve
                # the calculation id to its metric name so callers (e.g.
                # root_cause.analyzer) can reason about *which* metric
                # (OSA, ExpectedSales, ...) touched this store, instead of an
                # opaque calculation id.
                calc_id = rel.get("from")
                if rel.get("relationship") == "SCOPED_TO" and isinstance(calc_id, str):
                    node = builder._get_calculation_node(calc_id)
                    metric_name = node.get("metric_name") if node else None
                    if metric_name:
                        enriched.append({
                            "from": f"Metric:{metric_name}",
                            "relationship": "SCOPED_TO",
                            "to": rel.get("to"),
                            "calculation_id": calc_id,
                        })
                        continue
                enriched.append(rel)
            return enriched, source_label
