"""
api/routes/sources.py

Exposes the existing db_project connection layer as HTTP endpoints, so an
analyst -- or the React console -- can register a connection to ANY
database (any SQL dialect db_project supports: postgres, mysql/mariadb,
mssql, sqlite; or MongoDB for NoSQL), reached Direct, via an SSH bastion, or
via a customer WireGuard/OpenVPN tunnel, and/or upload a file
(CSV/XLSX/JSON/Parquet) as a data source instead -- with no external
database required at all for the file-upload path (see
POST /projects/{project_id}/uploads/{filename}/use).

Whichever source is connected or uploaded most recently automatically
becomes the active default /ask and /calculated-report use (db_project.active) --
no environment variable to edit, no restart required. Use
GET/POST/DELETE /api/v1/active to inspect or change that at any time.
"""
from typing import Optional

from fastapi import APIRouter, HTTPException, UploadFile, File

from api.schemas.sources import (
    SQLSourceIn,
    NoSQLSourceIn,
    QueryIn,
    NoSQLFetchIn,
)
from db_project import active as db_active
from db_project.manager import ProjectManager
from graph_rag import report_cache

router = APIRouter()
_pm = ProjectManager()


def _tunnel_dict(model) -> Optional[dict]:
    return model.model_dump(exclude_none=True) if model else None


def _friendly_db_error(exc: Exception, host: str, port: int, database: str, username: str) -> str:
    """Turn a raw driver/SQLAlchemy error into something the person filling in
    the form can act on (the raw text is appended for support)."""
    raw = str(getattr(exc, "orig", None) or exc)
    low = raw.lower()
    target = f"{host}:{port}" if host else "the database"
    if "no module named" in low or isinstance(exc, ModuleNotFoundError):
        hint = ("The database driver isn't installed on the server "
                "(run `pip install -r requirements.txt`: pymysql for MySQL/MariaDB, psycopg2-binary for PostgreSQL).")
    elif "access denied" in low or "password authentication failed" in low or "(1045" in low or "login failed" in low:
        hint = f"Access denied for user '{username}'. Check the username and password."
    elif "unknown database" in low or "(1049" in low or ("database" in low and "does not exist" in low):
        hint = f"The server at {target} is reachable, but database '{database}' doesn't exist. Check the database name."
    elif "name or service not known" in low or "getaddrinfo" in low or "nodename nor servname" in low or "(2005" in low:
        hint = f"Can't resolve the host '{host}'. Check the host name."
    elif "timed out" in low or "timeout" in low:
        hint = f"Timed out connecting to {target}. Check the host/port and any firewall or VPN."
    elif "connection refused" in low or "can't connect" in low or "could not connect" in low or "(2003" in low:
        hint = (f"Can't connect to {target}. Make sure the database server is running and the host and port are correct "
                f"(MySQL/MariaDB default is 3306, PostgreSQL 5432).")
    elif "ssl" in low:
        hint = "SSL/TLS negotiation failed. Try toggling 'Require SSL/TLS' for this server."
    else:
        hint = "The connection test failed."
    return f"{hint} [{raw.splitlines()[0][:220]}]"


def _verify_sql_connection(project_id: str, body) -> None:
    """Actually connect (SELECT 1) BEFORE registering/activating the source.

    Previously this endpoint only wrote the settings to disk and reported
    "connected" -- so a wrong password / database / port still showed success
    and silently replaced the working active source; the real error only
    surfaced later, on the first question. The candidate is tested under a
    throw-away name so an existing source with the same name is never
    clobbered by a bad edit.
    """
    probe = f"__probe__{body.name}"
    try:
        _pm.add_sql_source(
            project_id, probe, dialect=body.dialect, host=body.host, port=body.port, database=body.database,
            username=body.username, password=body.password, ssl=body.ssl,
            tunnel=_tunnel_dict(body.tunnel), vpn=_tunnel_dict(body.vpn),
        )
        with _pm._open_sql(project_id, probe) as conn:
            conn.query("SELECT 1")
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(
            status_code=400,
            detail=_friendly_db_error(exc, body.host, body.port, body.database, body.username),
        )
    finally:
        try:
            _pm.remove_source(project_id, probe)
        except Exception:
            pass


# ── projects ─────────────────────────────────────────────────────────────

@router.get("/projects")
def list_projects():
    return {"projects": _pm.list_projects()}


@router.post("/projects/{project_id}")
def create_project(project_id: str):
    _pm.create_project(project_id)
    return {"project_id": project_id, "status": "created"}


# ── active project/source -- what /ask and /calculated-report use by default ──

@router.get("/active")
def get_active_source():
    project_id, source_name = db_active.get_active()
    return {"project_id": project_id, "source_name": source_name}


@router.post("/active")
def set_active_source(project_id: str, source_name: str):
    if source_name not in _pm.list_sources(project_id):
        raise HTTPException(
            status_code=404,
            detail=f"Project '{project_id}' has no source '{source_name}'.",
        )
    db_active.set_active(project_id, source_name)
    return {"project_id": project_id, "source_name": source_name, "status": "active"}


@router.delete("/active")
def clear_active_source():
    db_active.clear_active()
    return {"status": "cleared"}


# ── data sources: connect from any SQL / NoSQL database ─────────────────

@router.get("/projects/{project_id}/sources")
def list_sources(project_id: str):
    try:
        names = _pm.list_sources(project_id)
        return {"sources": [_pm.source_info(project_id, n) for n in names]}
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail=f"Unknown project '{project_id}'")


@router.post("/projects/{project_id}/sources/sql")
def add_sql_source(project_id: str, body: SQLSourceIn):
    """Register a connection to any SQL database: postgres, mysql,
    mariadb, mssql, or sqlite -- Direct, SSH-tunnel, or customer VPN.
    Becomes the active default source immediately -- but only after the
    connection has been verified (bad credentials/host are rejected with a
    400 that says what to fix)."""
    _verify_sql_connection(project_id, body)
    _pm.add_sql_source(
        project_id,
        body.name,
        dialect=body.dialect,
        host=body.host,
        port=body.port,
        database=body.database,
        username=body.username,
        password=body.password,
        ssl=body.ssl,
        tunnel=_tunnel_dict(body.tunnel),
        vpn=_tunnel_dict(body.vpn),
    )
    report_cache.invalidate(project_id, body.name)
    db_active.set_active(project_id, body.name)
    return {"project_id": project_id, "source": body.name, "status": "connected", "active": True}


@router.post("/projects/{project_id}/sources/nosql")
def add_nosql_source(project_id: str, body: NoSQLSourceIn):
    """Register a connection to a NoSQL database (MongoDB), verified first."""
    probe = f"__probe__{body.name}"
    try:
        _pm.add_nosql_source(
            project_id, probe, engine=body.engine, host=body.host, port=body.port, database=body.database,
            username=body.username, password=body.password,
            tunnel=_tunnel_dict(body.tunnel), vpn=_tunnel_dict(body.vpn),
        )
        with _pm._open_nosql(project_id, probe):
            pass
    except Exception as exc:
        raise HTTPException(
            status_code=400,
            detail=_friendly_db_error(exc, body.host, body.port, body.database, body.username or ""),
        )
    finally:
        try:
            _pm.remove_source(project_id, probe)
        except Exception:
            pass
    _pm.add_nosql_source(
        project_id,
        body.name,
        engine=body.engine,
        host=body.host,
        port=body.port,
        database=body.database,
        username=body.username,
        password=body.password,
        tunnel=_tunnel_dict(body.tunnel),
        vpn=_tunnel_dict(body.vpn),
    )
    return {"project_id": project_id, "source": body.name, "status": "connected"}


@router.delete("/projects/{project_id}/sources/{source_name}")
def remove_source(project_id: str, source_name: str):
    _pm.remove_source(project_id, source_name)
    report_cache.invalidate(project_id, source_name)
    active_project, active_source = db_active.get_active()
    if active_project == project_id and active_source == source_name:
        db_active.clear_active()
    return {"project_id": project_id, "source": source_name, "status": "removed"}


@router.post("/projects/{project_id}/sources/{source_name}/query")
def query_sql_source(project_id: str, source_name: str, body: QueryIn):
    """Run a read query against a registered SQL source (any dialect)."""
    try:
        df = _pm.query_sql(project_id, source_name, body.sql, params=body.params)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return {"rows": df.to_dict(orient="records")}


@router.post("/projects/{project_id}/sources/{source_name}/fetch")
def fetch_nosql_source(project_id: str, source_name: str, body: NoSQLFetchIn):
    """Fetch a collection from a registered NoSQL source."""
    try:
        df = _pm.fetch_nosql(
            project_id, source_name, body.collection, query=body.query, limit=body.limit
        )
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return {"rows": df.to_dict(orient="records")}


# ── file uploads (CSV/XLSX/JSON/Parquet) as a data source ───────────────

@router.post("/projects/{project_id}/uploads")
async def upload_file(project_id: str, file: UploadFile = File(...)):
    """Saves the raw file only. To make it queryable, call the /use
    endpoint below (self-contained, no external database needed) or
    /promote against a database you've already connected."""
    raw_bytes = await file.read()
    path = _pm.save_upload(project_id, file.filename, raw_bytes)
    return {"project_id": project_id, "filename": file.filename, "path": str(path)}


@router.get("/projects/{project_id}/uploads")
def list_uploads(project_id: str):
    return {"uploads": _pm.list_uploads(project_id)}


@router.post("/projects/{project_id}/uploads/{filename}/use")
def use_upload(
    project_id: str,
    filename: str,
    table_name: Optional[str] = None,
    if_exists: str = "replace",
):
    """
    The one-step, zero-configuration path: turns an uploaded file straight
    into a real, queryable table in a project-local SQLite database
    (created automatically the first time this is called -- no external
    database connection required), and makes it the active default source
    /ask and /calculated-report use immediately.
    """
    source_name = _pm.ensure_local_sql_source(project_id)
    try:
        rows = _pm.upload_to_database(
            project_id, filename, target_source=source_name,
            table_name=table_name, if_exists=if_exists,
        )
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    report_cache.invalidate(project_id, source_name)
    db_active.set_active(project_id, source_name)
    return {
        "project_id": project_id,
        "source": source_name,
        "table": table_name or filename.rsplit(".", 1)[0],
        "rows_written": rows,
        "status": "connected",
        "active": True,
    }


@router.post("/projects/{project_id}/uploads/{filename}/promote")
def upload_to_database(
    project_id: str,
    filename: str,
    target_source: str,
    table_name: Optional[str] = None,
    if_exists: str = "replace",
):
    """Convert an uploaded file into a real table in a database connection
    you've already registered (use /use above if you don't have one)."""
    try:
        rows = _pm.upload_to_database(
            project_id, filename, target_source=target_source,
            table_name=table_name, if_exists=if_exists,
        )
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    report_cache.invalidate(project_id, target_source)
    db_active.set_active(project_id, target_source)
    return {"rows_written": rows, "status": "connected", "active": True}
