"""
graph_rag/ingestion/pipeline.py

Ties together every module Ovi owns into the repeatable, per-project
pipeline described in Architecture Doc Sec. 8 (Diagram 3) and delivers the
Phase 1-3 checkpoints from the Task Distribution companion document:

    Phase 1: db_project connects; schema discovery + retail entity mapping
             for a pilot project.
    Phase 2: metrics/calculations/business_rules build the full LSM chain
             with lineage.
    Phase 3: Neo4j graph builder upserts entities + calculation/lineage
             nodes.

Raw data enters exclusively through db_project (Architectural Rule #1/#2) --
this module never opens a SQL connection itself; it always goes through
db_project.manager.ProjectManager.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

import pandas as pd

from db_project.manager import ProjectManager

from graph_rag.business_rules.rules import register_default_rules
from graph_rag.calculations.engine import CalculationEngine
from graph_rag.lineage.graph_builder import GraphBuilder
from graph_rag.metadata.store import MetadataStore
from graph_rag.metrics.registry import register_metric_chain
from graph_rag.schema.discovery import discover_schema
from graph_rag.schema.mapping import map_schema_to_retail_entities


@dataclass
class IngestionRunResult:
    project_id: str
    tables_discovered: int
    mappings_created: int
    rows_ingested: int
    calculations_produced: int
    report_df: pd.DataFrame
    calculations: list = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


class IngestionPipeline:
    """One instance per project. Owns the db_project ProjectManager handle,
    the metadata store, and the graph builder, and sequences: connect ->
    discover -> map -> ingest -> calculate -> persist lineage."""

    def __init__(self, project_id: str, pm: Optional[ProjectManager] = None,
                 metadata_store: Optional[MetadataStore] = None) -> None:
        self.project_id = project_id
        self.pm = pm or ProjectManager()
        self.metadata_store = metadata_store or MetadataStore()

    # ── Phase 1: foundation ─────────────────────────────────────────────

    def run_schema_discovery(self, source_name: str) -> dict:
        """Connects via db_project, discovers the raw schema, maps it to
        canonical retail entities, and persists both. Returns a summary."""
        raw_schema = discover_schema(self.pm, self.project_id, source_name)
        mappings = map_schema_to_retail_entities(
            raw_schema, self.project_id, source_name, self.metadata_store
        )
        return {
            "source": source_name,
            "tables_found": len(raw_schema),
            "mappings_created": len(mappings),
            "mappings": [m.__dict__ for m in mappings],
        }

    def _resolve_sales_query(self, source_name: str) -> tuple[str, dict[str, str]]:
        """Builds a SELECT that aliases the customer's actual Sales columns
        to the canonical names the calculation engine expects
        (store_id, sku, ts, qty, sold_price_each), using the mapping
        persisted in Phase 1. Never hardcodes a customer's column names."""
        mappings = self.metadata_store.get_schema_mappings(self.project_id)
        sales_maps = [m for m in mappings if m["retail_entity"] == "Sales" and m["source_name"] == source_name]
        if not sales_maps:
            raise ValueError(
                f"No Sales mapping found for project '{self.project_id}' / source "
                f"'{source_name}'. Run run_schema_discovery() first."
            )
        required = ["store_id", "sku", "ts", "qty"]

        # A customer's raw schema may spread Sales-entity fields across
        # several tables (e.g. price living on a product master rather than
        # the transaction log). Pick whichever single table covers every
        # *required* field with the fewest gaps, preferring higher-confidence
        # matches when a field is mapped from more than one table.
        by_table: dict[str, dict[str, tuple[str, float]]] = {}
        for m in sales_maps:
            slot = by_table.setdefault(m["raw_table"], {})
            existing = slot.get(m["retail_field"])
            if existing is None or m["confidence"] > existing[1]:
                slot[m["retail_field"]] = (m["raw_column"], m["confidence"])

        table = None
        for cand_table, fields in by_table.items():
            if all(f in fields for f in required):
                table = cand_table
                break
        if table is None:
            raise ValueError(
                f"No single mapped table covers all required Sales fields {required}. "
                f"Found per-table coverage: { {t: list(f) for t, f in by_table.items()} }"
            )
        field_to_col = {field_name: col_conf[0] for field_name, col_conf in by_table[table].items()}

        select_parts = [f"{field_to_col[f]} AS {f}" for f in required]
        if "sold_price_each" in field_to_col:
            select_parts.append(f"{field_to_col['sold_price_each']} AS sold_price_each")
        else:
            select_parts.append("NULL AS sold_price_each")
        sql = f"SELECT {', '.join(select_parts)} FROM {table}"
        return sql, field_to_col

    # ── Phase 2 & 3: calculation + lineage ──────────────────────────────

    def run_full_pipeline(
        self,
        source_name: str,
        ranging_df: Optional[pd.DataFrame] = None,
        exclusions_df: Optional[pd.DataFrame] = None,
        promotions_df: Optional[pd.DataFrame] = None,
        product_prices: Optional[pd.DataFrame] = None,
        job_id: Optional[str] = None,
    ) -> IngestionRunResult:
        import uuid
        job_id = job_id or str(uuid.uuid4())
        self.metadata_store.start_job(self.project_id, job_id, "ingestion_and_calculation")
        warnings: list[str] = []

        try:
            # Register the approved rule set + metric registry for this
            # project (idempotent; Sec. 5 metadata store).
            register_default_rules(self.metadata_store, self.project_id)
            register_metric_chain(self.metadata_store, self.project_id)

            # Phase 1 checkpoint: read raw sales through db_project only.
            sql, _ = self._resolve_sales_query(source_name)
            raw_sales = self.pm.query_sql(self.project_id, source_name, sql)

            # Phase 2 checkpoint: deterministic calculation chain.
            engine = CalculationEngine(self.project_id)
            result = engine.run(
                raw_sales=raw_sales,
                ranging_df=ranging_df,
                exclusions_df=exclusions_df,
                promotions_df=promotions_df,
                product_prices=product_prices,
            )

            # Phase 3 checkpoint: persist entities + calculation/lineage
            # nodes into Neo4j (or its local fallback).
            with GraphBuilder(self.project_id) as graph:
                for store_id in result.report_df["store_id"].astype(str).unique():
                    graph.upsert_entity("Store", store_id, {})
                for sku in result.report_df["sku"].astype(str).unique():
                    graph.upsert_entity("SKU", sku, {})
                graph.upsert_calculations(result.calculations)

            run_result = IngestionRunResult(
                project_id=self.project_id,
                tables_discovered=len(self.metadata_store.get_schema_mappings(self.project_id)),
                mappings_created=len(self.metadata_store.get_schema_mappings(self.project_id)),
                rows_ingested=len(raw_sales),
                calculations_produced=len(result.calculations),
                report_df=result.report_df,
                calculations=result.calculations,
                warnings=warnings,
            )
            self.metadata_store.finish_job(self.project_id, job_id, "success", {
                "rows_ingested": run_result.rows_ingested,
                "calculations_produced": run_result.calculations_produced,
            })
            return run_result
        except Exception as e:
            self.metadata_store.finish_job(self.project_id, job_id, "failed", {"error": str(e)})
            raise
