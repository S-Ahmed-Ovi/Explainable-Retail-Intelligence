"""
graph_rag — Data Intelligence Layer.

This package implements the bottom half of the Explainable Retail
Intelligence architecture:

    Data Intelligence Layer -> graph_rag.schema, graph_rag.ingestion,
                                graph_rag.metrics, graph_rag.calculations,
                                graph_rag.business_rules, graph_rag.lineage
    Storage Layer           -> Neo4j knowledge graph builder
                                (graph_rag.lineage.graph_builder) and the
                                metadata / configuration store
                                (graph_rag.metadata.store)

It never touches: api/, orchestration/, retrieval/, root_cause/, llm/ —
those make up the Application Layer, which only ever reads what this
package produces.

Everything in this package reaches customer data through db_project only.
No SQL/Mongo drivers, tunnel logic, or file parsers are reimplemented here.
"""

__version__ = "1.0.0"
