import { useEffect, useState, type KeyboardEvent } from 'react'
import { Send, Loader2, Sparkles, Search } from 'lucide-react'
import ExampleQuestions from './ExampleQuestions'

interface QuestionInputProps {
  loading: boolean
  onSubmit: (question: string) => void
}

const ROTATING_PLACEHOLDERS = [
  'Why did sales decrease for Bread 500g in Store 101?',
  'What is the on-shelf availability for Bread 500g in Store 101?',
  'What is the estimated lost sales value for Bread 500g in Store 101?',
  'Compare Bread 500g and Milk 1 Liter sales in Store 101.',
]

export default function QuestionInput({ loading, onSubmit }: QuestionInputProps) {
  const [value, setValue] = useState('')
  const [focused, setFocused] = useState(false)
  const [placeholderIdx, setPlaceholderIdx] = useState(0)

  // Cycle the placeholder through real example questions so the box feels
  // alive rather than a static form field — only while it's empty and idle.
  useEffect(() => {
    if (value || focused) return
    const interval = setInterval(() => {
      setPlaceholderIdx((i) => (i + 1) % ROTATING_PLACEHOLDERS.length)
    }, 3200)
    return () => clearInterval(interval)
  }, [value, focused])

  const submit = () => {
    if (!value.trim() || loading) return
    onSubmit(value)
  }

  const handleKeyDown = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    const isMultiline = value.includes('\n')
    if (e.key === 'Enter' && !e.shiftKey) {
      if (isMultiline) {
        if (e.ctrlKey || e.metaKey) {
          e.preventDefault()
          submit()
        }
      } else {
        e.preventDefault()
        submit()
      }
    }
  }

  return (
    <div className="animate-slide-up relative overflow-hidden rounded-2xl border border-slate-200 bg-gradient-to-br from-white via-white to-brand-50/50 p-5 shadow-sm sm:p-7">
      <div className="pointer-events-none absolute -right-12 -top-12 h-40 w-40 rounded-full bg-brand-100/50 blur-3xl" />

      <div className="relative flex items-center gap-3">
        <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-gradient-to-br from-brand-500 to-brand-700 text-white shadow-sm">
          <Sparkles size={18} />
        </div>
        <div>
          <h1 className="text-xl font-bold tracking-tight text-slate-900 sm:text-2xl">
            Ask your Retail Intelligence Analyst
          </h1>
          <p className="mt-0.5 text-sm text-slate-500 sm:text-base">
            Ask business questions and get evidence-grounded explanations.
          </p>
        </div>
      </div>

      <div className="relative mt-5 flex flex-col gap-3 sm:flex-row sm:items-end">
        <div
          className={`relative w-full flex-1 rounded-xl border bg-white transition-all ${
            focused ? 'border-brand-400 shadow-sm ring-4 ring-brand-100' : 'border-slate-300'
          }`}
        >
          <Search size={16} className="pointer-events-none absolute left-3.5 top-3.5 text-slate-300" />
          <textarea
            value={value}
            onChange={(e) => setValue(e.target.value)}
            onKeyDown={handleKeyDown}
            onFocus={() => setFocused(true)}
            onBlur={() => setFocused(false)}
            rows={2}
            placeholder={ROTATING_PLACEHOLDERS[placeholderIdx]}
            disabled={loading}
            className="w-full resize-none rounded-xl bg-transparent py-3 pl-10 pr-4 text-sm text-slate-900 placeholder:text-slate-400 focus:outline-none disabled:bg-slate-100"
          />
        </div>
        <button
          onClick={submit}
          disabled={loading || !value.trim()}
          className="flex h-12 min-w-[44px] items-center justify-center gap-2 whitespace-nowrap rounded-xl bg-gradient-to-br from-brand-600 to-brand-700 px-5 text-sm font-semibold text-white shadow-sm transition-all hover:shadow-md focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand-400 focus-visible:ring-offset-2 disabled:cursor-not-allowed disabled:opacity-60"
        >
          {loading ? (
            <>
              <Loader2 size={17} className="animate-spin" /> Analyzing...
            </>
          ) : (
            <>
              <Send size={17} /> Ask Analyst
            </>
          )}
        </button>
      </div>
      <p className="relative mt-2 text-xs text-slate-400">
        Press <kbd className="rounded border border-slate-300 bg-slate-100 px-1">Enter</kbd> to submit ·{' '}
        <kbd className="rounded border border-slate-300 bg-slate-100 px-1">Ctrl</kbd> +{' '}
        <kbd className="rounded border border-slate-300 bg-slate-100 px-1">Enter</kbd> for multiline questions
      </p>

      <ExampleQuestions onSelect={setValue} disabled={loading} />
    </div>
  )
}
