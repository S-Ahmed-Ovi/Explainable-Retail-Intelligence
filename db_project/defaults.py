"""
db_project/defaults.py

Resolves which registered project/source the API should treat as "the"
data source for a given request, so connecting a database or uploading a
file through the Settings UI (or the API) works immediately -- no manual
.env editing or process restart required.

Resolution order:
  1. Explicit project_id/source_name passed by the caller (e.g. query params).
  2. The persisted "active" project/source (db_project.active) -- set
     automatically whenever a source is registered or a file is promoted to
     a database table, and updatable at any time via POST /api/v1/active.
  3. GRAPH_RAG_DEFAULT_PROJECT / GRAPH_RAG_DEFAULT_SQL_SOURCE env vars, kept
     only as an optional deployment-level pin for advanced/CI setups.
  4. Auto-detect: if exactly one SQL source is registered across all
     projects, use it automatically.

If none of these resolve to a single, unambiguous project/source, both
values are returned as None and callers should surface a clear
"connect a database" message rather than guessing.
"""
from __future__ import annotations

import os
from typing import Optional

from . import active as _active
from .manager import ProjectManager


def resolve_default_source(
    project_id: Optional[str] = None,
    source_name: Optional[str] = None,
    pm: Optional[ProjectManager] = None,
) -> tuple[Optional[str], Optional[str]]:
    if project_id and source_name:
        return project_id, source_name

    if not project_id and not source_name:
        active_project, active_source = _active.get_active()
        if active_project and active_source:
            return active_project, active_source

    project_id = project_id or os.getenv("GRAPH_RAG_DEFAULT_PROJECT")
    source_name = source_name or os.getenv("GRAPH_RAG_DEFAULT_SQL_SOURCE")
    if project_id and source_name:
        return project_id, source_name

    pm = pm or ProjectManager()
    sql_sources: list[tuple[str, str]] = []
    for pid in pm.list_projects():
        if project_id and pid != project_id:
            continue
        try:
            cfg = pm.config(pid)
        except FileNotFoundError:
            continue
        for name, src in cfg.sources.items():
            if src.kind == "sql":
                sql_sources.append((pid, name))

    if project_id and not source_name:
        matches = [s for s in sql_sources if s[0] == project_id]
        if len(matches) == 1:
            return matches[0]
        return project_id, None

    if len(sql_sources) == 1:
        return sql_sources[0]

    return project_id, source_name
