import { useState, type KeyboardEvent } from 'react'
import { Send, Loader2 } from 'lucide-react'
import ExampleQuestions from './ExampleQuestions'

interface QuestionInputProps {
  loading: boolean
  onSubmit: (question: string) => void
}

export default function QuestionInput({ loading, onSubmit }: QuestionInputProps) {
  const [value, setValue] = useState('')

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
    <div className="animate-slide-up rounded-xl border border-slate-200 bg-white p-5 shadow-sm sm:p-7">
      <h1 className="text-xl font-bold tracking-tight text-slate-900 sm:text-2xl">
        Ask your Retail Intelligence Analyst
      </h1>
      <p className="mt-1.5 text-sm text-slate-500 sm:text-base">
        Ask business questions and get evidence-grounded explanations.
      </p>

      <div className="mt-5 flex flex-col gap-3 sm:flex-row sm:items-end">
        <textarea
          value={value}
          onChange={(e) => setValue(e.target.value)}
          onKeyDown={handleKeyDown}
          rows={2}
          placeholder="Why did sales decrease in Store 17?"
          disabled={loading}
          className="w-full flex-1 resize-none rounded-xl border border-slate-300 bg-white px-4 py-3 text-sm text-slate-900 placeholder:text-slate-400 focus:border-brand-500 focus:outline-none focus:ring-2 focus:ring-brand-100 disabled:bg-slate-100"
        />
        <button
          onClick={submit}
          disabled={loading || !value.trim()}
          className="flex h-12 min-w-[44px] items-center justify-center gap-2 whitespace-nowrap rounded-lg bg-brand-600 px-5 text-sm font-semibold text-white shadow-sm transition-colors hover:bg-brand-700 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand-400 focus-visible:ring-offset-2 disabled:cursor-not-allowed disabled:opacity-60"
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
      <p className="mt-2 text-xs text-slate-400">
        Press <kbd className="rounded border border-slate-300 bg-slate-100 px-1">Enter</kbd> to submit ·{' '}
        <kbd className="rounded border border-slate-300 bg-slate-100 px-1">Ctrl</kbd> +{' '}
        <kbd className="rounded border border-slate-300 bg-slate-100 px-1">Enter</kbd> for multiline questions
      </p>

      <ExampleQuestions onSelect={setValue} disabled={loading} />
    </div>
  )
}
