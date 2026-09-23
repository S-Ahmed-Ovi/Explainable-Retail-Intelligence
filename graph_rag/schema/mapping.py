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

import re
from typing import Any

from graph_rag.metadata.store import MetadataStore, SchemaMapping

# Shared synonym lists, reused across every entity that has the same kind of
# field (a customer's "store" table and "sales" table rarely name a store
# identifier the same way, so these need to be broad and consistent
# everywhere the field appears, not redefined narrower per entity).
_STORE_ID_KW = [
    "store_id", "store_no", "storeid", "store_number", "store_code",
    "shop_id", "shop_no", "shopid", "branch_id", "branch_no", "branchid",
    "outlet_id", "outletid", "location_id", "locationid", "site_id",
    "siteid", "unit_id", "warehouse_id",
]
_STORE_NAME_KW = [
    "store_name", "shop_name", "branch_name", "outlet_name", "location_name",
    "site_name", "name",
]
_SKU_KW = [
    "sku", "sku_id", "skuid", "item_id", "itemid", "item_code", "item_no",
    "product_id", "productid", "product_code", "product_sku", "upc",
    "barcode", "gtin", "part_number", "part_no",
]
_PRODUCT_ID_KW = ["product_id", "productid", "product_code", "id"]
_PRODUCT_NAME_KW = ["product_name", "name", "item_name", "title", "description", "desc"]
_CATEGORY_KW = ["category", "dept", "department", "product_category", "class", "subcategory"]
_PRICE_KW = [
    "price", "retail_price", "unit_price", "list_price", "unit_retail_price",
    "sale_price", "sold_price", "price_each", "cost", "unit_cost", "rate", "amount",
]
_TIMESTAMP_KW = [
    "ts", "date", "sold_at", "transaction_date", "txn_date", "sale_date",
    "order_date", "purchase_date", "timestamp", "datetime", "period",
    "period_start", "day", "created_at",
]
_QTY_KW = [
    "qty", "quantity", "units", "qty_sold", "units_sold", "unit_sold",
    "volume", "count", "sold_qty", "sales_qty", "sales_units",
]
_ON_HAND_KW = [
    "on_hand", "qty_on_hand", "stock_qty", "inventory_qty", "on_hand_qty",
    "stock_level", "available_qty", "quantity_on_hand",
]

# entity -> (table-name keywords, column-name keywords per canonical field)
_ENTITY_RULES: dict[str, dict[str, Any]] = {
    "Store": {
        "table_kw": ["store", "shop", "branch", "outlet", "location", "site"],
        "fields": {
            "store_id": _STORE_ID_KW + ["id"],
            "store_name": _STORE_NAME_KW,
        },
    },
    "SKU": {
        "table_kw": ["sku", "item", "product"],
        "fields": {
            "sku": _SKU_KW + ["id"],
            "product_id": _PRODUCT_ID_KW,
        },
    },
    "Product": {
        "table_kw": ["product", "item"],
        "fields": {
            "sku": _SKU_KW,
            "product_id": _PRODUCT_ID_KW,
            "product_name": _PRODUCT_NAME_KW,
            "category": _CATEGORY_KW,
            "unit_retail_price": _PRICE_KW,
        },
    },
    "Sales": {
        "table_kw": ["sale", "sales", "pos", "transaction", "txn", "order", "receipt"],
        "fields": {
            "store_id": _STORE_ID_KW,
            "sku": _SKU_KW,
            "ts": _TIMESTAMP_KW,
            "qty": _QTY_KW,
            "sold_price_each": _PRICE_KW,
        },
    },
    "Inventory": {
        "table_kw": ["inventory", "stock", "on_hand", "boh", "warehouse"],
        "fields": {
            "store_id": _STORE_ID_KW,
            "sku": _SKU_KW,
            "on_hand_qty": _ON_HAND_KW,
            # Snapshot date -- without it stock levels can't be tied to a
            # period, so availability (OSA) can't be calculated from them.
            "ts": _TIMESTAMP_KW,
        },
    },
}


def _score(name: str, keywords: list[str]) -> float:
    return _score_ranked(name, keywords)[0]


def _score_ranked(name: str, keywords: list[str]) -> tuple[float, int]:
    """(score, keyword_rank). keyword_rank is the position of the matching
    keyword in `keywords` (lower = more specific / preferred), used ONLY to
    break ties between columns that score the same.

    Previously ties were broken by *column order in the customer's table*,
    so a `products` table declaring `product_id` before `sku` had its
    `sku` field silently mapped to `product_id` (both are exact matches in
    _SKU_KW) -- and that in turn silently disabled product-name lookup
    ("Bread 500g" -> SKU), making product-scoped questions fall back to
    whole-store numbers. Keyword priority (\"sku\" outranks \"product_id\")
    makes the mapping independent of column order.
    """
    name_l = name.lower()
    for rank, kw in enumerate(keywords):
        if kw == name_l:
            return 1.0, rank
    # Partial-match tier: require the keyword to appear as a whole
    # underscore/word-delimited token, not as a bare substring anywhere in
    # the name. Without this, short keywords false-positive-match inside
    # unrelated words -- "units_sold" contains "ts" (uni-TS-_sold),
    # "class_id" contains "class" (a category keyword), "composite_id"
    # contains "id" -- these are real observed false matches that
    # corrupted schema mapping and broke the calculation pipeline
    # downstream.
    tokens = re.split(r"[^a-z0-9]+", name_l)
    for rank, kw in enumerate(keywords):
        if kw in tokens:
            return 0.7, rank
    # Fallback: keyword as a substring but anchored at a token boundary
    # (handles keywords that are themselves multi-token, e.g. "sold_at").
    for rank, kw in enumerate(keywords):
        pattern = r"(?<![a-z0-9])" + re.escape(kw) + r"(?![a-z0-9])"
        if re.search(pattern, name_l):
            return 0.7, rank
    return 0.0, len(keywords)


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
                best_col, best_score, best_rank = None, 0.0, len(kw_list)
                for col in columns:
                    s, rank = _score_ranked(col, kw_list)
                    if s > best_score or (s == best_score and s > 0 and rank < best_rank):
                        best_col, best_score, best_rank = col, s, rank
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
