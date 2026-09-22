import { useEffect, useState } from 'react'
import { X, ArrowDown, FileText, Loader2, AlertTriangle, TrendingUp } from 'lucide-react'
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import type { CalculatedReportRow, RowLineage } from '../../types/api'
import { getRowLineage } from '../../services/calculatedReport'
import { formatNumber } from '../../utils/format'

function extractErrorMessage(err: unknown): string {
  if (err && typeof err === 'object' && 'response' in err) {
    const response = (err as { response?: { data?: { detail?: string } } }).response
    if (response?.data?.detail) return response.data.detail
  }
  if (err instanceof Error) return err.message
  return 'Could not load calculation lineage.'
}

interface RowLineagePanelProps {
  row: CalculatedReportRow
  onClose: () => void
}

export default function RowLineagePanel({ row, onClose }: RowLineagePanelProps) {
  const [lineage, setLineage] = useState<RowLineage | null>(null)
  const [loading, setLoading] = useState(true)
  const [processing, setProcessing] = useState(false)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    let mounted = true
    setLoading(true)
    setLineage(null)
    setProcessing(false)
    setError(null)
    getRowLineage(row, () => {
      if (mounted) setProcessing(true)
    })
      .then((data) => {
        if (mounted) {
          setLineage(data)
          setLoading(false)
        }
      })
      .catch((err) => {
        if (mounted) {
          setError(extractErrorMessage(err))
          setLoading(false)
        }
      })
    return () => {
      mounted = false
    }
  }, [row])

  return (
    <div className="fixed inset-0 z-50 flex justify-end">
      <div className="absolute inset-0 bg-slate-900/40 backdrop-blur-sm" onClick={onClose} aria-hidden="true" />

      <aside className="animate-slide-up relative flex h-full w-full max-w-xl flex-col overflow-hidden bg-white shadow-2xl sm:rounded-l-2xl">
        <div className="flex items-start justify-between gap-3 border-b border-slate-100 px-6 py-5">
          <div>
            <p className="text-xs font-medium uppercase tracking-wide text-slate-400">Calculation lineage &amp; evidence</p>
            <h2 className="mt-1 text-lg font-semibold text-slate-900">
              Store {row.store_id} · {row.sku}
            </h2>
            <p className="text-sm text-slate-500">Period {row.period_start}</p>
          </div>
          <button
            onClick={onClose}
            aria-label="Close"
            className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-100 hover:text-slate-600 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand-400"
          >
            <X size={18} />
          </button>
        </div>

        <div className="flex-1 overflow-y-auto px-6 py-5">
          {loading && (
            <div className="flex flex-col items-center justify-center gap-2 py-16 text-center text-sm text-slate-400">
              <Loader2 size={16} className="animate-spin" />
              {processing ? 'Computing this calculation chain…' : 'Loading calculation lineage…'}
            </div>
          )}

          {!loading && error && (
            <div className="flex flex-col items-center gap-2 py-16 text-center text-sm text-slate-500">
              <AlertTriangle size={20} className="text-amber-500" />
              <p className="max-w-md">{error}</p>
            </div>
          )}

          {!loading && !error && lineage && (
            <>
              {lineage.steps.length > 1 && (
                <div className="mb-6">
                  <p className="mb-2 flex items-center gap-1.5 text-xs font-semibold text-slate-500">
                    <TrendingUp size={13} className="text-brand-500" />
                    Calculation flow
                  </p>
                  <div className="h-40 w-full rounded-lg border border-slate-100 bg-slate-50/60 p-2">
                    <ResponsiveContainer width="100%" height="100%">
                      <BarChart
                        data={lineage.steps.map((s) => ({
                          name: `${s.step}. ${s.metric}`,
                          value: typeof s.result === 'number' ? s.result : Number(s.result) || 0,
                        }))}
                        margin={{ top: 4, right: 8, left: 0, bottom: 0 }}
                      >
                        <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#e2e8f0" />
                        <XAxis dataKey="name" tick={{ fontSize: 9, fill: '#64748b' }} tickLine={false} interval={0} />
                        <YAxis tick={{ fontSize: 10, fill: '#64748b' }} axisLine={false} tickLine={false} width={44} />
                        <Tooltip
                          formatter={(v: number) => formatNumber(v)}
                          contentStyle={{ borderRadius: 10, border: '1px solid #e2e8f0', fontSize: 12 }}
                          cursor={{ fill: '#f1f5f9' }}
                        />
                        <Bar dataKey="value" fill="#4f46e5" radius={[4, 4, 0, 0]} maxBarSize={40} />
                      </BarChart>
                    </ResponsiveContainer>
                  </div>
                </div>
              )}

              <div className="space-y-0">
                {lineage.steps.map((step, idx) => (
                  <div key={step.step}>
                    <div className="rounded-xl border border-slate-200 bg-white p-4">
                      <div className="mb-2 flex items-center gap-2">
                        <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-brand-600 text-xs font-bold text-white">
                          {step.step}
                        </span>
                        <p className="text-sm font-semibold text-slate-900">{step.metric}</p>
                      </div>

                      <p className="mb-3 text-xs leading-relaxed text-slate-500">{step.description}</p>

                      <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
                        <div>
                          <p className="text-[11px] font-medium uppercase tracking-wide text-slate-400">Formula</p>
                          <p className="mt-1 break-words rounded-lg bg-slate-50 px-2.5 py-2 font-mono text-[11px] text-slate-700 shadow-sm">
                            {step.formula}
                          </p>
                        </div>
                        <div>
                          <p className="text-[11px] font-medium uppercase tracking-wide text-slate-400">Inputs</p>
                          <div className="mt-1 space-y-0.5">
                            {Object.entries(step.inputs).map(([k, v]) => (
                              <p key={k} className="text-xs text-slate-600">
                                <span className="font-medium">{k}:</span> {formatNumber(v)}
                              </p>
                            ))}
                          </div>
                        </div>
                        <div>
                          <p className="text-[11px] font-medium uppercase tracking-wide text-slate-400">Result</p>
                          <p className="mt-1 text-sm font-bold text-slate-900">{formatNumber(step.result)}</p>
                        </div>
                      </div>

                      <p className="mt-3 border-t border-slate-100 pt-2 text-[11px] text-slate-400">
                        Business rule: <span className="font-mono">{step.business_rule}.{step.business_rule_version}</span>
                      </p>
                    </div>

                    {idx < lineage.steps.length - 1 && (
                      <div className="flex justify-center py-1.5">
                        <ArrowDown size={16} className="text-slate-300" />
                      </div>
                    )}
                  </div>
                ))}
              </div>

              {lineage.evidence.length > 0 && (
                <div className="mt-6">
                  <div className="mb-2 flex items-center gap-2 text-sm font-semibold text-slate-900">
                    <FileText size={15} className="text-brand-600" />
                    Supporting evidence
                  </div>
                  <ul className="space-y-2">
                    {lineage.evidence.map((item, idx) => (
                      <li
                        key={idx}
                        className="rounded-lg border border-slate-100 bg-slate-50/60 px-3 py-2 font-mono text-xs text-slate-600"
                      >
                        {item}
                      </li>
                    ))}
                  </ul>
                </div>
              )}
            </>
          )}
        </div>
      </aside>
    </div>
  )
}
