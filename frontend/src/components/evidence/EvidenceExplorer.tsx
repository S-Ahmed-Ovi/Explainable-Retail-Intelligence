import { useState } from 'react'
import { Library, Database, Network, BookOpen, Gavel, type LucideIcon } from 'lucide-react'
import Section from '../common/Section'
import Badge from '../common/Badge'
import { ToggleLink } from '../common/Accordion'
import type { Analysis, EvidencePackage } from '../../types/api'
import { cleanSummaryText } from '../../utils/format'

type Tab = 'sql' | 'graph' | 'vector' | 'rules'

const TABS: { key: Tab; label: string; icon: LucideIcon }[] = [
  { key: 'sql', label: 'SQL Evidence', icon: Database },
  { key: 'graph', label: 'Graph Evidence', icon: Network },
  { key: 'vector', label: 'Vector / Knowledge', icon: BookOpen },
  { key: 'rules', label: 'Business Rules', icon: Gavel },
]

/** Best-effort friendly summary of a source's data, without dumping raw JSON. */
function FriendlySummary({ tabKey, data, evidenceList }: { tabKey: Tab; data: unknown; evidenceList: string[] }) {
  if (tabKey === 'rules') {
    if (evidenceList.length > 0) {
      return (
        <ul className="space-y-2">
          {evidenceList.map((item, idx) => (
            <li key={idx} className="rounded-lg border border-slate-100 bg-slate-50/60 p-3 text-sm text-slate-700">
              {cleanSummaryText(item)}
            </li>
          ))}
        </ul>
      )
    }
    return <p className="text-sm text-slate-400">No business rules were returned for this analysis.</p>
  }

  if (data === null || data === undefined) {
    return <p className="text-sm text-slate-400">No {tabKey} evidence was returned for this analysis.</p>
  }

  if (typeof data === 'string') {
    return <p className="text-sm leading-relaxed text-slate-700">{cleanSummaryText(data)}</p>
  }

  if (Array.isArray(data)) {
    return (
      <ul className="space-y-2">
        {data.map((item, idx) => (
          <li key={idx} className="rounded-lg border border-slate-100 bg-slate-50/60 p-3 text-sm text-slate-700">
            {typeof item === 'string' ? cleanSummaryText(item) : JSON.stringify(item)}
          </li>
        ))}
      </ul>
    )
  }

  if (typeof data === 'object') {
    const entries = Object.entries(data as Record<string, unknown>).filter(
      ([, v]) => typeof v !== 'object' || v === null,
    )
    if (entries.length > 0) {
      return (
        <dl className="grid grid-cols-1 gap-x-6 gap-y-2 sm:grid-cols-2">
          {entries.map(([k, v]) => (
            <div key={k} className="flex items-center justify-between rounded-lg bg-slate-50/60 px-3 py-2 text-sm">
              <dt className="text-slate-500">{k.replace(/_/g, ' ')}</dt>
              <dd className="font-medium text-slate-800">
                {v === null ? 'N/A' : typeof v === 'string' ? cleanSummaryText(v) : String(v)}
              </dd>
            </div>
          ))}
        </dl>
      )
    }
  }

  return <p className="text-sm text-slate-400">Additional structured data is available in technical details.</p>
}

interface EvidenceExplorerProps {
  evidencePackage: EvidencePackage | null | undefined
  retrieval: Analysis['retrieval'] | null | undefined
  evidenceList: string[] | null | undefined
}

export default function EvidenceExplorer({ evidencePackage, retrieval, evidenceList }: EvidenceExplorerProps) {
  const [tab, setTab] = useState<Tab>('sql')
  const [showTechnical, setShowTechnical] = useState(false)
  const sourcesUsed = retrieval?.sources_used ?? []
  const results = retrieval?.results
  const evidence = evidenceList ?? []

  const contentFor = (key: Tab) => {
    if (key === 'rules') return evidencePackage?.business_rules
    return evidencePackage?.[key] ?? results?.[key]
  }

  const activeData = contentFor(tab)

  return (
    <Section title="Evidence" subtitle="Grounded facts behind the analysis" icon={<Library size={18} />}>
      {sourcesUsed.length > 0 && (
        <div className="mb-4 flex flex-wrap gap-2">
          {sourcesUsed.map((s) => (
            <Badge key={s} tone="success">
              {s.toUpperCase()} ✓
            </Badge>
          ))}
        </div>
      )}

      <div className="flex flex-wrap gap-1 rounded-lg bg-slate-100 p-1">
        {TABS.map(({ key, label, icon: Icon }) => (
          <button
            key={key}
            onClick={() => setTab(key)}
            className={`flex items-center gap-1.5 rounded-md px-3 py-1.5 text-xs font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand-400 ${
              tab === key ? 'bg-white text-brand-700 shadow-sm' : 'text-slate-500 hover:text-slate-700'
            }`}
          >
            <Icon size={14} />
            {label}
          </button>
        ))}
      </div>

      <div className="mt-4">
        <FriendlySummary tabKey={tab} data={activeData} evidenceList={evidence} />
      </div>

      <div className="mt-4 flex justify-end border-t border-slate-100 pt-3">
        <ToggleLink
          open={showTechnical}
          onToggle={() => setShowTechnical((s) => !s)}
          openLabel="Hide Technical Details"
          closedLabel="View Technical Details"
        />
      </div>

      {showTechnical && (
        <pre className="mt-2 max-h-80 overflow-auto rounded-lg bg-slate-900 p-4 text-xs leading-relaxed text-slate-100">
          {JSON.stringify(activeData ?? null, null, 2)}
        </pre>
      )}
    </Section>
  )
}
