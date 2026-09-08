"""
graph_rag — Data Intelligence Layer (Ovi's ownership area).

This package implements the bottom half of the Explainable Retail
Intelligence architecture (System Architecture & Design Blueprint v1.0):

    Data Intelligence Layer  -> graph_rag.schema, graph_rag.ingestion,
                                 graph_rag.metrics, graph_rag.calculations,
                                 graph_rag.business_rules, graph_rag.lineage
    Storage Layer (my slice) -> Neo4j knowledge graph builder
                                 (graph_rag.lineage.graph_builder) and the
                                 metadata / configuration store
                                 (graph_rag.metadata.store)

It never touches: api/, orchestration/, retrieval/, root_cause/, llm/ — the
GraphRAG Intelligence Layer and above are Kamrul's ownership per the
Task Distribution companion document, Section 2-3.

Everything in this package reaches customer data through db_project only
(see graph_rag._db_project_vendor, a straight copy of the existing,
already-built db_project connection layer). No SQL/Mongo drivers, tunnel
logic, or file parsers are reimplemented here (Architectural Rule #2).
"""

__version__ = "1.0.0"
