import type { ReactNode } from 'react'
import { BarChart3 } from 'lucide-react'
import Section from '../common/Section'
import { Accordion } from '../common/Accordion'
import type { Analysis } from '../../types/api'
import { orNA, titleCase } from '../../utils/format'

function Row({ label, value }: { label: string; value: ReactNode }) {
  return (
    <div className="flex items-center justify-between border-b border-slate-100 py-2 text-sm last:border-0">
      <span className="text-slate-400">{label}</span>
      <span className="font-medium text-slate-700">{value}</span>
    </div>
  )
}

export default function AnalysisDetails({ analysis }: { analysis: Analysis | null | undefined }) {
  if (!analysis) return null
  const entities = analysis.entities
  const rootCauseAnalysis = analysis.root_cause_analysis

  return (
    <Section
      title="Analysis Details"
      subtitle="Technical / audit-level details behind the analysis"
      icon={<BarChart3 size={18} />}
    >
      <div className="space-y-2">
        <Accordion title="Question & Intent">
          <Row label="Question" value={orNA(analysis.question)} />
          <Row label="Intent" value={titleCase(analysis.intent)} />
        </Accordion>

        <Accordion title="Entities">
          <Row label="Store" value={orNA(entities?.store)} />
          <Row label="Product" value={orNA(entities?.product)} />
          <Row label="Metric" value={orNA(entities?.metric)} />
          <Row label="Date Range" value={orNA(entities?.date_range)} />
        </Accordion>

        <Accordion title="Query Plan">
          <Row label="Status" value={titleCase(analysis.query_plan?.status)} />
          <Row label="Sources" value={(analysis.query_plan?.sources ?? []).join(', ') || 'N/A'} />
        </Accordion>

        <Accordion title="Retrieval">
          <Row label="Sources Used" value={(analysis.retrieval?.sources_used ?? []).join(', ') || 'N/A'} />
        </Accordion>

        {rootCauseAnalysis?.status && rootCauseAnalysis.status !== 'not_required' && (
        <Accordion title="Root Cause Analysis">
          <Row label="Status" value={titleCase(rootCauseAnalysis?.status)} />
          <Row
            label="Sales Change %"
            value={
              rootCauseAnalysis?.sales_change_percent !== null &&
              rootCauseAnalysis?.sales_change_percent !== undefined
                ? `${rootCauseAnalysis.sales_change_percent}%`
                : 'N/A'
            }
          />
          <Row label="Candidates Evaluated" value={(rootCauseAnalysis?.candidates ?? []).length || 'None supported'} />
        </Accordion>
        )}

        <Accordion title="Validation">
          <Row label="Status" value={titleCase(analysis.validation?.status)} />
        </Accordion>

        <Accordion title="Evidence Package">
          <pre className="max-h-64 overflow-auto rounded-lg bg-slate-900 p-3 text-xs text-slate-100">
            {JSON.stringify(analysis.evidence_package ?? {}, null, 2)}
          </pre>
        </Accordion>
      </div>
    </Section>
  )
}
