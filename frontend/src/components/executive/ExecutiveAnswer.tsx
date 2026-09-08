import { AlertTriangle, CheckCircle2, HelpCircle } from 'lucide-react'
import type { AskResponse } from '../../types/api'
import { formatCurrency, formatPercent, orNA } from '../../utils/format'

type Status = 'confirmed' | 'potential' | 'unknown'

function resolveStatus(type: string | null | undefined): Status {
  const t = (type || '').toLowerCase()
  if (t === 'confirmed_cause' || t === 'confirmed') return 'confirmed'
  if (!t || t === 'unknown' || t === 'insufficient_evidence') return 'unknown'
  return 'potential'
}

const STATUS_STYLES: Record<Status, { border: string; bg: string; badge: string; icon: JSX.Element; label: string }> = {
  confirmed: {
    border: 'border-emerald-200',
    bg: 'bg-emerald-50/70',
    badge: 'bg-emerald-100 text-emerald-800 border-emerald-200',
    icon: <CheckCircle2 size={16} />,
    label: 'Confirmed Root Cause',
  },
  potential: {
    border: 'border-amber-200',
    bg: 'bg-amber-50/70',
    badge: 'bg-amber-100 text-amber-800 border-amber-200',
    icon: <AlertTriangle size={16} />,
    label: 'Potential Cause — Not Confirmed',
  },
  unknown: {
    border: 'border-slate-200',
    bg: 'bg-slate-50',
    badge: 'bg-slate-100 text-slate-600 border-slate-200',
    icon: <HelpCircle size={16} />,
    label: 'Insufficient Evidence',
  },
}

export default function ExecutiveAnswer({ response }: { response: AskResponse }) {
  const metrics = response.supporting_metrics
  const rootCause = response.root_cause
  const status = resolveStatus(rootCause?.type)
  const style = STATUS_STYLES[status]

  const changePercent = metrics?.sales_change_percent ?? null
  const entities = response.analysis?.entities
  const store = entities?.store

  const headline = (() => {
    if (changePercent === null) return response.answer || 'Analysis Complete'
    const direction = changePercent < 0 ? 'Declined' : changePercent > 0 ? 'Increased' : 'Unchanged'
    const storePart = store ? `Store ${store} ` : ''
    return `${storePart}Sales ${direction} by ${Math.abs(changePercent).toLocaleString(undefined, { maximumFractionDigits: 1 })}%`
  })()

  const confidencePct =
    rootCause?.confidence === null || rootCause?.confidence === undefined
      ? null
      : Math.round(rootCause.confidence * 100)

  const shortExplanation =
    response.explanation?.summary ||
    response.answer ||
    (response.explanation?.explanation
      ? response.explanation.explanation.split('\n').find((l) => l.trim().length > 0)
      : null)

  return (
    <div className={`animate-fade-in rounded-xl border ${style.border} ${style.bg} p-5 sm:p-6`}>
      <div className="flex flex-wrap items-center gap-2">
        <span
          className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-xs font-semibold ${style.badge}`}
        >
          {style.icon}
          {style.label}
        </span>
      </div>

      <h2 className="mt-3 text-xl font-bold tracking-tight text-slate-900 sm:text-2xl">{headline}</h2>

      {metrics?.previous_sales !== undefined && metrics?.sales !== undefined && (
        <p className="mt-1.5 text-sm font-medium text-slate-600 sm:text-base">
          {formatCurrency(metrics?.previous_sales)}{' '}
          <span className="text-slate-400">→</span> {formatCurrency(metrics?.sales)}
        </p>
      )}

      <div className="mt-4 grid grid-cols-2 gap-x-6 gap-y-3 sm:grid-cols-3">
        {metrics?.sales_change !== undefined && (
          <div>
            <p className="text-xs font-medium uppercase tracking-wide text-slate-400">Sales Change</p>
            <p className="text-base font-bold text-slate-900">{formatCurrency(metrics?.sales_change)}</p>
          </div>
        )}
        {rootCause?.cause && (
          <div className="col-span-2 sm:col-span-1">
            <p className="text-xs font-medium uppercase tracking-wide text-slate-400">Potential Driver</p>
            <p className="text-base font-semibold text-slate-900">{orNA(rootCause.cause)}</p>
          </div>
        )}
        {confidencePct !== null && (
          <div>
            <p className="text-xs font-medium uppercase tracking-wide text-slate-400">Confidence</p>
            <p className="text-base font-bold text-slate-900">{formatPercent(confidencePct).replace('+', '')}</p>
          </div>
        )}
      </div>

      {shortExplanation && (
        <p className="mt-4 max-w-3xl text-sm leading-relaxed text-slate-700 sm:text-[15px]">{shortExplanation}</p>
      )}
    </div>
  )
}
