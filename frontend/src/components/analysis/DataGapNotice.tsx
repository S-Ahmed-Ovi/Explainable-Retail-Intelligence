import { DatabaseZap } from 'lucide-react'
import Section from '../common/Section'
import type { DataGap } from '../../types/api'

/**
 * Shown when a question can't be answered from the connected data (e.g. OSA
 * with no inventory table, or a "why" question with nothing to test). It says
 * what is missing and what data would fix it -- instead of guessing a number.
 */
export default function DataGapNotice({ gap }: { gap: DataGap | null | undefined }) {
  if (!gap) return null
  return (
    <Section title={gap.title} icon={<DatabaseZap size={18} />} className="border-amber-200 bg-amber-50/40">
      <div data-testid="data-gap">
        <p className="text-sm text-slate-700">{gap.message}</p>
        {gap.tables_found && gap.tables_found.length > 0 && (
          <p className="mt-2 text-sm text-slate-600">
            Tables found in the connected data:{' '}
            <span className="font-medium text-slate-800">{gap.tables_found.join(', ')}</span>
          </p>
        )}
        {gap.required.length > 0 && (
          <div className="mt-3">
            <p className="text-xs font-semibold uppercase tracking-wide text-slate-400">What's needed</p>
            <ul className="mt-1.5 list-disc space-y-1.5 pl-5 text-sm text-slate-700">
              {gap.required.map((item, i) => (
                <li key={i}>{item}</li>
              ))}
            </ul>
          </div>
        )}
      </div>
    </Section>
  )
}
