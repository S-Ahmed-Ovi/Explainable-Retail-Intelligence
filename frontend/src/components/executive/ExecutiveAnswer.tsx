import { AlertTriangle, BarChart3, CheckCircle2, HelpCircle, Info } from 'lucide-react'
import type { AskResponse } from '../../types/api'
import { cleanSummaryText } from '../../utils/format'

type Tone = 'info' | 'warning' | 'neutral' | 'success' | 'error'

const TONES: Record<Tone, { border: string; bg: string; badge: string; icon: JSX.Element }> = {
  info: {
    border: 'border-brand-200',
    bg: 'bg-brand-50/50',
    badge: 'bg-brand-100 text-brand-800 border-brand-200',
    icon: <BarChart3 size={16} />,
  },
  success: {
    border: 'border-emerald-200',
    bg: 'bg-emerald-50/70',
    badge: 'bg-emerald-100 text-emerald-800 border-emerald-200',
    icon: <CheckCircle2 size={16} />,
  },
  warning: {
    border: 'border-amber-200',
    bg: 'bg-amber-50/70',
    badge: 'bg-amber-100 text-amber-800 border-amber-200',
    icon: <AlertTriangle size={16} />,
  },
  neutral: {
    border: 'border-slate-200',
    bg: 'bg-slate-50',
    badge: 'bg-slate-100 text-slate-600 border-slate-200',
    icon: <HelpCircle size={16} />,
  },
  error: {
    border: 'border-red-200',
    bg: 'bg-red-50/70',
    badge: 'bg-red-100 text-red-800 border-red-200',
    icon: <AlertTriangle size={16} />,
  },
}

/**
 * The headline answer. Badge, headline and wording all come from the backend's
 * answer_view, which knows what the question was. There is deliberately NO
 * generic "Insufficient Evidence" state here: that wording only appears when the
 * backend reports that a root-cause (why) question truly lacks evidence.
 */
export default function ExecutiveAnswer({ response }: { response: AskResponse }) {
  const view = response.answer_view
  const tone: Tone = (view?.badge?.tone as Tone) || 'info'
  const style = TONES[tone] ?? TONES.info

  const headline = view?.headline || response.answer || 'Analysis complete'
  // First paragraph of the natural-language reply -- the direct answer.
  const explanation = response.explanation?.explanation || response.answer || ''
  const paragraphs = explanation
    .split(/\n{2,}/)
    .map((p) => cleanSummaryText(p))
    .filter((p) => p.length > 0)
  const summary = paragraphs[0] ?? ''

  return (
    <div
      className={`animate-fade-in rounded-xl border ${style.border} ${style.bg} p-5 sm:p-6`}
      data-testid="executive-answer"
    >
      {view?.badge && (
        <div className="flex flex-wrap items-center gap-2">
          <span
            className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-xs font-semibold ${style.badge}`}
            data-testid="answer-badge"
          >
            {style.icon}
            {view.badge.label}
          </span>
          {view.scope?.period && <span className="text-xs text-slate-400">{view.scope.period}</span>}
        </div>
      )}

      <h2 className="mt-3 text-xl font-bold tracking-tight text-slate-900 sm:text-2xl" data-testid="answer-headline">
        {headline}
      </h2>

      {summary && summary !== headline && (
        <p className="mt-3 max-w-3xl text-sm leading-relaxed text-slate-700 sm:text-[15px]" data-testid="answer-text">
          {summary}
        </p>
      )}
      {/* When a data-gap panel follows, it already lists what's needed. */}
      {(view?.data_gaps ? [] : paragraphs.slice(1)).map((p, i) => (
        <p key={i} className="mt-2 max-w-3xl text-sm leading-relaxed text-slate-600 sm:text-[15px]">
          {p}
        </p>
      ))}

      {view?.notes && view.notes.length > 0 && (
        <ul className="mt-3 space-y-1">
          {view.notes.map((note, i) => (
            <li key={i} className="flex items-start gap-1.5 text-xs text-slate-500">
              <Info size={13} className="mt-0.5 shrink-0" />
              {note}
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}
