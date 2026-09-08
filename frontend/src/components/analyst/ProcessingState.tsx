import { Loader2, CheckCircle2 } from 'lucide-react'
import { PROCESSING_STAGES } from '../../hooks/useAskQuestion'

export default function ProcessingState({ stageIndex }: { stageIndex: number }) {
  return (
    <div className="animate-fade-in rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
      <div className="mb-5 flex items-center gap-3">
        <Loader2 className="animate-spin text-brand-600" size={22} />
        <h3 className="text-sm font-semibold text-slate-900">Running Explainable Analysis...</h3>
      </div>
      <ul className="space-y-2.5">
        {PROCESSING_STAGES.map((stage, idx) => {
          const done = idx < stageIndex
          const current = idx === stageIndex
          return (
            <li key={stage} className="flex items-center gap-2.5 text-sm">
              {done ? (
                <CheckCircle2 size={16} className="shrink-0 text-emerald-500" />
              ) : current ? (
                <Loader2 size={16} className="shrink-0 animate-spin text-brand-500" />
              ) : (
                <span className="h-4 w-4 shrink-0 rounded-full border-2 border-slate-200" />
              )}
              <span className={done || current ? 'text-slate-700' : 'text-slate-400'}>{stage}</span>
            </li>
          )
        })}
      </ul>
      <div className="mt-5 h-1.5 w-full overflow-hidden rounded-full bg-slate-100">
        <div
          className="h-full rounded-full bg-brand-600 transition-all duration-500"
          style={{ width: `${((stageIndex + 1) / PROCESSING_STAGES.length) * 100}%` }}
        />
      </div>
    </div>
  )
}
