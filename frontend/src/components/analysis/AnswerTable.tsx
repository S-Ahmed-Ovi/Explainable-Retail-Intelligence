import { Table2 } from 'lucide-react'
import Section from '../common/Section'
import type { AnswerTableData } from '../../types/api'
import { formatValue } from '../../utils/format'

/** The supporting rows behind the answer, exactly as returned from the connected database. */
export default function AnswerTable({ table }: { table: AnswerTableData | null | undefined }) {
  if (!table || table.rows.length === 0) return null

  const cell = (row: Record<string, string | number | null>, key: string, format?: string) => {
    const v = row[key]
    if (v === null || v === undefined || v === '') return v === '' ? '' : '—'
    return format && typeof v === 'number' ? formatValue(v, format) : String(v)
  }

  return (
    <Section title={table.title} subtitle="Evidence from your connected data" icon={<Table2 size={18} />}>
      <div className="overflow-x-auto" data-testid="evidence-table">
        <table className="min-w-full text-left text-sm">
          <thead>
            <tr className="border-b border-slate-200 text-xs uppercase tracking-wide text-slate-400">
              {table.columns.map((c) => (
                <th key={c.key} className="px-3 py-2 font-medium">
                  {c.label}
                </th>
              ))}
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {table.rows.map((row, i) => (
              <tr key={i} className="text-slate-700">
                {table.columns.map((c) => (
                  <td key={c.key} className="px-3 py-2">
                    {cell(row, c.key, c.format)}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
          {table.total_row && (
            <tfoot>
              <tr className="border-t-2 border-slate-200 font-semibold text-slate-900">
                {table.columns.map((c) => (
                  <td key={c.key} className="px-3 py-2">
                    {cell(table.total_row as Record<string, string | number | null>, c.key, c.format)}
                  </td>
                ))}
              </tr>
            </tfoot>
          )}
        </table>
      </div>
    </Section>
  )
}
