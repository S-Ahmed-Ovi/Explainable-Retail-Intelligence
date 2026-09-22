// Types mirroring the FastAPI /api/v1/projects/... database-connection
// endpoints (api/routes/sources.py, api/schemas/sources.py).

export type SourceKind = 'sql' | 'nosql' | 'file'
export type ConnectionMode = 'direct' | 'ssh_tunnel' | 'vpn'

export interface SourceInfo {
  name: string
  kind: SourceKind
  connection_mode: ConnectionMode
  host?: string | null
  port?: number | null
  database?: string | null
  dialect?: string | null // sql only
  engine?: string | null // nosql only
  ssh_host?: string | null
  vpn_type?: string | null
}

export type SqlDialect = 'postgres' | 'mysql' | 'mariadb' | 'mssql' | 'sqlite'

export interface SSHTunnelInput {
  ssh_host: string
  ssh_username: string
  ssh_port?: number
  ssh_password?: string
  ssh_pkey_path?: string
}

export interface VPNInput {
  vpn_type: 'wireguard' | 'openvpn'
  config_path: string
}

export interface SqlSourceInput {
  name: string
  dialect: SqlDialect
  host: string
  port: number
  database: string
  username?: string
  password?: string
  ssl?: boolean
  tunnel?: SSHTunnelInput
  vpn?: VPNInput
}

export interface NoSqlSourceInput {
  name: string
  engine?: string
  host: string
  port?: number
  database: string
  username?: string
  password?: string
  tunnel?: SSHTunnelInput
  vpn?: VPNInput
}
