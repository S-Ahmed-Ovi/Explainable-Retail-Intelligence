import { useState } from 'react'
import { Calculator, ArrowDown } from 'lucide-react'
import Section from '../common/Section'
import { ToggleLink } from '../common/Accordion'
import type { CalculationTraceStep } from '../../types/api'
import { formatNumber, titleCase } from '../../utils/format'

/** Compact one-line rendering of "A op B = Result" for a step, best-effort from the formula/inputs. */
function CompactLine({ step }: { step: CalculationTraceStep }) {
  const values = Object.values(step.inputs || {})
  const result = step.result ?? step.stored_result
  return (
    <p className="text-sm text-slate-700">
      <span className="font-medium text-slate-900">{titleCase(step.metric)}:</span>{' '}
      <span className="font-mono text-slate-600">
        {values.map((v, i) => (
          <span key={i}>
            {i > 0 && ' , '}
            {formatNumber(v)}
          </span>
        ))}
      </span>{' '}
      <span className="text-slate-400">→</span>{' '}
      <span className="font-semibold text-slate-900">{formatNumber(result)}</span>
    </p>
  )
}

export default function CalculationTrace({ steps }: { steps: CalculationTraceStep[] | null | undefined }) {
  const [expanded, setExpanded] = useState(false)

  if (!steps || steps.length === 0) return null

  return (
    <Section
      title="How was this calculated?"
      subtitle="Fully auditable — no black boxes"
      icon={<Calculator size={18} />}
    >
      <div className="space-y-2 rounded-lg border border-slate-100 bg-slate-50/60 p-4">
        {steps.map((step, idx) => (
          <CompactLine key={step.step ?? idx} step={step} />
        ))}
      </div>

      <div className="mt-3 flex justify-end">
        <ToggleLink
          open={expanded}
          onToggle={() => setExpanded((e) => !e)}
          openLabel="Hide Full Calculation Trace"
          closedLabel="View Full Calculation Trace"
        />
      </div>

      {expanded && (
        <div className="mt-4 space-y-0">
          {steps.map((step, idx) => (
            <div key={step.step ?? idx}>
              <div className="rounded-xl border border-slate-200 bg-white p-4">
                <div className="mb-3 flex items-center gap-2">
                  <span className="flex h-6 w-6 items-center justify-center rounded-full bg-brand-600 text-xs font-bold text-white">
                    {step.step}
                  </span>
                  <p className="text-sm font-semibold text-slate-900">{titleCase(step.metric)}</p>
                </div>

                <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
                  <div>
                    <p className="text-xs font-medium uppercase tracking-wide text-slate-400">Formula</p>
                    <p className="mt-1 rounded-lg bg-slate-50 px-3 py-2 font-mono text-xs text-slate-700 shadow-sm">
                      {step.formula}
                    </p>
                  </div>
                  <div>
                    <p className="text-xs font-medium uppercase tracking-wide text-slate-400">Inputs</p>
                    <div className="mt-1 space-y-1">
                      {Object.entries(step.inputs || {}).map(([k, v]) => (
                        <p key={k} className="text-xs text-slate-600">
                          <span className="font-medium">{titleCase(k)}:</span> {formatNumber(v)}
                        </p>
                      ))}
                    </div>
                  </div>
                  <div>
                    <p className="text-xs font-medium uppercase tracking-wide text-slate-400">Result</p>
                    <p className="mt-1 text-base font-bold text-slate-900">
                      {formatNumber(step.result ?? step.stored_result)}
                    </p>
                  </div>
                </div>
              </div>

              {idx < steps.length - 1 && (
                <div className="flex justify-center py-1.5">
                  <ArrowDown size={16} className="text-slate-300" />
                </div>
              )}
            </div>
          ))}
        </div>
      )}
    </Section>
  )
}
