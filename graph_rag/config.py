"""
graph_rag/config.py
Single place every threshold, storage path, and env-derived setting is read
from. No bare os.getenv anywhere else in this tree, so a threshold change is
auditable and reproducible (every Calculation record stores the parameter
values that were active when it ran — see calculations/records.py).

Where a default originates from the impulse_lsm reference implementation
(app/settings.py) this is noted, since that engine's thresholds have already
been tuned against real POS/inventory data and are reused rather than
re-derived from scratch (Task Distribution Sec. 2: "reuse, don't rebuild").
"""
from __future__ import annotations

import os
from pathlib import Path

# Load .env *here*, before any os.getenv() call below runs, and before any
# other module in this project reads an environment variable. This used to
# only happen in llm/explainer.py -- fine for the Groq key (nothing needs
# it until an explanation is generated), but wrong for everything in this
# file: config.py is typically the first graph_rag module imported (by
# api/main.py's router chain), so its os.getenv() calls executed, and
# cached their results as module-level constants, *before* llm/explainer.py
# ever got a chance to load the .env file. In practice this meant
# GRAPH_RAG_NEO4J_PASSWORD (and every other setting here) silently read as
# "" from a real process environment even when .env had the correct value
# in it -- Neo4j auth would then fail with an empty password and the app
# would fall back to the local JSON graph store without ever surfacing why.
# python-dotenv never overrides a variable already set in the real
# environment (its default), so this is safe to call unconditionally.
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:  # pragma: no cover - python-dotenv is a hard requirement
    pass            # (requirements.txt), but never let its absence crash config import.

BASE_DIR = Path(__file__).resolve().parent.parent

# --- Metadata / configuration store (Architecture Doc Sec. 5) ---
# Per-project schema mappings, metric registry, business-rule definitions,
# and job state all live here. SQLite by default (zero setup); point
# GRAPH_RAG_METADATA_DB_URL at Postgres for production multi-tenant use —
# switching stores is a config change only, no code change.
METADATA_DB_PATH = Path(os.getenv("GRAPH_RAG_METADATA_DB_PATH", str(BASE_DIR / "storage" / "metadata.db")))
METADATA_DB_URL = os.getenv("GRAPH_RAG_METADATA_DB_URL", f"sqlite:///{METADATA_DB_PATH}")

# --- Neo4j knowledge graph (Architecture Doc Sec. 6, Diagram 4) ---
NEO4J_URI = os.getenv("GRAPH_RAG_NEO4J_URI", "bolt://localhost:7687")
NEO4J_USER = os.getenv("GRAPH_RAG_NEO4J_USER", "neo4j")
NEO4J_PASSWORD = os.getenv("GRAPH_RAG_NEO4J_PASSWORD", "")
# When Neo4j isn't reachable (local dev, CI, this demo run) the graph
# builder transparently falls back to a JSON-backed in-memory graph store
# with an identical upsert_* / query surface, so calculations/ and
# lineage/ code never needs an `if neo4j_available` branch.
NEO4J_FALLBACK_PATH = Path(os.getenv("GRAPH_RAG_NEO4J_FALLBACK_PATH", str(BASE_DIR / "storage" / "graph_fallback.json")))

# --- Calculation engine thresholds ---
# Reused as-is from impulse_lsm/app/settings.py (proven against real
# POS + inventory data in that project's test suite; see
# calculations/README.md worked example for why each one is set this way).
Z_SCORE_OUTLIER_THRESHOLD = float(os.getenv("GRAPH_RAG_Z_SCORE_OUTLIER_THRESHOLD", "2.5"))
BASELINE_WINDOW_PERIODS = int(os.getenv("GRAPH_RAG_BASELINE_WINDOW_PERIODS", "70"))
MIN_PERIODS_FOR_BASELINE = int(os.getenv("GRAPH_RAG_MIN_PERIODS_FOR_BASELINE", "3"))
PERIOD_FREQ = os.getenv("GRAPH_RAG_PERIOD_FREQ", "D")  # D=daily, W=weekly
OOS_RATIO_THRESHOLD = float(os.getenv("GRAPH_RAG_OOS_RATIO_THRESHOLD", "0.70"))
OOS_HEALTHY_RATIO = float(os.getenv("GRAPH_RAG_OOS_HEALTHY_RATIO", "0.90"))
OOS_FULL_LOSS_RATIO = float(os.getenv("GRAPH_RAG_OOS_FULL_LOSS_RATIO", "0.50"))

# --- Business-rule / formula versions currently approved for production use.
# Bumping these is how a formula change is tracked; every Calculation
# record stores the version that was active when it ran (Architecture Doc
# Sec. 9: "Formula: Identifier/version of the formula applied").
# Kept as bare version strings (not "rule_id.version") so no parsing is
# needed anywhere a version is looked up.
BASELINE_RULE_VERSION = os.getenv("GRAPH_RAG_BASELINE_RULE_VERSION", "v1.2")
LSM_RULE_VERSION = os.getenv("GRAPH_RAG_LSM_RULE_VERSION", "v2.0")

METADATA_DB_PATH.parent.mkdir(parents=True, exist_ok=True)
