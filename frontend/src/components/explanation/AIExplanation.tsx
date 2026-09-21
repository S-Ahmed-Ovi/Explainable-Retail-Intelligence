import { useState } from 'react'
import { Bot } from 'lucide-react'
import Section from '../common/Section'
import Badge from '../common/Badge'
import { ToggleLink } from '../common/Accordion'
import type { Explanation } from '../../types/api'
import { renderMarkdown } from '../../utils/markdown'
import { orNA, cleanSummaryText } from '../../utils/format'

/** Best-effort short summary: use explicit summary field, else first couple of non-empty lines. */
function getShortSummary(explanation: Explanation): string | null {
  if (explanation.summary) return cleanSummaryText(explanation.summary)
  const text = explanation.explanation
  if (!text) return null
  const lines = text
    .split('\n')
    .map((l) => l.trim())
    .filter((l) => l.length > 0 && !l.startsWith('#'))
  return cleanSummaryText(lines.slice(0, 2).join(' ')) || null
}

export default function AIExplanation({ explanation }: { explanation: Explanation | null | undefined }) {
  const [detailed, setDetailed] = useState(false)

  if (!explanation) return null

  const shortSummary = getShortSummary(explanation)
  const hasMore = !!explanation.explanation && explanation.explanation.trim().length > (shortSummary?.length ?? 0)

  return (
    <Section
      title="AI Analyst Summary"
      subtitle="Natural-language summary grounded in the evidence above"
      icon={<Bot size={18} />}
      right={
        <div className="flex gap-2">
          <Badge tone="info">Model: {orNA(explanation.model)}</Badge>
          <Badge tone="neutral">Mode: {orNA(explanation.mode)}</Badge>
        </div>
      }
    >
      <div className="rounded-lg border border-slate-100 bg-slate-50/60 p-4">
        {!detailed ? (
          shortSummary ? (
            <p className="text-sm leading-relaxed text-slate-700">{shortSummary}</p>
          ) : (
            <p className="text-sm text-slate-400">No explanation was returned.</p>
          )
        ) : (
          renderMarkdown(explanation.explanation) ?? (
            <p className="text-sm text-slate-400">No explanation was returned.</p>
          )
        )}
      </div>

      {hasMore && (
        <div className="mt-3 flex justify-end">
          <ToggleLink
            open={detailed}
            onToggle={() => setDetailed((d) => !d)}
            openLabel="Hide Detailed Explanation"
            closedLabel="Show Detailed Explanation"
          />
        </div>
      )}
    </Section>
  )
}
