import { Sparkles } from 'lucide-react'

interface EmptyStateProps {
  onExampleClick: (question: string) => void
}

const EXAMPLES = [
  'Why did sales decrease for Bread 500g in Store 101?',
  'How many units of Bread 500g were sold in Store 101?',
  'Compare Bread 500g and Milk 1 Liter sales in Store 101.',
  'Show me the sales performance of Store 101.',
]

export default function EmptyState({ onExampleClick }: EmptyStateProps) {
  return (
    <div className="animate-fade-in flex flex-col items-center justify-center rounded-xl border border-dashed border-slate-300 bg-white/60 px-6 py-16 text-center">
      <div className="mb-4 flex h-14 w-14 items-center justify-center rounded-xl bg-brand-600 text-white shadow-sm">
        <Sparkles size={26} />
      </div>
      <h3 className="text-lg font-semibold text-slate-900">AI Retail Analyst</h3>
      <p className="mt-1.5 max-w-md text-sm text-slate-500">
        Ask a business question to begin your analysis. Every insight below will be grounded in real
        evidence from your retail data.
      </p>
      <div className="mt-6 flex flex-wrap justify-center gap-2">
        {EXAMPLES.map((q) => (
          <button
            key={q}
            onClick={() => onExampleClick(q)}
            className="rounded-full border border-slate-200 bg-white px-3.5 py-1.5 text-xs font-medium text-slate-600 transition-colors hover:border-brand-300 hover:bg-brand-50 hover:text-brand-700"
          >
            {q}
          </button>
        ))}
      </div>
    </div>
  )
}
