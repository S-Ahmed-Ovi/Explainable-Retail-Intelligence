"""
graph_rag/schema/mapping.py

"Retail Schema Mapping links the customer's actual column/table names to
canonical retail concepts (Store, SKU, Sales...)" (Architecture Doc Sec. 8).

This is a heuristic, keyword-based first pass — every customer's raw schema
is different (Guiding Principle: "Multi-tenant and schema-aware from day
one"), so mapping cannot be hardcoded. Matches are scored by confidence and
persisted to the metadata store (graph_rag.metadata.store) for the
calculation engine and ingestion pipeline to resolve by canonical name
instead of hardcoding a customer's actual table names.

This is intentionally simple and inspectable rather than ML-driven: a wrong
guess here is caught at Phase-1 checkpoint review (Task Distribution Sec. 4)
by a human confirming the mapping, not silently propagated into calculations.
"""
from __future__ import annotations

from typing import Any

from graph_rag.metadata.store import MetadataStore, SchemaMapping

# entity -> (table-name keywords, column-name keywords per canonical field)
_ENTITY_RULES: dict[str, dict[str, Any]] = {
    "Store": {
        "table_kw": ["store"],
        "fields": {
            "store_id": ["store_id", "store_no", "storeid", "store_number", "id"],
            "store_name": ["store_name", "name", "location_name"],
        },
    },
    "SKU": {
        "table_kw": ["sku", "item", "product"],
        "fields": {
            "sku": ["sku", "item_id", "item_code", "product_id", "id"],
            "product_id": ["product_id"],
        },
    },
    "Product": {
        "table_kw": ["product", "item"],
        "fields": {
            "product_id": ["product_id", "id"],
            "category": ["category", "dept", "department"],
            "unit_retail_price": ["price", "retail_price", "unit_price", "list_price"],
        },
    },
    "Sales": {
        "table_kw": ["sale", "pos", "transaction", "order"],
        "fields": {
            "store_id": ["store_id", "store_no"],
            "sku": ["sku", "item_id", "item_code", "product_id"],
            "ts": ["ts", "date", "sold_at", "transaction_date", "timestamp"],
            "qty": ["qty", "quantity", "units", "qty_sold", "units_sold"],
            "sold_price_each": ["price", "unit_price", "sold_price", "sale_price"],
        },
    },
    "Inventory": {
        "table_kw": ["inventory", "stock", "on_hand", "boh"],
        "fields": {
            "store_id": ["store_id", "store_no"],
            "sku": ["sku", "item_id", "item_code", "product_id"],
            "on_hand_qty": ["on_hand", "qty_on_hand", "stock_qty", "inventory_qty"],
        },
    },
}


def _score(name: str, keywords: list[str]) -> float:
    name_l = name.lower()
    for kw in keywords:
        if kw == name_l:
            return 1.0
    for kw in keywords:
        if kw in name_l:
            return 0.7
    return 0.0


def map_schema_to_retail_entities(
    raw_schema: dict[str, list[str]],
    project_id: str,
    source_name: str,
    metadata_store: MetadataStore,
    min_confidence: float = 0.5,
) -> list[SchemaMapping]:
    """raw_schema: {table_name: [column_name, ...]} as returned by
    schema.discovery.discover_schema. Persists every mapping found at or
    above min_confidence and returns them."""
    mappings: list[SchemaMapping] = []

    for table, columns in raw_schema.items():
        table_l = table.lower()
        for entity, rule in _ENTITY_RULES.items():
            table_score = max([_score(table_l, rule["table_kw"])] + [0.3])  # table match is a bonus, not required
            for field_name, kw_list in rule["fields"].items():
                best_col, best_score = None, 0.0
                for col in columns:
                    s = _score(col, kw_list)
                    if s > best_score:
                        best_col, best_score = col, s
                combined = max(best_score, best_score * 0.5 + table_score * 0.5) if table_score > 0.3 else best_score
                if best_col and combined >= min_confidence:
                    m = SchemaMapping(
                        project_id=project_id, source_name=source_name,
                        raw_table=table, raw_column=best_col,
                        retail_entity=entity, retail_field=field_name,
                        confidence=round(combined, 2),
                    )
                    metadata_store.save_schema_mapping(m)
                    mappings.append(m)
    return mappings
