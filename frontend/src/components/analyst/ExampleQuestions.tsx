const EXAMPLES = [
  'Why did sales decrease for Bread 500g in Store 101?',
  'How many units of Bread 500g were sold in Store 101?',
  'What is the on-shelf availability for Bread 500g in Store 101?',
  'What is the estimated lost sales value for Bread 500g in Store 101?',
]

export default function ExampleQuestions({
  onSelect,
  disabled,
}: {
  onSelect: (q: string) => void
  disabled?: boolean
}) {
  return (
    <div className="mt-4">
      <p className="mb-2 text-xs font-medium text-slate-400">Try asking</p>
      <div className="flex flex-wrap gap-2">
      {EXAMPLES.map((q) => (
        <button
          key={q}
          disabled={disabled}
          onClick={() => onSelect(q)}
          className="rounded-full border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-600 transition-colors hover:border-brand-300 hover:bg-brand-50 hover:text-brand-700 disabled:opacity-50"
        >
          {q}
        </button>
      ))}
      </div>
    </div>
  )
}
