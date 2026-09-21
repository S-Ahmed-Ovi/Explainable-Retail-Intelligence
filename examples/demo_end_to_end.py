"""
End-to-end demo: seeds a throwaway SQLite "customer database" with realistic
retail column names (deliberately NOT matching graph_rag's canonical names,
to prove schema discovery + mapping actually works), registers it with
db_project, then runs the full ingestion pipeline: discovery -> mapping ->
calculation -> lineage graph. Mirrors the worked example in Architecture
Doc Sec. 12 / Sec. 19.
"""
import shutil
import sys
from pathlib import Path

# Allow running as `python examples/demo_end_to_end.py` from the project
# root without needing PYTHONPATH set manually.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import numpy as np
import pandas as pd
from sqlalchemy import create_engine

from db_project.manager import ProjectManager
from graph_rag.ingestion.pipeline import IngestionPipeline
from graph_rag.metadata.store import MetadataStore
from graph_rag import config as grconfig

DEMO_DIR = Path(__file__).resolve().parent.parent / "_demo_run"
if DEMO_DIR.exists():
    shutil.rmtree(DEMO_DIR)
DEMO_DIR.mkdir(parents=True)

# ── 1. Build a synthetic "customer" SQLite DB with realistic, non-canonical
#      column names (retail_txn.trans_date, item_code, units_sold, ...) ──
customer_db_path = DEMO_DIR / "customer_pos.db"
engine = create_engine(f"sqlite:///{customer_db_path}")

rng = np.random.default_rng(42)
rows = []
dates = pd.date_range("2026-06-01", periods=95, freq="D")
for store_no in ["17", "22"]:
    for i, d in enumerate(dates):
        base = 120 + rng.normal(0, 6)
        qty = max(0, base)
        if store_no == "17" and i == len(dates) - 1:
            qty = 34  # simulated stockout day: OSA-driven shortfall
        rows.append({
            "store_no": store_no, "item_code": "SKU-1042",
            "trans_date": d.isoformat(), "units_sold": round(qty),
            "unit_price": 25.0,
        })
df = pd.DataFrame(rows)
df.to_sql("retail_txn", engine, if_exists="replace", index=False)

products = pd.DataFrame([{"item_code": "SKU-1042", "retail_price": 25.0, "category": "Beverages"}])
products.to_sql("product_master", engine, if_exists="replace", index=False)
engine.dispose()

# ── 2. Register the source with db_project (Architecture Doc Sec. 2) ──
pm = ProjectManager()
project_id = "acme_pilot"
try:
    pm.remove_source(project_id, "pos")
except Exception:
    pass
pm.create_project(project_id)
pm.add_sql_source(
    project_id, "pos", dialect="sqlite", host="", port=0,
    database=str(customer_db_path),
)

# ── 3. Run the ingestion pipeline: Phase 1 discovery+mapping, Phase 2 calc, Phase 3 graph ──
metadata_store = MetadataStore(db_path=DEMO_DIR / "metadata.db")
grconfig.NEO4J_FALLBACK_PATH = DEMO_DIR / "graph_fallback.json"

pipeline = IngestionPipeline(project_id, pm=pm, metadata_store=metadata_store)

print("=== Phase 1: Schema Discovery + Retail Entity Mapping ===")
discovery_summary = pipeline.run_schema_discovery("pos")
for m in discovery_summary["mappings"]:
    print(f"  {m['raw_table']}.{m['raw_column']}  ->  {m['retail_entity']}.{m['retail_field']}  (confidence={m['confidence']})")

print("\n=== Phase 2 + 3: Calculation Engine + Knowledge Graph ===")
prices_df = pd.DataFrame([{"sku": "SKU-1042", "unit_retail_price": 25.0}])
result = pipeline.run_full_pipeline("pos", product_prices=prices_df)

print(f"rows_ingested={result.rows_ingested}  calculations_produced={result.calculations_produced}")
print("\nFinal report (last 3 rows per store):")
for store_id, g in result.report_df.groupby("store_id"):
    print(g.tail(3).to_string(index=False))

# ── 4. Prove lineage walk-back works end to end (Sec. 12) ──
from graph_rag.lineage.graph_builder import GraphBuilder
lsv_row = result.report_df[(result.report_df["store_id"] == "17")].iloc[-1]
print(f"\nStockout day for Store 17: expected={lsv_row['expected_sales']:.1f} "
      f"actual={lsv_row['actual_sales']:.1f} lost_volume={lsv_row['lost_sales_volume']:.1f} "
      f"lost_value=${lsv_row['lost_sales_value']:.2f} osa={lsv_row['osa_percent']*100:.1f}%")

lsv_calcs = [c for c in result.calculations
             if c.metric_name == "LostSalesVolume" and c.store_id == "17"]
lsv_calcs.sort(key=lambda c: c.period_start)
target = lsv_calcs[-1]

with GraphBuilder(project_id) as graph:
    chain = graph.walk_lineage(target.calculation_id)
    print(f"\nLineage walk-back for {target.calculation_id} ({target.metric_name}, "
          f"store={target.store_id}, sku={target.sku}, period={target.period_start}):")
    for node in chain:
        print(f"  <- {node.get('metric_name')}  output_value={node.get('output_value')}  "
              f"formula={node.get('formula')}")

    evidence = graph.build_evidence_bundle(target)
    print("\nEvidence bundle handed to the evidence-collection step:")
    import json
    print(json.dumps(evidence, indent=2, default=str))

print("\nDemo complete.")
