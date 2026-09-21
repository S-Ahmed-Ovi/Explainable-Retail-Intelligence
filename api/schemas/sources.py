from typing import Optional

from pydantic import BaseModel


class SSHTunnelIn(BaseModel):
    ssh_host: str
    ssh_username: str
    ssh_port: int = 22
    ssh_password: Optional[str] = None
    ssh_pkey_path: Optional[str] = None
    ssh_pkey_passphrase: Optional[str] = None


class VPNIn(BaseModel):
    vpn_type: str = "wireguard"  # "wireguard" | "openvpn"
    config_path: str
    auth_user_pass_path: Optional[str] = None


class SQLSourceIn(BaseModel):
    """Connect to ANY SQL database db_project supports: postgres, mysql,
    mariadb, mssql, sqlite -- Direct, or via SSH tunnel / customer VPN."""
    name: str
    dialect: str  # "postgres" | "mysql" | "mariadb" | "mssql" | "sqlite"
    host: str
    port: int
    database: str
    username: str = ""
    password: str = ""
    ssl: bool = True
    tunnel: Optional[SSHTunnelIn] = None
    vpn: Optional[VPNIn] = None


class NoSQLSourceIn(BaseModel):
    """Connect to a NoSQL database (currently MongoDB), same Direct /
    SSH-tunnel / customer-VPN choice as SQL sources."""
    name: str
    engine: str = "mongodb"
    host: str
    port: int = 27017
    database: str
    username: Optional[str] = None
    password: Optional[str] = None
    tunnel: Optional[SSHTunnelIn] = None
    vpn: Optional[VPNIn] = None


class QueryIn(BaseModel):
    sql: str
    params: Optional[dict] = None


class NoSQLFetchIn(BaseModel):
    collection: str
    query: Optional[dict] = None
    limit: int = 0
