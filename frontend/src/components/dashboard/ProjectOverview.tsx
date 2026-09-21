import { useEffect, useState, type ReactNode } from 'react'
import {
  Sparkles,
  BarChart3,
  Library,
  Calculator,
  Table2,
  ShieldCheck,
  Store,
  Boxes,
  Database,
  PackageX,
  Percent,
  DollarSign,
  Loader2,
  ArrowRight,
} from 'lucide-react'
import Logo from '../common/Logo'
import { branding } from '../../config/branding'
import { fetchSystemHealth, type SystemHealthReport } from '../../services/api'
import { getCalculatedReport } from '../../services/calculatedReport'
import type { CalculatedReportRow } from '../../types/api'
import type { SectionKey } from '../layout/Sidebar'
import { formatCurrency } from '../../utils/format'

interface ProjectOverviewProps {
  onNavigate: (key: SectionKey) => void
}

interface ReportStats {
  stores: number
  skus: number
  totalRows: number
  oosCount: number
  oosRate: number | null
  avgOsa: number | null
  totalLostValue: number | null
}

function computeStats(rows: CalculatedReportRow[], storeCount: number, skuCount: number): ReportStats {
  const totalRows = rows.length
  const oosCount = rows.filter((r) => r.is_oos).length
  const osaValues = rows.map((r) => r.osa_percent).filter((v): v is number => v !== null && v !== undefined)
  const lostValues = rows.map((r) => r.lost_sales_value).filter((v): v is number => v !== null && v !== undefined)
  return {
    stores: storeCount,
    skus: skuCount,
    totalRows,
    oosCount,
    oosRate: totalRows > 0 ? (oosCount / totalRows) * 100 : null,
    avgOsa: osaValues.length > 0 ? (osaValues.reduce((a, b) => a + b, 0) / osaValues.length) * 100 : null,
    totalLostValue: lostValues.length > 0 ? lostValues.reduce((a, b) => a + b, 0) : null,
  }
}

const QUICK_LINKS: { key: SectionKey; label: string; description: string; icon: typeof Sparkles }[] = [
  { key: 'analyst', label: 'AI Analyst', description: 'Ask a business question in plain English', icon: Sparkles },
  { key: 'analysis', label: 'Analysis', description: 'Root cause, validation and audit detail', icon: BarChart3 },
  { key: 'evidence', label: 'Evidence', description: 'SQL, graph and vector evidence explorer', icon: Library },
  { key: 'calculations', label: 'Calculations', description: 'Step-by-step calculation trace', icon: Calculator },
  {
    key: 'calculated-report',
    label: 'Calculated Report',
    description: 'Every store x SKU x period the engine has scored',
    icon: Table2,
  },
  { key: 'validation', label: 'Validation', description: 'Automated integrity checks', icon: ShieldCheck },
]

function HealthPill({ ok, loading, label }: { ok: boolean | undefined; loading: boolean; label: string }) {
  return (
    <span className="inline-flex items-center gap-1.5 rounded-full border border-white/20 bg-white/10 px-3 py-1.5 text-xs font-medium text-white">
      <span
        className={`h-1.5 w-1.5 shrink-0 rounded-full ${
          loading ? 'bg-white/40' : ok ? 'bg-emerald-300' : 'bg-amber-300'
        }`}
      />
      {label}
    </span>
  )
}

function StatCard({
  icon,
  label,
  value,
  accent = 'neutral',
}: {
  icon: ReactNode
  label: string
  value: string
  accent?: 'neutral' | 'positive' | 'negative'
}) {
  const accentClass =
    accent === 'positive' ? 'text-emerald-600' : accent === 'negative' ? 'text-red-600' : 'text-slate-900'
  return (
    <div className="animate-slide-up rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
      <div className="flex items-center gap-2 text-slate-400">
        {icon}
        <p className="text-[11px] font-medium uppercase tracking-wide">{label}</p>
      </div>
      <p className={`mt-2 text-lg font-bold tracking-tight ${accentClass}`}>{value}</p>
    </div>
  )
}

/**
 * The Dashboard "home" view. Replaces the old search box (now scoped to the
 * dedicated AI Analyst page) with the information a real operator actually
 * wants on landing: what this system is, whether its components are
 * healthy, current headline numbers from the calculation engine, and quick
 * links into every other section.
 */
export default function ProjectOverview({ onNavigate }: ProjectOverviewProps) {
  const [health, setHealth] = useState<SystemHealthReport | null>(null)
  const [healthLoading, setHealthLoading] = useState(true)

  const [stats, setStats] = useState<ReportStats | null>(null)
  const [statsLoading, setStatsLoading] = useState(true)
  const [statsError, setStatsError] = useState<string | null>(null)
  const [processing, setProcessing] = useState(false)

  useEffect(() => {
    let mounted = true
    fetchSystemHealth().then((data) => {
      if (mounted) {
        setHealth(data)
        setHealthLoading(false)
      }
    })
    return () => {
      mounted = false
    }
  }, [])

  useEffect(() => {
    let mounted = true
    setStatsLoading(true)
    setStatsError(null)
    getCalculatedReport({}, () => {
      if (mounted) setProcessing(true)
    })
      .then((data) => {
        if (!mounted) return
        setStats(computeStats(data.rows, data.stores.length, data.skus.length))
        setStatsLoading(false)
      })
      .catch((err) => {
        if (!mounted) return
        setStatsError(err instanceof Error ? err.message : 'Could not load project statistics.')
        setStatsLoading(false)
      })
    return () => {
      mounted = false
    }
  }, [])

  const neo4j = health?.components.neo4j
  const vector = health?.components.vector
  const calc = health?.components.calculation_engine

  return (
    <div className="space-y-8 pb-10">
      {/* Hero */}
      <div className="animate-slide-up relative overflow-hidden rounded-2xl border border-slate-200 bg-gradient-to-br from-brand-600 via-brand-600 to-brand-800 p-6 shadow-sm sm:p-8">
        <div className="pointer-events-none absolute -right-16 -top-16 h-56 w-56 rounded-full bg-white/10 blur-3xl" />
        <div className="pointer-events-none absolute -bottom-24 left-1/3 h-48 w-48 rounded-full bg-white/10 blur-3xl" />

        <div className="relative flex items-start gap-4">
          <Logo size={24} className="!bg-white/15" />
          <div>
            <h1 className="text-xl font-bold tracking-tight text-white sm:text-2xl">{branding.appName}</h1>
            <p className="mt-1.5 max-w-2xl text-sm leading-relaxed text-brand-50/90 sm:text-base">
              Every number in this system is produced by a deterministic calculation engine, never guessed by a
              language model, and every insight can be traced back to the raw evidence that produced it.
            </p>
          </div>
        </div>

        <div className="relative mt-6 flex flex-wrap gap-2">
          <HealthPill ok={neo4j?.status === 'connected'} loading={healthLoading} label="Knowledge Graph" />
          <HealthPill ok={vector?.status === 'ready'} loading={healthLoading} label="Vector Retrieval" />
          <HealthPill ok={calc?.status === 'ready'} loading={healthLoading} label="Calculation Engine" />
        </div>
      </div>

      {/* Live stats */}
      <div>
        <h2 className="mb-3 text-sm font-semibold text-slate-700">Project at a glance</h2>

        {statsLoading ? (
          <div className="flex items-center gap-2.5 rounded-xl border border-dashed border-slate-300 bg-white/60 px-4 py-8 text-sm text-slate-400">
            <Loader2 size={16} className="animate-spin" />
            {processing
              ? 'Computing the calculated report for the first time — this can take a while on larger datasets…'
              : 'Loading project statistics…'}
          </div>
        ) : statsError ? (
          <div className="rounded-xl border border-dashed border-slate-300 bg-white/60 px-4 py-6 text-sm text-slate-500">
            <p>{statsError}</p>
            <p className="mt-1 text-xs text-slate-400">
              Connect a database or upload a CSV under Settings → Database Connections to populate this dashboard.
            </p>
          </div>
        ) : stats ? (
          <div className="grid grid-cols-2 gap-4 sm:grid-cols-3 lg:grid-cols-6">
            <StatCard icon={<Store size={16} />} label="Stores" value={stats.stores.toLocaleString()} />
            <StatCard icon={<Boxes size={16} />} label="SKUs" value={stats.skus.toLocaleString()} />
            <StatCard icon={<Database size={16} />} label="Rows Scored" value={stats.totalRows.toLocaleString()} />
            <StatCard
              icon={<PackageX size={16} />}
              label="OOS Periods"
              value={`${stats.oosCount.toLocaleString()}${
                stats.oosRate !== null ? ` (${stats.oosRate.toFixed(1)}%)` : ''
              }`}
              accent={stats.oosRate !== null && stats.oosRate > 15 ? 'negative' : 'neutral'}
            />
            <StatCard
              icon={<Percent size={16} />}
              label="Avg Est. Availability % (sales-based)"
              value={stats.avgOsa !== null ? `${stats.avgOsa.toFixed(1)}%` : '—'}
              accent={stats.avgOsa !== null ? (stats.avgOsa < 90 ? 'negative' : 'positive') : 'neutral'}
            />
            <StatCard
              icon={<DollarSign size={16} />}
              label="Lost Sales Value"
              value={stats.totalLostValue !== null ? formatCurrency(stats.totalLostValue) : '—'}
              accent="negative"
            />
          </div>
        ) : null}
      </div>

      {/* Quick links */}
      <div>
        <h2 className="mb-3 text-sm font-semibold text-slate-700">Explore the system</h2>
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {QUICK_LINKS.map(({ key, label, description, icon: Icon }) => (
            <button
              key={key}
              onClick={() => onNavigate(key)}
              className="group flex items-start gap-3 rounded-xl border border-slate-200 bg-white p-4 text-left shadow-sm transition-all hover:-translate-y-0.5 hover:border-brand-300 hover:shadow-md focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand-400"
            >
              <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-brand-50 text-brand-600 transition-colors group-hover:bg-brand-600 group-hover:text-white">
                <Icon size={17} />
              </div>
              <div className="min-w-0 flex-1">
                <p className="text-sm font-semibold text-slate-900">{label}</p>
                <p className="mt-0.5 text-xs text-slate-500">{description}</p>
              </div>
              <ArrowRight
                size={15}
                className="mt-1 shrink-0 text-slate-300 transition-transform group-hover:translate-x-0.5 group-hover:text-brand-500"
              />
            </button>
          ))}
        </div>
      </div>
    </div>
  )
}
