import { AlertTriangle, CheckCircle2, Package } from 'lucide-react'
import Section from '../common/Section'
import Badge from '../common/Badge'
import ConfidenceScore from './ConfidenceScore'
import type { RootCause } from '../../types/api'
import { orNA, titleCase, cleanSummaryText } from '../../utils/format'

type Status = 'confirmed' | 'potential' | 'unknown'

function resolveStatus(type: string | null | undefined): Status {
  const t = (type || '').toLowerCase()
  if (t === 'confirmed_cause' || t === 'confirmed') return 'confirmed'
  if (!t || t === 'unknown' || t === 'insufficient_evidence') return 'unknown'
  return 'potential'
}

export default function RootCauseCard({ rootCause }: { rootCause: RootCause | null | undefined }) {
  if (!rootCause) return null

  const status = resolveStatus(rootCause.type)
  const evidence = rootCause.evidence ?? []

  const badgeTone = status === 'confirmed' ? 'success' : status === 'unknown' ? 'neutral' : 'warning'
  const badgeLabel =
    status === 'confirmed' ? 'Confirmed Cause' : status === 'unknown' ? 'Insufficient Evidence' : 'Potential Cause'

  return (
    <Section
      title="Potential Root Cause"
      subtitle="Evidence-grounded diagnostic reasoning"
      icon={<Package size={18} />}
      right={<Badge tone={badgeTone}>{badgeLabel}</Badge>}
    >
      <div className="grid grid-cols-1 gap-6 sm:grid-cols-[1fr_auto]">
        <div>
          <p className="text-lg font-semibold text-slate-900">{orNA(rootCause.cause)}</p>
          <p className="mt-1 text-sm text-slate-500">
            Classification: <span className="font-medium text-slate-700">{titleCase(rootCause.type)}</span>
            {rootCause.impact !== null && rootCause.impact !== undefined && (
              <>
                {' '}
                · Impact: <span className="font-medium text-slate-700">{String(rootCause.impact)}</span>
              </>
            )}
          </p>

          {status !== 'confirmed' && (
            <div className="mt-4 flex items-start gap-2.5 rounded-lg border border-amber-200 bg-amber-50 px-4 py-3">
              <AlertTriangle size={17} className="mt-0.5 shrink-0 text-amber-600" />
              <p className="text-sm text-amber-800">
                This is a <strong>potential cause</strong>, not a proven root cause. Evidence suggests a
                relationship, but it has not been confirmed as the definitive driver.
              </p>
            </div>
          )}

          {evidence.length > 0 && (
            <div className="mt-4">
              <p className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-400">Why this was identified</p>
              <ul className="space-y-1.5">
                {evidence.map((item, idx) => (
                  <li key={idx} className="flex items-start gap-2 text-sm text-slate-700">
                    <CheckCircle2 size={15} className="mt-0.5 shrink-0 text-emerald-500" />
                    {cleanSummaryText(item)}
                  </li>
                ))}
                {status !== 'confirmed' && (
                  <li className="flex items-start gap-2 text-sm text-amber-700">
                    <AlertTriangle size={15} className="mt-0.5 shrink-0 text-amber-500" />
                    Not enough data was available to confirm this as the definitive root cause.
                  </li>
                )}
              </ul>
            </div>
          )}
        </div>

        <div className="flex items-center justify-center sm:justify-end">
          <ConfidenceScore confidence={rootCause.confidence} />
        </div>
      </div>
    </Section>
  )
}
