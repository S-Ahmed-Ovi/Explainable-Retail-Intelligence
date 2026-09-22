import { CheckCircle2, HelpCircle, Search } from 'lucide-react'
import Section from '../common/Section'
import Badge from '../common/Badge'
import RootCauseCard from './RootCauseCard'
import type { DiagnosisData } from '../../types/api'

/**
 * Root-cause result for a "why" question, driven by the backend's diagnosis:
 *  - analyzed              -> the evidence-backed potential cause (with confidence)
 *  - no_supported_cause    -> data was available and checked; nothing supports a cause
 *  - insufficient_evidence -> cause cannot be determined (data gap shown separately)
 * "Insufficient Evidence" therefore appears here and nowhere else.
 */
export default function DiagnosisCard({ diagnosis }: { diagnosis: DiagnosisData | null | undefined }) {
  if (!diagnosis) return null

  const observations = diagnosis.observations ?? []
  const ruledOut = diagnosis.ruled_out ?? []
  const insufficient = diagnosis.status === 'insufficient_evidence'

  return (
    <div className="space-y-6" data-testid="diagnosis">
      {diagnosis.status === 'analyzed' && diagnosis.top && <RootCauseCard rootCause={diagnosis.top} />}

      {diagnosis.status !== 'analyzed' && (
        <Section
          title="Root-cause analysis"
          subtitle="What the connected data can and can't tell us"
          icon={<HelpCircle size={18} />}
          right={
            <Badge tone="neutral">{insufficient ? 'Insufficient Evidence' : 'No Supported Cause'}</Badge>
          }
        >
          <p className="text-sm text-slate-700">
            {insufficient
              ? "The cause of this change can't be determined: the data needed to test the main candidate factors isn't connected. No cause is being suggested."
              : 'The factors this data can test were checked, and none of them is supported as a cause.'}
          </p>
        </Section>
      )}

      {(observations.length > 0 || ruledOut.length > 0) && (
        <Section title="What was checked" icon={<Search size={18} />}>
          <ul className="space-y-2 text-sm text-slate-700">
            {observations.map((o, i) => (
              <li key={`o${i}`} className="flex items-start gap-2">
                <CheckCircle2 size={15} className="mt-0.5 shrink-0 text-slate-400" />
                {o}
              </li>
            ))}
            {ruledOut.map((o, i) => (
              <li key={`r${i}`} className="flex items-start gap-2">
                <CheckCircle2 size={15} className="mt-0.5 shrink-0 text-emerald-500" />
                {o}
              </li>
            ))}
          </ul>
        </Section>
      )}
    </div>
  )
}
