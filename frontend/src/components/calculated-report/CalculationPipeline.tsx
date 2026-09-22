import { useState } from 'react'
import { Workflow } from 'lucide-react'
import { ToggleLink } from '../common/Accordion'

// Mirrors the real, fixed dependency chain in graph_rag/calculations/engine.py:
// Ingestion -> Corrected Sales -> Baseline -> Trending -> Expected Sales ->
// OOS Detection -> Lost Sales Volume -> OSA % -> Lost Sales Value.
const STAGES = [
  {
    n: 1,
    name: 'Ingestion Prep',
    detail: 'Raw POS sales rows are aggregated into one row per store x SKU x period.',
  },
  {
    n: 2,
    name: 'Corrected Sales',
    detail:
      'High-side outlier spikes are trimmed using a prior-periods-only check, so no future data leaks into the correction.',
  },
  {
    n: 3,
    name: 'Baseline Rate of Sale',
    detail:
      'A recency-weighted trailing average of corrected sales, blended toward the cross-store peer average when history is thin.',
  },
  {
    n: 4,
    name: 'Trending Index',
    detail: "Each store's baseline relative to its SKU's cross-store peer average, capturing shared demand momentum.",
  },
  {
    n: 5,
    name: 'Expected Sales',
    detail: 'Baseline Rate of Sale x Trending Index — never the baseline alone.',
  },
  {
    n: 6,
    name: 'OOS Detection',
    detail:
      'A graduated shortfall weight plus an alert flag, with ranging, exclusion windows and promo periods excluded.',
  },
  {
    n: 7,
    name: 'Lost Sales Volume',
    detail: 'Shortfall weight x max(Expected Sales − Actual Sales, 0).',
  },
  {
    n: 8,
    name: 'Est. Availability % (sales-based)',
    detail: 'Actual Sales / (Actual Sales + Lost Sales Volume) — on-shelf availability as a percentage.',
  },
  {
    n: 9,
    name: 'Lost Sales Value',
    detail: 'Lost Sales Volume x unit retail price. A missing price is surfaced as NULL, never defaulted to zero.',
  },
]

/**
 * Explains, in plain language, the real calculation chain that produced
 * every row of the calculated report — the same stages that ship in
 * graph_rag/calculations/stages/*.py, kept in sync with engine.py.
 */
export default function CalculationPipeline() {
  const [expanded, setExpanded] = useState(false)

  return (
    <div className="mb-6 rounded-xl border border-slate-200 bg-slate-50/60 p-4 sm:p-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="flex items-start gap-2.5">
          <div className="mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-brand-50 text-brand-600">
            <Workflow size={16} />
          </div>
          <div>
            <p className="text-sm font-semibold text-slate-900">How every row is calculated</p>
            <p className="mt-0.5 max-w-xl text-xs text-slate-500">
              A fixed, deterministic 9-stage engine — the same chain applied to every store x SKU x period, never
              an LLM guess.
            </p>
          </div>
        </div>
        <ToggleLink
          open={expanded}
          onToggle={() => setExpanded((e) => !e)}
          openLabel="Hide Process"
          closedLabel="View Process"
        />
      </div>

      {expanded && (
        <div className="mt-4 grid grid-cols-1 gap-2.5 sm:grid-cols-3">
          {STAGES.map((stage) => (
            <div key={stage.n} className="rounded-lg border border-slate-200 bg-white p-3">
              <div className="flex items-center gap-2">
                <span className="flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-brand-600 text-[10px] font-bold text-white">
                  {stage.n}
                </span>
                <p className="text-xs font-semibold text-slate-900">{stage.name}</p>
              </div>
              <p className="mt-1.5 text-[11px] leading-relaxed text-slate-500">{stage.detail}</p>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}
