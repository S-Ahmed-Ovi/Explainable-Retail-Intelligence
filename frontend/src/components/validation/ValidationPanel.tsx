import { useState } from 'react'
import { ShieldCheck, AlertTriangle, CheckCircle2, XCircle } from 'lucide-react'
import Section from '../common/Section'
import Badge from '../common/Badge'
import { ToggleLink } from '../common/Accordion'
import ValidationCheckItem from './ValidationCheck'
import type { Validation } from '../../types/api'
import { titleCase } from '../../utils/format'

const COMPACT_LIMIT = 5

export default function ValidationPanel({ validation }: { validation: Validation | null | undefined }) {
  const [expanded, setExpanded] = useState(false)

  if (!validation) return null

  const status = (validation.status || '').toLowerCase()
  const checks = validation.checks ?? []
  const totalCount = checks.length
  const passedCount = checks.filter((c) => (c.status || '').toLowerCase() === 'passed').length
  const warningCount = checks.filter((c) => (c.status || '').toLowerCase() === 'warning').length
  const failedCount = checks.filter((c) => (c.status || '').toLowerCase() === 'failed').length
  const hasWarnings = status.includes('warning') || warningCount > 0
  const hasFailures = status.includes('fail') || failedCount > 0

  const tone = hasFailures ? 'error' : hasWarnings ? 'warning' : 'success'
  const summaryLabel = hasFailures
    ? 'Failed'
    : hasWarnings
      ? `Passed with ${warningCount} warning${warningCount === 1 ? '' : 's'}`
      : titleCase(validation.status) || 'Passed'

  const visibleChecks = expanded ? checks : checks.slice(0, COMPACT_LIMIT)

  const passPct = totalCount > 0 ? (passedCount / totalCount) * 100 : 0
  const warnPct = totalCount > 0 ? (warningCount / totalCount) * 100 : 0
  const failPct = totalCount > 0 ? (failedCount / totalCount) * 100 : 0

  return (
    <Section
      title="Analysis Validation"
      subtitle="Automated integrity checks on the analysis"
      icon={<ShieldCheck size={18} />}
      right={<Badge tone={tone}>{summaryLabel}</Badge>}
    >
      {totalCount > 0 && (
        <div className="mb-5">
          <div className="flex h-2.5 w-full overflow-hidden rounded-full bg-slate-100">
            {passPct > 0 && <div className="h-full bg-emerald-500" style={{ width: `${passPct}%` }} />}
            {warnPct > 0 && <div className="h-full bg-amber-400" style={{ width: `${warnPct}%` }} />}
            {failPct > 0 && <div className="h-full bg-red-500" style={{ width: `${failPct}%` }} />}
          </div>
          <div className="mt-3 flex flex-wrap gap-x-5 gap-y-1.5 text-xs">
            <span className="flex items-center gap-1.5 text-slate-600">
              <CheckCircle2 size={14} className="text-emerald-500" />
              {passedCount} passed
            </span>
            <span className="flex items-center gap-1.5 text-slate-600">
              <AlertTriangle size={14} className="text-amber-500" />
              {warningCount} warning{warningCount === 1 ? '' : 's'}
            </span>
            <span className="flex items-center gap-1.5 text-slate-600">
              <XCircle size={14} className="text-red-500" />
              {failedCount} failed
            </span>
          </div>
        </div>
      )}

      {hasWarnings && !hasFailures && (
        <div className="mb-4 flex items-center gap-2.5 rounded-lg border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-800">
          <AlertTriangle size={16} className="shrink-0" />
          Analysis passed validation with warnings.
        </div>
      )}

      {checks.length > 0 ? (
        <>
          <ul className="divide-y divide-slate-100">
            {visibleChecks.map((check, idx) => (
              <ValidationCheckItem key={idx} check={check} showMessage={expanded} />
            ))}
          </ul>
          {checks.length > COMPACT_LIMIT && (
            <div className="mt-3 flex justify-end border-t border-slate-100 pt-3">
              <ToggleLink
                open={expanded}
                onToggle={() => setExpanded((e) => !e)}
                openLabel="Hide Checks"
                closedLabel="View All Validation Checks"
              />
            </div>
          )}
        </>
      ) : (
        <p className="text-sm text-slate-400">No individual checks were returned by the backend.</p>
      )}
    </Section>
  )
}
