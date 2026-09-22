"""
graph_rag/schema/discovery.py

"Schema Discovery reuses db_project's existing table/schema discovery
endpoints" (Architecture Doc Sec. 8). This module never opens a raw
connection or writes SQL to enumerate tables itself — it calls into
db_project.ProjectManager, exactly the way the ingestion pipeline does
(Sec. 2 table row: "/sources, /query, /fetch, /uploads REST API").
"""
from __future__ import annotations

from typing import Any

from db_project.manager import ProjectManager
from graph_rag.schema.safe_identifier import assert_safe_identifier


def discover_schema(pm: ProjectManager, project_id: str, source_name: str) -> dict[str, Any]:
    """Returns {table_name: [column_name, ...]} for a registered SQL source,
    by opening it through ProjectManager (which handles Direct/SSH/VPN
    connection lifecycle transparently) and inspecting it exactly once."""
    result: dict[str, list[str]] = {}
    with pm._open_sql(project_id, source_name) as conn:  # noqa: SLF001 -- documented internal, same helper add_sql_source's callers rely on
        table_names = conn.get_table_names()
        for table in table_names:
            assert_safe_identifier(table, "table")
            sample = conn.query(f"SELECT * FROM {table} LIMIT 1")
            result[table] = list(sample.columns)
    return result
