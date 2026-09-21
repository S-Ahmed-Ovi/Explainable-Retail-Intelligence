import { useMemo } from 'react'
import { Sparkles } from 'lucide-react'
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import type { CalculatedReportRow } from '../../types/api'
import { formatCurrency } from '../../utils/format'

function KpiTile({
  label,
  value,
  accent = 'neutral',
}: {
  label: string
  value: string
  accent?: 'neutral' | 'positive' | 'negative'
}) {
  const accentClass =
    accent === 'positive' ? 'text-emerald-600' : accent === 'negative' ? 'text-red-600' : 'text-slate-900'
  return (
    <div className="rounded-lg border border-slate-100 bg-slate-50/60 px-4 py-3">
      <p className="text-[11px] font-medium uppercase tracking-wide text-slate-400">{label}</p>
      <p className={`mt-1 text-lg font-bold tracking-tight ${accentClass}`}>{value}</p>
    </div>
  )
}

/** KPI strip + "lost sales value by store" chart for the rows currently in view (post-filter). */
export default function ReportInsights({ rows }: { rows: CalculatedReportRow[] }) {
  const { kpis, chartData } = useMemo(() => {
    const total = rows.length
    const oosCount = rows.filter((r) => r.is_oos).length
    const osaValues = rows.map((r) => r.osa_percent).filter((v): v is number => v !== null && v !== undefined)
    const avgOsa = osaValues.length ? (osaValues.reduce((a, b) => a + b, 0) / osaValues.length) * 100 : null
    const totalLost = rows.reduce((sum, r) => sum + (r.lost_sales_value ?? 0), 0)

    const byStore = new Map<string, number>()
    for (const r of rows) {
      byStore.set(r.store_id, (byStore.get(r.store_id) ?? 0) + (r.lost_sales_value ?? 0))
    }
    const chartData = Array.from(byStore.entries())
      .map(([store, value]) => ({ store, value }))
      .sort((a, b) => b.value - a.value)
      .slice(0, 8)

    return {
      kpis: { total, oosCount, oosRate: total ? (oosCount / total) * 100 : null, avgOsa, totalLost },
      chartData,
    }
  }, [rows])

  if (rows.length === 0) return null

  return (
    <div className="mb-6 space-y-5">
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
        <KpiTile label="Rows in view" value={kpis.total.toLocaleString()} />
        <KpiTile
          label="OOS periods"
          value={`${kpis.oosCount.toLocaleString()}${kpis.oosRate !== null ? ` (${kpis.oosRate.toFixed(1)}%)` : ''}`}
          accent={kpis.oosRate !== null && kpis.oosRate > 15 ? 'negative' : 'neutral'}
        />
        <KpiTile
          label="Avg Est. Availability % (sales-based)"
          value={kpis.avgOsa !== null ? `${kpis.avgOsa.toFixed(1)}%` : '—'}
          accent={kpis.avgOsa !== null ? (kpis.avgOsa < 90 ? 'negative' : 'positive') : 'neutral'}
        />
        <KpiTile label="Total lost sales value" value={formatCurrency(kpis.totalLost)} accent="negative" />
      </div>

      {chartData.length > 0 && (
        <div>
          <p className="mb-2 flex items-center gap-1.5 text-xs font-semibold text-slate-500">
            <Sparkles size={13} className="text-brand-500" />
            Lost sales value by store (top {chartData.length})
          </p>
          <div className="h-52 w-full rounded-lg border border-slate-100 bg-white p-2">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={chartData} margin={{ top: 8, right: 12, left: 0, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#f1f5f9" />
                <XAxis
                  dataKey="store"
                  tick={{ fontSize: 11, fill: '#64748b' }}
                  axisLine={{ stroke: '#e2e8f0' }}
                  tickLine={false}
                />
                <YAxis
                  tick={{ fontSize: 11, fill: '#64748b' }}
                  axisLine={false}
                  tickLine={false}
                  tickFormatter={(v: number) => `$${Math.round(v).toLocaleString()}`}
                  width={56}
                />
                <Tooltip
                  formatter={(v: number) => [formatCurrency(v), 'Lost Sales Value']}
                  contentStyle={{ borderRadius: 10, border: '1px solid #e2e8f0', fontSize: 12 }}
                  cursor={{ fill: '#f8fafc' }}
                />
                <Bar dataKey="value" fill="#4f46e5" radius={[6, 6, 0, 0]} maxBarSize={48} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      )}
    </div>
  )
}
