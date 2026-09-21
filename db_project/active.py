"""
db_project/active.py

Persists which project/source is "active" -- the one /ask and
/calculated-report use when a request doesn't say otherwise -- to a small
JSON file on disk, so connecting a database or uploading a file through the
Settings UI (or the API) takes effect immediately. No environment variable
edit or process restart is ever required for normal use; env vars remain
available purely as an optional deployment-level override (see
db_project.defaults.resolve_default_source).
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Optional

from .config import PROJECTS_ROOT

_ACTIVE_FILE = PROJECTS_ROOT / ".active.json"


def get_active() -> tuple[Optional[str], Optional[str]]:
    """Returns the persisted (project_id, source_name), or (None, None)."""
    if not _ACTIVE_FILE.exists():
        return None, None
    try:
        data = json.loads(_ACTIVE_FILE.read_text())
        return data.get("project_id"), data.get("source_name")
    except Exception:
        return None, None


def set_active(project_id: str, source_name: str) -> None:
    """Marks a project/source as the active default. Called automatically
    whenever a new source is connected or a file is promoted to a database
    table, and can also be set explicitly (e.g. a "Switch project" action
    in the UI, or POST /api/v1/active)."""
    _ACTIVE_FILE.parent.mkdir(parents=True, exist_ok=True)
    _ACTIVE_FILE.write_text(json.dumps({"project_id": project_id, "source_name": source_name}, indent=2))


def clear_active() -> None:
    if _ACTIVE_FILE.exists():
        _ACTIVE_FILE.unlink()
