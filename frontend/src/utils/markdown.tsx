import type { ReactNode } from 'react'

function renderInline(text: string): ReactNode {
  const parts = text.split(/(\*\*[^*]+\*\*)/g)
  return parts.map((part, idx) => {
    if (part.startsWith('**') && part.endsWith('**')) {
      return <strong key={idx}>{part.slice(2, -2)}</strong>
    }
    return <span key={idx}>{part}</span>
  })
}

export function renderMarkdown(text: string | null | undefined): ReactNode {
  if (!text) return null
  const lines = text.split('\n')
  const elements: ReactNode[] = []
  let listBuffer: string[] = []

  const flushList = (key: string) => {
    if (listBuffer.length > 0) {
      elements.push(
        <ul key={key} className="my-2 list-disc space-y-1 pl-5">
          {listBuffer.map((item, i) => (
            <li key={i} className="text-sm text-slate-700">
              {renderInline(item)}
            </li>
          ))}
        </ul>,
      )
      listBuffer = []
    }
  }

  lines.forEach((line, idx) => {
    const trimmed = line.trim()
    if (trimmed.startsWith('### ')) {
      flushList(`fl-${idx}`)
      elements.push(
        <h4 key={idx} className="mt-3 text-sm font-semibold text-slate-900">
          {renderInline(trimmed.slice(4))}
        </h4>,
      )
    } else if (trimmed.startsWith('## ')) {
      flushList(`fl-${idx}`)
      elements.push(
        <h3 key={idx} className="mt-4 text-base font-semibold text-slate-900">
          {renderInline(trimmed.slice(3))}
        </h3>,
      )
    } else if (trimmed.startsWith('# ')) {
      flushList(`fl-${idx}`)
      elements.push(
        <h2 key={idx} className="mt-4 text-lg font-bold text-slate-900">
          {renderInline(trimmed.slice(2))}
        </h2>,
      )
    } else if (/^[-*]\s+/.test(trimmed)) {
      listBuffer.push(trimmed.replace(/^[-*]\s+/, ''))
    } else if (trimmed === '') {
      flushList(`fl-${idx}`)
    } else {
      flushList(`fl-${idx}`)
      elements.push(
        <p key={idx} className="my-1.5 text-sm leading-relaxed text-slate-700">
          {renderInline(trimmed)}
        </p>,
      )
    }
  })
  flushList('fl-end')

  return elements
}
