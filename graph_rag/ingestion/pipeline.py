"""
graph_rag/ingestion/pipeline.py

Ties together schema discovery, mapping, calculations, and graph writes into the repeatable, per-project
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
from graph_rag.schema.safe_identifier import assert_safe_identifier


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
    products_df: Optional[pd.DataFrame] = None
    # Period-level raw sales (store, sku, period -> qty_sold, revenue,
    # priced_qty): what quantity / revenue / product-list questions read.
    period_sales_df: Optional[pd.DataFrame] = None
    # REAL stock records (store, sku, period_start, on_hand_qty) -- only
    # present when the connected data actually has an inventory table. When
    # None, availability (OSA) is not measurable and must be reported as such.
    inventory_df: Optional[pd.DataFrame] = None
    # {"available": bool, "code": str, "reason": str, "table": str|None, "rows": int}
    inventory_status: dict = field(default_factory=dict)
    # Tables the schema mapper recognised in this source (for honest
    # "what data is connected" messages).
    source_tables: list[str] = field(default_factory=list)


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

        # Every table that maps all required fields is a candidate -- but the
        # fuzzy mapper also matches an inventory table's `on_hand_qty` to the
        # "qty" keyword and its snapshot date to "ts", so a real stock table
        # can look like a sales table (and, sorting first alphabetically, used
        # to be picked -- reporting stock levels as units sold). Rank instead
        # of taking the first hit: skip tables that are recognisably inventory
        # (they map an on-hand quantity) when another candidate exists, then
        # prefer the highest total mapping confidence.
        inventory_tables = {
            m["raw_table"] for m in mappings
            if m["retail_entity"] == "Inventory" and m["retail_field"] == "on_hand_qty"
            and m["source_name"] == source_name
        }
        candidates = [t for t, fields in by_table.items() if all(f in fields for f in required)]
        non_inventory = [t for t in candidates if t not in inventory_tables]
        pool = non_inventory or candidates
        table = None
        if pool:
            table = max(pool, key=lambda t: sum(by_table[t][f][1] for f in required))
        if table is None:
            raise ValueError(
                f"No single mapped table covers all required Sales fields {required}. "
                f"Found per-table coverage: { {t: list(f) for t, f in by_table.items()} }"
            )
        field_to_col = {field_name: col_conf[0] for field_name, col_conf in by_table[table].items()}

        assert_safe_identifier(table, "table")
        for col in field_to_col.values():
            assert_safe_identifier(col, "column")
        select_parts = [f"{field_to_col[f]} AS {f}" for f in required]
        if "sold_price_each" in field_to_col:
            select_parts.append(f"{field_to_col['sold_price_each']} AS sold_price_each")
        else:
            select_parts.append("NULL AS sold_price_each")
        sql = f"SELECT {', '.join(select_parts)} FROM {table}"
        return sql, field_to_col

    def _resolve_product_query(self, source_name: str) -> Optional[tuple[str, dict[str, str]]]:
        """Same idea as _resolve_sales_query, but for the Product entity
        (sku -> product_name/category), so a question naming a product by
        name ("Sourdough Loaf") can be resolved to a sku the same way a
        question naming a store resolves to a store_id. Returns None
        (never raises) when no Product table was mapped -- product-name
        lookup is a nice-to-have, not a requirement for the core Sales
        pipeline to run.
        """
        mappings = self.metadata_store.get_schema_mappings(self.project_id)
        product_maps = [m for m in mappings if m["retail_entity"] == "Product" and m["source_name"] == source_name]
        if not product_maps:
            return None

        by_table: dict[str, dict[str, tuple[str, float]]] = {}
        for m in product_maps:
            slot = by_table.setdefault(m["raw_table"], {})
            existing = slot.get(m["retail_field"])
            if existing is None or m["confidence"] > existing[1]:
                slot[m["retail_field"]] = (m["raw_column"], m["confidence"])

        table = None
        for cand_table, fields in by_table.items():
            if "sku" in fields and "product_name" in fields:
                table = cand_table
                break
        if table is None:
            return None

        field_to_col = {field_name: col_conf[0] for field_name, col_conf in by_table[table].items()}
        assert_safe_identifier(table, "table")
        for col in field_to_col.values():
            assert_safe_identifier(col, "column")
        select_parts = [f"{field_to_col['sku']} AS sku", f"{field_to_col['product_name']} AS product_name"]
        if "category" in field_to_col:
            select_parts.append(f"{field_to_col['category']} AS category")
        sql = f"SELECT {', '.join(select_parts)} FROM {table}"
        return sql, field_to_col

    def _resolve_product_prices_query(self, source_name: str) -> Optional[tuple[str, dict[str, str]]]:
        """Resolve a (sku -> unit_retail_price) lookup for Stage 9 (Lost
        Sales Value), independent of the product-name lookup above: a
        customer's Product/SKU table very often carries a price column
        without a product_name column (e.g. a single flat POS extract with
        sku + price + qty and no separate product master), so this must not
        require product_name to be mapped. Returns None (never raises) when
        no table has both sku and unit_retail_price mapped -- callers should
        fall back to deriving price from the raw Sales rows themselves.
        """
        mappings = self.metadata_store.get_schema_mappings(self.project_id)
        product_maps = [m for m in mappings if m["retail_entity"] == "Product" and m["source_name"] == source_name]
        if not product_maps:
            return None

        by_table: dict[str, dict[str, tuple[str, float]]] = {}
        for m in product_maps:
            slot = by_table.setdefault(m["raw_table"], {})
            existing = slot.get(m["retail_field"])
            if existing is None or m["confidence"] > existing[1]:
                slot[m["retail_field"]] = (m["raw_column"], m["confidence"])

        table = None
        for cand_table, fields in by_table.items():
            if "sku" in fields and "unit_retail_price" in fields:
                table = cand_table
                break
        if table is None:
            return None

        field_to_col = {field_name: col_conf[0] for field_name, col_conf in by_table[table].items()}
        assert_safe_identifier(table, "table")
        for col in field_to_col.values():
            assert_safe_identifier(col, "column")
        select_parts = [
            f"{field_to_col['sku']} AS sku",
            f"{field_to_col['unit_retail_price']} AS unit_retail_price",
        ]
        sql = f"SELECT DISTINCT {', '.join(select_parts)} FROM {table}"
        return sql, field_to_col

    def _resolve_inventory_query(
        self, source_name: str
    ) -> tuple[Optional[str], Optional[dict[str, str]], dict]:
        """Find a REAL inventory/stock table: one that maps store_id, sku, a
        snapshot date AND an on-hand quantity. Returns (sql, field_to_col,
        status) -- sql is None (never raises) when no such table exists, and
        `status` says exactly why, so callers can tell the user what data is
        missing instead of approximating availability from sales.

        A table is NOT accepted merely because the mapper matched its store_id
        / sku columns to the Inventory entity (that happens for every table
        with those columns, e.g. the sales table); on_hand_qty is what proves
        stock is actually recorded.
        """
        mappings = self.metadata_store.get_schema_mappings(self.project_id)
        inv_maps = [m for m in mappings if m["retail_entity"] == "Inventory" and m["source_name"] == source_name]

        by_table: dict[str, dict[str, tuple[str, float]]] = {}
        for m in inv_maps:
            slot = by_table.setdefault(m["raw_table"], {})
            existing = slot.get(m["retail_field"])
            if existing is None or m["confidence"] > existing[1]:
                slot[m["retail_field"]] = (m["raw_column"], m["confidence"])

        with_on_hand = {t: f for t, f in by_table.items() if "on_hand_qty" in f}
        if not with_on_hand:
            return None, None, {
                "available": False, "code": "no_inventory_table", "table": None, "rows": 0,
                "reason": "No table with stock-on-hand quantities was found in the connected data.",
            }

        needed = ["store_id", "sku", "ts", "on_hand_qty"]
        for table, fields in with_on_hand.items():
            if all(f in fields for f in needed):
                field_to_col = {f: fields[f][0] for f in needed}
                assert_safe_identifier(table, "table")
                for col in field_to_col.values():
                    assert_safe_identifier(col, "column")
                sql = "SELECT " + ", ".join(f"{field_to_col[f]} AS {f}" for f in needed) + f" FROM {table}"
                return sql, field_to_col, {"available": True, "code": "ok", "table": table, "rows": 0, "reason": ""}

        table, fields = next(iter(with_on_hand.items()))
        missing = [f for f in needed if f not in fields]
        return None, None, {
            "available": False, "code": "inventory_table_incomplete", "table": table, "rows": 0,
            "reason": f"Table '{table}' has stock quantities but no column identifying: {', '.join(missing)}.",
        }

    @staticmethod
    def _normalize_inventory(raw_inventory: pd.DataFrame) -> pd.DataFrame:
        """Snapshot timestamps -> the same period_start ISO dates the sales
        pipeline uses (config.PERIOD_FREQ), so stock and sales line up."""
        from graph_rag import config as _config

        df = raw_inventory.copy()
        df["ts"] = pd.to_datetime(df["ts"], errors="coerce")
        df = df.dropna(subset=["ts"])
        period = df["ts"].dt.to_period(_config.PERIOD_FREQ)
        df["period_start"] = period.apply(lambda p: p.start_time.date().isoformat())
        df["on_hand_qty"] = pd.to_numeric(df["on_hand_qty"], errors="coerce")
        return df[["store_id", "sku", "period_start", "on_hand_qty"]]

    @staticmethod
    def _derive_product_prices_from_sales(raw_sales: pd.DataFrame) -> pd.DataFrame:
        """Fallback price source (Stage 9) for customers with no separate
        Product/price table mapped -- e.g. a single flat POS extract where
        price only ever appears per-transaction as `sold_price_each`. Uses
        the most recent non-null price observed per sku, since retail
        prices do change over time and the latest one is the best single
        estimate available without a dedicated price table. Never fabricates
        a price for a sku that has none -- those rows simply have no entry
        in the returned frame, and Stage 9's own reject-and-surface rule
        takes it from there.
        """
        if raw_sales.empty or "sold_price_each" not in raw_sales.columns:
            return pd.DataFrame(columns=["sku", "unit_retail_price"])

        priced = raw_sales.dropna(subset=["sold_price_each"]).copy()
        if priced.empty:
            return pd.DataFrame(columns=["sku", "unit_retail_price"])

        sort_cols = [c for c in ("ts",) if c in priced.columns]
        if sort_cols:
            priced = priced.sort_values(sort_cols)
        latest = priced.groupby("sku", as_index=False)["sold_price_each"].last()
        return latest.rename(columns={"sold_price_each": "unit_retail_price"})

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

            # Best-effort: also resolve product_name -> sku, when a
            # Product table was mapped, so product-name questions
            # ("Sourdough Loaf") can be scoped to a sku the same way a
            # store name resolves to a store_id. Never fails the run --
            # a customer without a separate product master table still
            # gets the full Sales pipeline, just no product-name lookup.
            products_df: Optional[pd.DataFrame] = None
            try:
                product_query = self._resolve_product_query(source_name)
                if product_query is not None:
                    product_sql, _ = product_query
                    products_df = self.pm.query_sql(self.project_id, source_name, product_sql)
            except Exception as exc:  # pragma: no cover - defensive only
                warnings.append(f"Product lookup unavailable: {exc}")

            # Resolve Stage 9 (Lost Sales Value) unit prices. An explicit
            # caller-supplied `product_prices` always wins (e.g. tests/demo
            # scripts that build it by hand). Otherwise: try a mapped
            # Product/SKU table with a price column; if none was mapped
            # (or the mapped table has 0 usable price rows), fall back to
            # deriving price per-sku from the raw Sales rows themselves
            # (`sold_price_each`) so a single flat POS extract still gets
            # real lost-sales-value math instead of every row being
            # silently left NULL for a solvable reason.
            if product_prices is None:
                try:
                    price_query = self._resolve_product_prices_query(source_name)
                    if price_query is not None:
                        price_sql, _ = price_query
                        product_prices = self.pm.query_sql(self.project_id, source_name, price_sql)
                except Exception as exc:  # pragma: no cover - defensive only
                    warnings.append(f"Product price lookup unavailable: {exc}")

                if product_prices is None or product_prices.empty:
                    derived = self._derive_product_prices_from_sales(raw_sales)
                    if not derived.empty:
                        product_prices = derived
                        warnings.append(
                            "No Product price table mapped (or it had no usable rows) -- "
                            "lost_sales_value uses the most recent sold_price_each observed "
                            "per SKU in the raw Sales data instead."
                        )

            # Best-effort: load REAL inventory/stock records, if the customer's
            # data has them. Availability (OSA) is only ever reported from this;
            # its absence is recorded (not papered over) so the chat can say
            # "OSA cannot be determined" and name the data that's needed.
            inventory_df: Optional[pd.DataFrame] = None
            inventory_status: dict = {
                "available": False, "code": "no_inventory_table", "table": None, "rows": 0,
                "reason": "No table with stock-on-hand quantities was found in the connected data.",
            }
            try:
                inv_sql, _inv_cols, inv_status = self._resolve_inventory_query(source_name)
                inventory_status = inv_status
                if inv_sql is not None:
                    raw_inventory = self.pm.query_sql(self.project_id, source_name, inv_sql)
                    inventory_df = self._normalize_inventory(raw_inventory)
                    inventory_status["rows"] = int(len(inventory_df))
                    if inventory_df.empty:
                        inventory_df = None
                        inventory_status.update(
                            available=False, code="inventory_table_empty",
                            reason=f"The inventory table '{inventory_status.get('table')}' has no usable rows.",
                        )
            except Exception as exc:  # pragma: no cover - defensive only
                inventory_df = None
                inventory_status = {
                    "available": False, "code": "inventory_load_failed", "table": None, "rows": 0,
                    "reason": f"Inventory data could not be loaded: {exc}",
                }
                warnings.append(f"Inventory lookup unavailable: {exc}")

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
            # nodes into Neo4j (or its local fallback). Batched (see
            # GraphBuilder.upsert_entities_batch/upsert_calculations) so
            # this is a small constant number of round-trips against a
            # live Neo4j driver regardless of dataset size, not one
            # round-trip per store/sku/calculation.
            with GraphBuilder(self.project_id) as graph:
                store_ids = result.report_df["store_id"].astype(str).unique()
                sku_ids = result.report_df["sku"].astype(str).unique()
                graph.upsert_entities_batch("Store", [(s, {}) for s in store_ids])
                graph.upsert_entities_batch("SKU", [(s, {}) for s in sku_ids])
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
                products_df=products_df,
                period_sales_df=result.period_sales,
                inventory_df=inventory_df,
                inventory_status=inventory_status,
                source_tables=sorted({
                    m["raw_table"]
                    for m in self.metadata_store.get_schema_mappings(self.project_id)
                    if m["source_name"] == source_name
                }),
            )
            self.metadata_store.finish_job(self.project_id, job_id, "success", {
                "rows_ingested": run_result.rows_ingested,
                "calculations_produced": run_result.calculations_produced,
            })
            return run_result
        except Exception as e:
            self.metadata_store.finish_job(self.project_id, job_id, "failed", {"error": str(e)})
            raise
