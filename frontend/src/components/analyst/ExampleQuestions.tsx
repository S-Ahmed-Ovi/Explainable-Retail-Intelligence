const EXAMPLES = [
  'Why did sales decrease in Store 17?',
  'What is causing low sales?',
  'Which factor may be affecting sales?',
  'Show me the sales performance gap.',
]

export default function ExampleQuestions({
  onSelect,
  disabled,
}: {
  onSelect: (q: string) => void
  disabled?: boolean
}) {
  return (
    <div className="mt-4 flex flex-wrap gap-2">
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
  )
}
