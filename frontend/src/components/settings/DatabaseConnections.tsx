import { useEffect, useState, type FormEvent } from 'react'
import {
  Database,
  Plus,
  Trash2,
  Upload,
  Loader2,
  CheckCircle2,
  Server,
  ShieldCheck,
  FileUp,
  RefreshCw,
} from 'lucide-react'
import Section from '../common/Section'
import Badge from '../common/Badge'
import type { ApiError } from '../../types/api'
import type { SourceInfo, SqlDialect } from '../../types/sources'
import {
  createProject,
  listSources,
  addSqlSource,
  addNoSqlSource,
  removeSource,
  uploadFile,
  useUpload,
  listUploads,
} from '../../services/sources'

const SQL_DIALECTS: { value: SqlDialect; label: string }[] = [
  { value: 'postgres', label: 'PostgreSQL' },
  { value: 'mysql', label: 'MySQL' },
  { value: 'mariadb', label: 'MariaDB' },
  { value: 'mssql', label: 'SQL Server' },
  { value: 'sqlite', label: 'SQLite' },
]

const DEFAULT_PORTS: Record<SqlDialect, number> = {
  postgres: 5432,
  mysql: 3306,
  mariadb: 3306,
  mssql: 1433,
  sqlite: 0,
}

type ConnectionMethod = 'direct' | 'ssh_tunnel' | 'vpn'
type SourceType = 'sql' | 'nosql' | 'file'

const PROJECT_STORAGE_KEY = 'eri.dataSources.projectId'

function inputClass(disabled = false) {
  return `w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-800 placeholder:text-slate-400 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand-400 ${
    disabled ? 'cursor-not-allowed bg-slate-50 text-slate-400' : ''
  }`
}

function labelClass() {
  return 'mb-1 block text-xs font-medium text-slate-600'
}

function sourceModeBadge(source: SourceInfo) {
  if (source.connection_mode === 'ssh_tunnel') return <Badge tone="info">SSH Tunnel</Badge>
  if (source.connection_mode === 'vpn') return <Badge tone="info">VPN</Badge>
  return <Badge tone="neutral">Direct</Badge>
}

export default function DatabaseConnections() {
  const [projectId, setProjectId] = useState(
    () => localStorage.getItem(PROJECT_STORAGE_KEY) || '',
  )
  const [projectReady, setProjectReady] = useState(false)
  const [sources, setSources] = useState<SourceInfo[]>([])
  const [uploads, setUploads] = useState<string[]>([])
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<ApiError | null>(null)
  const [notice, setNotice] = useState<string | null>(null)

  const [sourceType, setSourceType] = useState<SourceType>('sql')
  const [connectionMethod, setConnectionMethod] = useState<ConnectionMethod>('direct')
  const [submitting, setSubmitting] = useState(false)

  // SQL form fields
  const [dialect, setDialect] = useState<SqlDialect>('postgres')
  const [name, setName] = useState('')
  const [host, setHost] = useState('')
  const [port, setPort] = useState<number | ''>(DEFAULT_PORTS.postgres)
  const [database, setDatabase] = useState('')
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [requireSsl, setRequireSsl] = useState(true)

  // Tunnel / VPN fields
  const [sshHost, setSshHost] = useState('')
  const [sshUsername, setSshUsername] = useState('')
  const [sshPkeyPath, setSshPkeyPath] = useState('')
  const [vpnType, setVpnType] = useState<'wireguard' | 'openvpn'>('wireguard')
  const [vpnConfigPath, setVpnConfigPath] = useState('')

  // File upload
  const [uploadFileObj, setUploadFileObj] = useState<File | null>(null)

  const loadSources = async (id: string) => {
    setLoading(true)
    setError(null)
    try {
      const [srcs, files] = await Promise.all([listSources(id), listUploads(id)])
      setSources(srcs)
      setUploads(files)
    } catch (err) {
      setError(err as ApiError)
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    if (projectId) setProjectReady(true)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  useEffect(() => {
    if (projectReady && projectId) loadSources(projectId)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [projectReady])

  const handleUseProject = async (e: FormEvent) => {
    e.preventDefault()
    const id = projectId.trim()
    if (!id) return
    setLoading(true)
    setError(null)
    setNotice(null)
    try {
      await createProject(id)
      localStorage.setItem(PROJECT_STORAGE_KEY, id)
      setProjectReady(true)
      await loadSources(id)
    } catch (err) {
      setError(err as ApiError)
    } finally {
      setLoading(false)
    }
  }

  const resetSourceForm = () => {
    setName('')
    setHost('')
    setPort(DEFAULT_PORTS[dialect])
    setDatabase('')
    setUsername('')
    setPassword('')
    setSshHost('')
    setSshUsername('')
    setSshPkeyPath('')
    setVpnConfigPath('')
    setConnectionMethod('direct')
    setRequireSsl(true)
  }

  const handleAddSource = async (e: FormEvent) => {
    e.preventDefault()
    if (!projectId) return
    setSubmitting(true)
    setError(null)
    setNotice(null)

    const tunnel =
      connectionMethod === 'ssh_tunnel'
        ? { ssh_host: sshHost, ssh_username: sshUsername, ssh_pkey_path: sshPkeyPath || undefined }
        : undefined
    const vpn =
      connectionMethod === 'vpn' ? { vpn_type: vpnType, config_path: vpnConfigPath } : undefined

    try {
      if (sourceType === 'sql') {
        await addSqlSource(projectId, {
          name,
          dialect,
          host: dialect === 'sqlite' ? '' : host,
          port: dialect === 'sqlite' ? 0 : Number(port),
          database,
          username,
          password,
          ssl: dialect === 'sqlite' ? false : requireSsl,
          tunnel,
          vpn,
        })
      } else {
        await addNoSqlSource(projectId, {
          name,
          engine: 'mongodb',
          host,
          port: Number(port) || 27017,
          database,
          username: username || undefined,
          password: password || undefined,
          tunnel,
          vpn,
        })
      }
      setNotice(`Connected "${name}" — set as the active data source.`)
      resetSourceForm()
      await loadSources(projectId)
    } catch (err) {
      setError(err as ApiError)
    } finally {
      setSubmitting(false)
    }
  }

  const handleRemove = async (sourceName: string) => {
    if (!projectId) return
    setError(null)
    try {
      await removeSource(projectId, sourceName)
      await loadSources(projectId)
    } catch (err) {
      setError(err as ApiError)
    }
  }

  const handleUpload = async (e: FormEvent) => {
    e.preventDefault()
    if (!projectId || !uploadFileObj) return
    setSubmitting(true)
    setError(null)
    setNotice(null)
    try {
      await uploadFile(projectId, uploadFileObj)
      // Immediately turn it into a real, queryable table and make it the
      // active source -- no external database needed, nothing else to
      // configure.
      const result = await useUpload(projectId, uploadFileObj.name)
      setNotice(
        `"${uploadFileObj.name}" is connected and active — ${result.rows_written} rows loaded into "${result.table}".`,
      )
      setUploadFileObj(null)
      await loadSources(projectId)
    } catch (err) {
      setError(err as ApiError)
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <Section
      title="Data Sources"
      subtitle="Connect any SQL or NoSQL database, or upload a file, for the analyst to query."
      icon={<Database size={18} />}
      right={
        projectReady && (
          <button
            onClick={() => loadSources(projectId)}
            disabled={loading}
            className="flex items-center gap-1.5 rounded-lg border border-slate-200 px-3 py-1.5 text-xs font-medium text-slate-600 hover:bg-slate-50 disabled:opacity-50"
          >
            <RefreshCw size={13} className={loading ? 'animate-spin' : ''} /> Refresh
          </button>
        )
      }
    >
      {/* Project selector */}
      {!projectReady && (
        <form onSubmit={handleUseProject} className="flex flex-col gap-3 sm:flex-row sm:items-end">
          <div className="flex-1">
            <label className={labelClass()}>Project ID</label>
            <input
              className={inputClass()}
              placeholder="e.g. acme-retail"
              value={projectId}
              onChange={(e) => setProjectId(e.target.value)}
              required
            />
            <p className="mt-1 text-xs text-slate-400">
              A project groups the database connections for one customer/tenant.
            </p>
          </div>
          <button
            type="submit"
            disabled={loading || !projectId.trim()}
            className="flex min-h-[40px] items-center justify-center gap-2 rounded-lg bg-brand-600 px-4 py-2 text-sm font-semibold text-white hover:bg-brand-700 disabled:opacity-50"
          >
            {loading ? <Loader2 size={15} className="animate-spin" /> : <CheckCircle2 size={15} />}
            Use project
          </button>
        </form>
      )}

      {projectReady && (
        <div className="space-y-6">
          <div className="flex flex-wrap items-center gap-2 border-b border-slate-100 pb-4">
            <span className="text-xs font-medium text-slate-500">Project</span>
            <Badge tone="info">{projectId}</Badge>
            <button
              onClick={() => {
                setProjectReady(false)
                setSources([])
                setUploads([])
              }}
              className="ml-auto text-xs font-medium text-slate-400 hover:text-slate-600"
            >
              Switch project
            </button>
          </div>

          {error && (
            <div className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700">
              {error.message}
            </div>
          )}
          {notice && (
            <div className="rounded-lg border border-emerald-200 bg-emerald-50 px-3 py-2 text-sm text-emerald-700">
              {notice}
            </div>
          )}

          {/* Connected sources */}
          <div>
            <h3 className="mb-2 text-sm font-semibold text-slate-800">Connected sources</h3>
            {sources.length === 0 && uploads.length === 0 && (
              <p className="rounded-lg border border-dashed border-slate-200 px-3 py-4 text-center text-sm text-slate-400">
                No databases connected yet. Add one below.
              </p>
            )}
            <ul className="space-y-2">
              {sources.map((s) => (
                <li
                  key={s.name}
                  className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-slate-200 px-3 py-2.5"
                >
                  <div className="flex items-center gap-2.5">
                    <Server size={16} className="text-slate-400" />
                    <div>
                      <p className="text-sm font-medium text-slate-800">{s.name}</p>
                      <p className="text-xs text-slate-500">
                        {s.kind === 'sql' ? s.dialect : s.engine} · {s.database}
                        {s.host ? ` @ ${s.host}${s.port ? `:${s.port}` : ''}` : ''}
                      </p>
                    </div>
                  </div>
                  <div className="flex items-center gap-2">
                    {sourceModeBadge(s)}
                    <button
                      onClick={() => handleRemove(s.name)}
                      aria-label={`Remove ${s.name}`}
                      className="rounded-lg p-1.5 text-slate-400 hover:bg-red-50 hover:text-red-600"
                    >
                      <Trash2 size={15} />
                    </button>
                  </div>
                </li>
              ))}
              {uploads.map((f) => (
                <li
                  key={f}
                  className="flex items-center gap-2.5 rounded-lg border border-slate-200 px-3 py-2.5"
                >
                  <FileUp size={16} className="text-slate-400" />
                  <p className="text-sm font-medium text-slate-800">{f}</p>
                  <Badge tone="neutral">Uploaded file</Badge>
                </li>
              ))}
            </ul>
          </div>

          {/* Add a source */}
          <div className="rounded-xl border border-slate-200 p-4">
            <h3 className="mb-3 text-sm font-semibold text-slate-800">Connect a new source</h3>

            <div className="mb-4 flex gap-2">
              {(['sql', 'nosql', 'file'] as SourceType[]).map((t) => (
                <button
                  key={t}
                  onClick={() => setSourceType(t)}
                  className={`rounded-full px-3.5 py-1.5 text-xs font-medium transition-colors ${
                    sourceType === t
                      ? 'bg-brand-600 text-white'
                      : 'border border-slate-200 text-slate-600 hover:bg-slate-50'
                  }`}
                >
                  {t === 'sql' ? 'SQL database' : t === 'nosql' ? 'NoSQL database' : 'Upload a file'}
                </button>
              ))}
            </div>

            {sourceType === 'file' ? (
              <form onSubmit={handleUpload} className="flex flex-col gap-3 sm:flex-row sm:items-end">
                <div className="flex-1">
                  <label className={labelClass()}>CSV, XLSX, JSON, or Parquet file</label>
                  <input
                    type="file"
                    accept=".csv,.xlsx,.json,.parquet"
                    onChange={(e) => setUploadFileObj(e.target.files?.[0] || null)}
                    className="block w-full text-sm text-slate-600 file:mr-3 file:rounded-lg file:border-0 file:bg-brand-50 file:px-3 file:py-2 file:text-sm file:font-medium file:text-brand-700 hover:file:bg-brand-100"
                  />
                </div>
                <button
                  type="submit"
                  disabled={submitting || !uploadFileObj}
                  className="flex min-h-[40px] items-center justify-center gap-2 rounded-lg bg-brand-600 px-4 py-2 text-sm font-semibold text-white hover:bg-brand-700 disabled:opacity-50"
                >
                  {submitting ? <Loader2 size={15} className="animate-spin" /> : <Upload size={15} />}
                  Upload
                </button>
              </form>
            ) : (
              <form onSubmit={handleAddSource} className="space-y-4">
                <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                  <div>
                    <label className={labelClass()}>Connection name</label>
                    <input
                      className={inputClass()}
                      placeholder="e.g. warehouse"
                      value={name}
                      onChange={(e) => setName(e.target.value)}
                      required
                    />
                  </div>

                  {sourceType === 'sql' && (
                    <div>
                      <label className={labelClass()}>Database type</label>
                      <select
                        className={inputClass()}
                        value={dialect}
                        onChange={(e) => {
                          const d = e.target.value as SqlDialect
                          setDialect(d)
                          setPort(DEFAULT_PORTS[d])
                        }}
                      >
                        {SQL_DIALECTS.map((d) => (
                          <option key={d.value} value={d.value}>
                            {d.label}
                          </option>
                        ))}
                      </select>
                    </div>
                  )}

                  {!(sourceType === 'sql' && dialect === 'sqlite') && (
                    <>
                      <div>
                        <label className={labelClass()}>Host</label>
                        <input
                          className={inputClass()}
                          placeholder="db.example.com or 10.0.4.12"
                          value={host}
                          onChange={(e) => setHost(e.target.value)}
                          required
                        />
                      </div>
                      <div>
                        <label className={labelClass()}>Port</label>
                        <input
                          type="number"
                          className={inputClass()}
                          value={port}
                          onChange={(e) => setPort(e.target.value === '' ? '' : Number(e.target.value))}
                          required
                        />
                      </div>
                    </>
                  )}

                  <div>
                    <label className={labelClass()}>
                      {sourceType === 'sql' && dialect === 'sqlite' ? 'File path' : 'Database name'}
                    </label>
                    <input
                      className={inputClass()}
                      placeholder={
                        sourceType === 'sql' && dialect === 'sqlite' ? '/path/to/database.db' : 'database'
                      }
                      value={database}
                      onChange={(e) => setDatabase(e.target.value)}
                      required
                    />
                  </div>

                  {!(sourceType === 'sql' && dialect === 'sqlite') && (
                    <>
                      <div>
                        <label className={labelClass()}>Username</label>
                        <input
                          className={inputClass()}
                          value={username}
                          onChange={(e) => setUsername(e.target.value)}
                        />
                      </div>
                      <div>
                        <label className={labelClass()}>Password</label>
                        <input
                          type="password"
                          className={inputClass()}
                          value={password}
                          onChange={(e) => setPassword(e.target.value)}
                        />
                      </div>
                    </>
                  )}
                </div>

                {/* Connection method */}
                {!(sourceType === 'sql' && dialect === 'sqlite') && (
                  <div>
                    <label className="mb-2 flex items-center gap-2 text-xs font-medium text-slate-600">
                      <input
                        type="checkbox"
                        checked={requireSsl}
                        onChange={(e) => setRequireSsl(e.target.checked)}
                        className="h-3.5 w-3.5 rounded border-slate-300 text-brand-600 focus:ring-brand-400"
                      />
                      Require SSL/TLS
                    </label>
                    <p className="mb-3 text-xs text-slate-400">
                      If the server doesn't support the setting you pick here, the connection
                      automatically retries once with the opposite setting — you don't need to
                      know in advance.
                    </p>
                    <label className={labelClass()}>How is this database reached?</label>
                    <div className="flex flex-wrap gap-2">
                      {(
                        [
                          { key: 'direct', label: 'Direct' },
                          { key: 'ssh_tunnel', label: 'SSH bastion' },
                          { key: 'vpn', label: 'Customer VPN' },
                        ] as { key: ConnectionMethod; label: string }[]
                      ).map((m) => (
                        <button
                          type="button"
                          key={m.key}
                          onClick={() => setConnectionMethod(m.key)}
                          className={`flex items-center gap-1.5 rounded-full px-3.5 py-1.5 text-xs font-medium transition-colors ${
                            connectionMethod === m.key
                              ? 'bg-slate-900 text-white'
                              : 'border border-slate-200 text-slate-600 hover:bg-slate-50'
                          }`}
                        >
                          <ShieldCheck size={12} /> {m.label}
                        </button>
                      ))}
                    </div>

                    {connectionMethod === 'ssh_tunnel' && (
                      <div className="mt-3 grid grid-cols-1 gap-3 rounded-lg bg-slate-50 p-3 sm:grid-cols-3">
                        <div>
                          <label className={labelClass()}>Bastion host</label>
                          <input
                            className={inputClass()}
                            value={sshHost}
                            onChange={(e) => setSshHost(e.target.value)}
                            required
                          />
                        </div>
                        <div>
                          <label className={labelClass()}>SSH username</label>
                          <input
                            className={inputClass()}
                            value={sshUsername}
                            onChange={(e) => setSshUsername(e.target.value)}
                            required
                          />
                        </div>
                        <div>
                          <label className={labelClass()}>Private key path</label>
                          <input
                            className={inputClass()}
                            placeholder="/secrets/id_rsa"
                            value={sshPkeyPath}
                            onChange={(e) => setSshPkeyPath(e.target.value)}
                          />
                        </div>
                      </div>
                    )}

                    {connectionMethod === 'vpn' && (
                      <div className="mt-3 grid grid-cols-1 gap-3 rounded-lg bg-slate-50 p-3 sm:grid-cols-2">
                        <div>
                          <label className={labelClass()}>VPN type</label>
                          <select
                            className={inputClass()}
                            value={vpnType}
                            onChange={(e) => setVpnType(e.target.value as 'wireguard' | 'openvpn')}
                          >
                            <option value="wireguard">WireGuard</option>
                            <option value="openvpn">OpenVPN</option>
                          </select>
                        </div>
                        <div>
                          <label className={labelClass()}>Config file path</label>
                          <input
                            className={inputClass()}
                            placeholder="/secrets/customer.conf"
                            value={vpnConfigPath}
                            onChange={(e) => setVpnConfigPath(e.target.value)}
                            required
                          />
                        </div>
                      </div>
                    )}
                  </div>
                )}

                <button
                  type="submit"
                  disabled={submitting}
                  className="flex min-h-[40px] items-center justify-center gap-2 rounded-lg bg-brand-600 px-4 py-2 text-sm font-semibold text-white hover:bg-brand-700 disabled:opacity-50"
                >
                  {submitting ? <Loader2 size={15} className="animate-spin" /> : <Plus size={15} />}
                  Connect database
                </button>
              </form>
            )}
          </div>
        </div>
      )}
    </Section>
  )
}
