import { useEffect, useMemo, useState } from 'react'
import { Table2, ChevronLeft, ChevronRight, Loader2, AlertTriangle } from 'lucide-react'
import Section from '../common/Section'
import Badge from '../common/Badge'
import RowLineagePanel from './RowLineagePanel'
import CalculationPipeline from './CalculationPipeline'
import ReportInsights from './ReportInsights'
import { getCalculatedReport } from '../../services/calculatedReport'
import type { CalculatedReportRow } from '../../types/api'
import { formatNumber } from '../../utils/format'

function extractErrorMessage(err: unknown): string {
  if (err && typeof err === 'object' && 'response' in err) {
    const response = (err as { response?: { data?: { detail?: string } } }).response
    if (response?.data?.detail) return response.data.detail
  }
  if (err instanceof Error) return err.message
  return 'Could not load the calculated report.'
}

const PAGE_SIZE = 12

function formatCell(value: number | null | undefined): string {
  if (value === null || value === undefined) return '—'
  return formatNumber(value)
}

export default function CalculatedReport() {
  const [rows, setRows] = useState<CalculatedReportRow[]>([])
  const [stores, setStores] = useState<string[]>([])
  const [skus, setSkus] = useState<string[]>([])
  const [loading, setLoading] = useState(true)
  const [processing, setProcessing] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const [storeFilter, setStoreFilter] = useState('all')
  const [skuFilter, setSkuFilter] = useState('all')
  const [oosOnly, setOosOnly] = useState(false)
  const [page, setPage] = useState(1)

  const [selectedRow, setSelectedRow] = useState<CalculatedReportRow | null>(null)

  useEffect(() => {
    let mounted = true
    setLoading(true)
    setProcessing(false)
    setError(null)
    getCalculatedReport({}, () => {
      if (mounted) setProcessing(true)
    })
      .then((data) => {
        if (!mounted) return
        setRows(data.rows)
        setStores(data.stores)
        setSkus(data.skus)
        setLoading(false)
      })
      .catch((err) => {
        if (!mounted) return
        setError(extractErrorMessage(err))
        setLoading(false)
      })
    return () => {
      mounted = false
    }
  }, [])

  const filteredRows = useMemo(() => {
    return rows.filter((row) => {
      if (storeFilter !== 'all' && row.store_id !== storeFilter) return false
      if (skuFilter !== 'all' && row.sku !== skuFilter) return false
      if (oosOnly && !row.is_oos) return false
      return true
    })
  }, [rows, storeFilter, skuFilter, oosOnly])

  useEffect(() => {
    setPage(1)
  }, [storeFilter, skuFilter, oosOnly])

  const totalPages = Math.max(1, Math.ceil(filteredRows.length / PAGE_SIZE))
  const pageRows = filteredRows.slice((page - 1) * PAGE_SIZE, page * PAGE_SIZE)

  return (
    <Section
      title="Calculated report"
      subtitle="Every store × SKU × period the calculation engine has scored — click any row for its calculation lineage and evidence"
      icon={<Table2 size={18} />}
    >
      <CalculationPipeline />

      {/* Filters */}
      <div className="mb-4 flex flex-wrap items-center gap-x-6 gap-y-3">
        <label className="flex items-center gap-2 text-sm text-slate-600">
          Store
          <select
            value={storeFilter}
            onChange={(e) => setStoreFilter(e.target.value)}
            className="rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-sm font-medium text-slate-700 shadow-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand-400"
          >
            <option value="all">All</option>
            {stores.map((s) => (
              <option key={s} value={s}>
                {s}
              </option>
            ))}
          </select>
        </label>

        <label className="flex items-center gap-2 text-sm text-slate-600">
          SKU
          <select
            value={skuFilter}
            onChange={(e) => setSkuFilter(e.target.value)}
            className="rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-sm font-medium text-slate-700 shadow-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand-400"
          >
            <option value="all">All</option>
            {skus.map((s) => (
              <option key={s} value={s}>
                {s}
              </option>
            ))}
          </select>
        </label>

        <label className="flex items-center gap-2 text-sm text-slate-600">
          <input
            type="checkbox"
            checked={oosOnly}
            onChange={(e) => setOosOnly(e.target.checked)}
            className="h-4 w-4 rounded border-slate-300 text-brand-600 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand-400"
          />
          Out-of-stock periods only
        </label>

        <span className="ml-auto text-xs text-slate-400">
          {filteredRows.length} row{filteredRows.length === 1 ? '' : 's'}
        </span>
      </div>

      {!loading && !error && <ReportInsights rows={filteredRows} />}

      {loading ? (
        <div className="flex flex-col items-center justify-center gap-2 py-16 text-center text-sm text-slate-400">
          <Loader2 size={16} className="animate-spin" />
          {processing
            ? "Computing your report from the connected source — this can take a while the first time on larger datasets…"
            : 'Loading calculated report…'}
        </div>
      ) : error ? (
        <div className="flex flex-col items-center gap-2 py-16 text-center text-sm text-slate-500">
          <AlertTriangle size={20} className="text-amber-500" />
          <p className="max-w-md">{error}</p>
          <p className="max-w-md text-xs text-slate-400">
            Connect a database or upload a CSV under Settings → Database Connections to populate this report.
          </p>
        </div>
      ) : filteredRows.length === 0 ? (
        <div className="py-12 text-center text-sm text-slate-400">No rows match the selected filters.</div>
      ) : (
        <>
          <div className="overflow-x-auto rounded-lg border border-slate-100">
            <table className="w-full min-w-[900px] text-left text-sm">
              <thead>
                <tr className="border-b border-slate-100 bg-slate-50/80 text-xs font-medium uppercase tracking-wide text-slate-400">
                  <th className="px-4 py-3">Store</th>
                  <th className="px-4 py-3">SKU</th>
                  <th className="px-4 py-3">Period</th>
                  <th className="px-4 py-3">Expected</th>
                  <th className="px-4 py-3">Actual</th>
                  <th className="px-4 py-3">OOS</th>
                  <th className="px-4 py-3">Shortfall Wt.</th>
                  <th className="px-4 py-3">Lost Volume</th>
                  <th className="px-4 py-3" title="Sales-based availability proxy, not measured from stock records">Est. Availability %</th>
                  <th className="px-4 py-3">Lost Value</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-50">
                {pageRows.map((row) => (
                  <tr
                    key={row.calculation_id}
                    onClick={() => setSelectedRow(row)}
                    className="cursor-pointer transition-colors hover:bg-brand-50/40 focus-visible:outline-none"
                  >
                    <td className="px-4 py-2.5 font-medium text-slate-700">{row.store_id}</td>
                    <td className="px-4 py-2.5 font-mono text-slate-600">{row.sku}</td>
                    <td className="px-4 py-2.5 font-mono text-slate-600">{row.period_start}</td>
                    <td className="px-4 py-2.5 text-slate-700">{formatCell(row.expected_sales)}</td>
                    <td className="px-4 py-2.5 text-slate-700">{formatCell(row.actual_sales)}</td>
                    <td className="px-4 py-2.5">
                      <Badge tone={row.is_oos ? 'error' : 'success'}>{row.is_oos ? 'OOS' : 'OK'}</Badge>
                    </td>
                    <td className="px-4 py-2.5 text-slate-700">{formatCell(row.shortfall_weight)}</td>
                    <td className="px-4 py-2.5 text-slate-700">{formatCell(row.lost_sales_volume)}</td>
                    <td className="px-4 py-2.5 text-slate-700">
                      {row.osa_percent != null ? `${row.osa_percent}%` : '—'}
                    </td>
                    <td className="px-4 py-2.5 text-slate-700">
                      {row.lost_sales_value != null ? `$${formatNumber(row.lost_sales_value)}` : '—'}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          {totalPages > 1 && (
            <div className="mt-4 flex items-center justify-between text-sm text-slate-500">
              <span>
                Page {page} of {totalPages}
              </span>
              <div className="flex gap-2">
                <button
                  onClick={() => setPage((p) => Math.max(1, p - 1))}
                  disabled={page === 1}
                  className="flex items-center gap-1 rounded-lg border border-slate-200 px-2.5 py-1.5 text-slate-600 hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-40"
                >
                  <ChevronLeft size={14} />
                  Prev
                </button>
                <button
                  onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
                  disabled={page === totalPages}
                  className="flex items-center gap-1 rounded-lg border border-slate-200 px-2.5 py-1.5 text-slate-600 hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-40"
                >
                  Next
                  <ChevronRight size={14} />
                </button>
              </div>
            </div>
          )}
        </>
      )}

      {selectedRow && <RowLineagePanel row={selectedRow} onClose={() => setSelectedRow(null)} />}
    </Section>
  )
}
