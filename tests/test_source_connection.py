"""
Settings -> "Connect database" regressions.

  * a connection is VERIFIED before it is registered / made active (bad
    credentials used to be reported as "connected" and silently replaced the
    working active source);
  * the response says what to fix (friendly message), and never leaves a probe
    source behind;
  * the browser (Vite default port 5173) is allowed by CORS.
"""
import sqlite3

import pytest
from fastapi.testclient import TestClient

from db_project import active as db_active
from db_project import config as db_config
from db_project.connectors.sql import SQLConnector


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(db_config, "PROJECTS_ROOT", tmp_path / "projects")
    monkeypatch.setattr(db_active, "_ACTIVE_FILE", tmp_path / "projects" / ".active.json")
    from api.main import app
    from api.routes import sources
    sources._pm._cache.clear()
    return TestClient(app)


def _sqlite_file(tmp_path):
    path = tmp_path / "shop.db"
    con = sqlite3.connect(path)
    con.execute("create table sales (id integer)")
    con.commit()
    con.close()
    return str(path)


def _body(name, **kw):
    base = dict(name=name, dialect="sqlite", host="", port=0, database="", username="", password="", ssl=False)
    base.update(kw)
    return base


def test_good_connection_is_registered_and_activated(client, tmp_path):
    client.post("/api/v1/projects/p1")
    r = client.post("/api/v1/projects/p1/sources/sql", json=_body("shop", database=_sqlite_file(tmp_path)))
    assert r.status_code == 200 and r.json()["status"] == "connected"
    assert client.get("/api/v1/active").json() == {"project_id": "p1", "source_name": "shop"}
    names = [s["name"] for s in client.get("/api/v1/projects/p1/sources").json()["sources"]]
    assert names == ["shop"]                              # no leftover probe source


def test_bad_connection_is_rejected_and_does_not_replace_the_active_source(client, tmp_path):
    client.post("/api/v1/projects/p1")
    client.post("/api/v1/projects/p1/sources/sql", json=_body("shop", database=_sqlite_file(tmp_path)))

    bad = client.post(
        "/api/v1/projects/p1/sources/sql",
        json=_body("broken", dialect="mysql", host="127.0.0.1", port=1, database="x", username="u", ssl=False),
    )
    assert bad.status_code == 400
    assert "Can't connect to 127.0.0.1:1" in bad.json()["detail"]

    # the working source is still the active one, and nothing half-registered
    assert client.get("/api/v1/active").json()["source_name"] == "shop"
    names = [s["name"] for s in client.get("/api/v1/projects/p1/sources").json()["sources"]]
    assert names == ["shop"]


def test_cors_allows_vite_default_port(client):
    r = client.options(
        "/api/v1/projects", headers={"Origin": "http://localhost:5173", "Access-Control-Request-Method": "GET"},
    )
    assert r.headers.get("access-control-allow-origin") == "http://localhost:5173"


def test_ssl_retry_surfaces_the_real_error_not_the_ssl_one(monkeypatch):
    """SSL required -> retry without SSL -> wrong password: the user must see
    'access denied', not the stale 'SSL is required' error."""
    calls = []

    def fake_connect_with(self, ssl_enabled):
        from sqlalchemy.exc import OperationalError
        calls.append(ssl_enabled)
        if ssl_enabled:
            raise OperationalError("x", {}, Exception("SSL is required but the server doesn't support it"))
        raise OperationalError("x", {}, Exception("Access denied for user 'app'"))

    monkeypatch.setattr(SQLConnector, "_connect_with", fake_connect_with)
    conn = SQLConnector(dialect="mysql", host="h", port=3306, database="d", ssl=True)
    with pytest.raises(Exception) as err:
        conn.connect()
    assert calls == [True, False]
    assert "access denied" in str(err.value).lower()
