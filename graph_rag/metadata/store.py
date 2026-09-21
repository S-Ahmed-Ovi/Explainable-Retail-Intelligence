"""
graph_rag/metadata/store.py

The metadata / configuration store from the Storage Layer row of the
architecture table (Architecture Doc Sec. 3, Sec. 5):

    "Per-project schema mappings, metric registry, business-rule
     definitions, job state."

This is deliberately separate from db_project's own projects/{id}/config.json
(which only knows about *connections*, not retail semantics) and separate
from Neo4j (which holds the reasoning graph, not raw config rows). It is
plain relational storage — SQLite by default, swappable via
config.METADATA_DB_URL — because none of these four things are graph-shaped
or need vector search; they're small, structured, per-project settings that
the API layer and the calculation engine both read.

Four tables, matching the four items the architecture doc names:
    schema_mappings   -- per-project column -> retail-entity mapping
    metric_registry   -- which metrics are enabled for a project + version
    business_rules     -- versioned, approved rule definitions
    job_state          -- ingestion / pipeline run bookkeeping
"""
from __future__ import annotations

import json
import sqlite3
import threading
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator, Optional

from graph_rag import config

_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS schema_mappings (
    project_id      TEXT NOT NULL,
    source_name     TEXT NOT NULL,
    raw_table       TEXT NOT NULL,
    raw_column      TEXT,
    retail_entity   TEXT NOT NULL,   -- Store | SKU | Product | Sales | Inventory | ...
    retail_field    TEXT,            -- canonical field name on that entity
    confidence      REAL DEFAULT 1.0,
    mapped_at       TEXT NOT NULL,
    PRIMARY KEY (project_id, source_name, raw_table, raw_column, retail_entity)
);

CREATE TABLE IF NOT EXISTS metric_registry (
    project_id      TEXT NOT NULL,
    metric_name     TEXT NOT NULL,   -- e.g. LostSalesVolume
    version         TEXT NOT NULL,   -- e.g. lsm_graduated_oos.v2.0
    enabled         INTEGER DEFAULT 1,
    definition_json TEXT NOT NULL,
    registered_at   TEXT NOT NULL,
    PRIMARY KEY (project_id, metric_name)
);

CREATE TABLE IF NOT EXISTS business_rules (
    project_id      TEXT NOT NULL,
    rule_id         TEXT NOT NULL,   -- e.g. baseline_trailing_window
    version         TEXT NOT NULL,   -- e.g. v1.2
    status          TEXT NOT NULL,   -- draft | approved | retired
    definition_json TEXT NOT NULL,
    approved_at     TEXT,
    PRIMARY KEY (project_id, rule_id, version)
);

CREATE TABLE IF NOT EXISTS job_state (
    project_id      TEXT NOT NULL,
    job_id          TEXT NOT NULL,
    job_type        TEXT NOT NULL,   -- ingestion | calculation | graph_build | embedding_refresh
    status          TEXT NOT NULL,   -- running | success | failed
    started_at      TEXT NOT NULL,
    finished_at     TEXT,
    detail_json     TEXT,
    PRIMARY KEY (project_id, job_id)
);
"""


@dataclass
class SchemaMapping:
    project_id: str
    source_name: str
    raw_table: str
    raw_column: Optional[str]
    retail_entity: str
    retail_field: Optional[str]
    confidence: float = 1.0
    mapped_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


class MetadataStore:
    """Thin, thread-safe wrapper around a SQLite file. One store per process
    is fine; each call opens/closes its own connection, so multiple
    processes (e.g. the API and a background ingestion job) can share the
    same file safely."""

    def __init__(self, db_path: Optional[Path] = None) -> None:
        self.db_path = Path(db_path) if db_path else config.METADATA_DB_PATH
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        with self._connect() as conn:
            conn.executescript(_SCHEMA_SQL)

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()

    # ── schema mappings ─────────────────────────────────────────────────

    def save_schema_mapping(self, mapping: SchemaMapping) -> None:
        with self._lock, self._connect() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO schema_mappings "
                "(project_id, source_name, raw_table, raw_column, retail_entity, "
                " retail_field, confidence, mapped_at) VALUES (?,?,?,?,?,?,?,?)",
                (mapping.project_id, mapping.source_name, mapping.raw_table,
                 mapping.raw_column, mapping.retail_entity, mapping.retail_field,
                 mapping.confidence, mapping.mapped_at),
            )

    def get_schema_mappings(self, project_id: str) -> list[dict]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM schema_mappings WHERE project_id = ?", (project_id,)
            ).fetchall()
            return [dict(r) for r in rows]

    def resolve_entity_table(self, project_id: str, retail_entity: str) -> Optional[str]:
        """Given a canonical retail entity ('Sales', 'Store', ...), return the
        raw table it's mapped to for this project. Used by the calculation
        engine so it never hardcodes a customer's table names."""
        with self._connect() as conn:
            row = conn.execute(
                "SELECT raw_table FROM schema_mappings "
                "WHERE project_id = ? AND retail_entity = ? LIMIT 1",
                (project_id, retail_entity),
            ).fetchone()
            return row["raw_table"] if row else None

    # ── metric registry ─────────────────────────────────────────────────

    def register_metric(self, project_id: str, metric_name: str, version: str,
                         definition: dict, enabled: bool = True) -> None:
        with self._lock, self._connect() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO metric_registry "
                "(project_id, metric_name, version, enabled, definition_json, registered_at) "
                "VALUES (?,?,?,?,?,?)",
                (project_id, metric_name, version, int(enabled), json.dumps(definition),
                 datetime.now(timezone.utc).isoformat()),
            )

    def get_metric_registry(self, project_id: str) -> list[dict]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM metric_registry WHERE project_id = ?", (project_id,)
            ).fetchall()
            out = []
            for r in rows:
                d = dict(r)
                d["definition"] = json.loads(d.pop("definition_json"))
                out.append(d)
            return out

    # ── business rules ──────────────────────────────────────────────────

    def upsert_business_rule(self, project_id: str, rule_id: str, version: str,
                              definition: dict, status: str = "approved") -> None:
        with self._lock, self._connect() as conn:
            approved_at = datetime.now(timezone.utc).isoformat() if status == "approved" else None
            conn.execute(
                "INSERT OR REPLACE INTO business_rules "
                "(project_id, rule_id, version, status, definition_json, approved_at) "
                "VALUES (?,?,?,?,?,?)",
                (project_id, rule_id, version, status, json.dumps(definition), approved_at),
            )

    def get_business_rule(self, project_id: str, rule_id: str, version: str) -> Optional[dict]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM business_rules WHERE project_id=? AND rule_id=? AND version=?",
                (project_id, rule_id, version),
            ).fetchone()
            if not row:
                return None
            d = dict(row)
            d["definition"] = json.loads(d.pop("definition_json"))
            return d

    def list_business_rules(self, project_id: str) -> list[dict]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM business_rules WHERE project_id = ?", (project_id,)
            ).fetchall()
            out = []
            for r in rows:
                d = dict(r)
                d["definition"] = json.loads(d.pop("definition_json"))
                out.append(d)
            return out

    # ── job state ────────────────────────────────────────────────────────

    def start_job(self, project_id: str, job_id: str, job_type: str) -> None:
        with self._lock, self._connect() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO job_state "
                "(project_id, job_id, job_type, status, started_at, finished_at, detail_json) "
                "VALUES (?,?,?,?,?,NULL,NULL)",
                (project_id, job_id, job_type, "running", datetime.now(timezone.utc).isoformat()),
            )

    def finish_job(self, project_id: str, job_id: str, status: str, detail: Optional[dict] = None) -> None:
        with self._lock, self._connect() as conn:
            conn.execute(
                "UPDATE job_state SET status=?, finished_at=?, detail_json=? "
                "WHERE project_id=? AND job_id=?",
                (status, datetime.now(timezone.utc).isoformat(),
                 json.dumps(detail or {}), project_id, job_id),
            )

    def get_job(self, project_id: str, job_id: str) -> Optional[dict]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM job_state WHERE project_id=? AND job_id=?",
                (project_id, job_id),
            ).fetchone()
            return dict(row) if row else None
