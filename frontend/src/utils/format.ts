export function formatCurrency(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(value)) return 'N/A'
  const sign = value < 0 ? '-' : ''
  return `${sign}$${Math.abs(value).toLocaleString(undefined, { maximumFractionDigits: 0 })}`
}

export function formatPercent(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(value)) return 'N/A'
  const sign = value > 0 ? '+' : ''
  return `${sign}${value.toLocaleString(undefined, { maximumFractionDigits: 1 })}%`
}

export function formatNumber(value: number | string | null | undefined): string {
  if (value === null || value === undefined || value === '') return 'N/A'
  if (typeof value === 'number') return value.toLocaleString(undefined, { maximumFractionDigits: 2 })
  return String(value)
}

export function orNA(value: string | number | null | undefined): string {
  if (value === null || value === undefined || value === '') return 'N/A'
  return String(value)
}

export function titleCase(value: string | null | undefined): string {
  if (!value) return 'N/A'
  return value
    .split(/[_\s]+/)
    .map((w) => w.charAt(0).toUpperCase() + w.slice(1))
    .join(' ')
}

/**
 * Strips markdown syntax and decorative punctuation runs (###, ***, :::,
 * ---, ```) out of free-text produced by the LLM, and flattens it into a
 * single flowing paragraph. Used anywhere a short "summary" of model or
 * business-rule text is shown as plain prose (not the full markdown-
 * rendered explanation, which keeps its own formatting via renderMarkdown).
 */
export function cleanSummaryText(value: string | null | undefined): string {
  if (!value) return ''
  let text = value

  // Fenced/inline code
  text = text.replace(/```[\s\S]*?```/g, ' ')
  text = text.replace(/`([^`]+)`/g, '$1')

  // Markdown headers ("### Title" -> "Title")
  text = text.replace(/^\s{0,3}#{1,6}\s*/gm, '')

  // Bold / italic markers, keeping the inner text
  text = text.replace(/\*\*\*(.+?)\*\*\*/g, '$1')
  text = text.replace(/\*\*(.+?)\*\*/g, '$1')
  text = text.replace(/__(.+?)__/g, '$1')
  text = text.replace(/(?<![*\w])\*(?!\s)(.+?)(?<!\s)\*(?![*\w])/g, '$1')
  text = text.replace(/(?<![_\w])_(?!\s)(.+?)(?<!\s)_(?![_\w])/g, '$1')

  // Bullet / numbered list markers at the start of a line
  text = text.replace(/^\s*[-*+]\s+/gm, '')
  text = text.replace(/^\s*\d+[.)]\s+/gm, '')

  // Any remaining run of 3+ decorative punctuation characters
  // (###, :::, ---, ===, ***, ___, ~~~, etc.)
  text = text.replace(/[#*_\-=~:`]{3,}/g, ' ')

  // Flatten into one clean paragraph
  text = text.replace(/\s*\n+\s*/g, ' ')
  text = text.replace(/[ \t]{2,}/g, ' ')

  return text.trim()
}

/**
 * Formats a backend-supplied card / table value according to its declared
 * format. Unit counts are NEVER shown with a currency sign (they used to be
 * -- "Current Sales: $3" for 3 units).
 */
export function formatValue(
  value: number | string | null | undefined,
  format: string | undefined,
): string {
  if (value === null || value === undefined || value === '') return 'N/A'
  if (typeof value === 'string') return value
  if (Number.isNaN(value)) return 'N/A'
  const num = (v: number, digits = 1) => v.toLocaleString(undefined, { maximumFractionDigits: digits })
  switch (format) {
    case 'units':
      return `${num(value)} ${Math.abs(value) === 1 ? 'unit' : 'units'}`
    case 'units_signed':
      return `${value > 0 ? '+' : ''}${num(value)} ${Math.abs(value) === 1 ? 'unit' : 'units'}`
    case 'currency':
      return `${value < 0 ? '-' : ''}$${Math.abs(value).toLocaleString(undefined, { maximumFractionDigits: 0 })}`
    case 'currency2':
      return `${value < 0 ? '-' : ''}$${Math.abs(value).toLocaleString(undefined, {
        minimumFractionDigits: 2,
        maximumFractionDigits: 2,
      })}`
    case 'percent':
      return `${num(value)}%`
    case 'percent_signed':
      return `${value > 0 ? '+' : ''}${num(value)}%`
    case 'percent_frac':
      return `${num(value * 100)}%`
    case 'count':
    case 'number':
    default:
      return num(value, 2)
  }
}
