import axios from 'axios'
import { API_BASE_URL } from './api'
import type { CalculatedReportResponse, CalculatedReportRow, RowLineage } from '../types/api'

export const CALCULATED_REPORT_ENDPOINT = '/api/v1/calculated-report'

// Each individual poll is quick -- the backend never blocks a request on
// the actual computation (see api/routes/calculated_report.py). This
// timeout only needs to cover one round trip, not the whole ingestion job.
const client = axios.create({
  baseURL: API_BASE_URL,
  timeout: 15_000,
  headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
})

export interface CalculatedReportFilters {
  store?: string | null
  sku?: string | null
  oosOnly?: boolean
}

type ProcessingResponse = { status: 'processing'; project_id: string; source_name: string }
type DoneReportResponse = { status: 'done' } & CalculatedReportResponse
type DoneLineageResponse = { status: 'done' } & RowLineage

const POLL_INTERVAL_MS = 2_000
// Real customer datasets vary enormously in size; this is a generous
// ceiling so the UI eventually gives up with a clear message rather than
// polling forever, not a "this should be fast enough" assumption.
const MAX_POLL_MS = 10 * 60 * 1000

async function pollUntilDone<T extends { status: string }>(
  request: () => Promise<T>,
  onProcessing?: () => void,
): Promise<T> {
  const start = Date.now()
  while (true) {
    const data = await request()
    if (data.status !== 'processing') return data
    if (Date.now() - start > MAX_POLL_MS) {
      throw new Error(
        'This is taking much longer than expected. The database may be very large or slow to reach -- try again in a bit.',
      )
    }
    onProcessing?.()
    await new Promise((resolve) => setTimeout(resolve, POLL_INTERVAL_MS))
  }
}

/**
 * Fetches the calculated report from the backend
 * (api/routes/calculated_report.py), which computes it live from the
 * registered database or uploaded file. The first request for a given
 * source (or a forced refresh) kicks off schema discovery + the full
 * calculation chain in the background; this transparently polls until
 * it's ready rather than holding one long HTTP request open. There is no
 * local mock fallback: if the backend is unreachable or no source is
 * configured yet, this throws so the UI can show a real
 * "no data source connected" state instead of fabricated numbers.
 */
export async function getCalculatedReport(
  filters: CalculatedReportFilters = {},
  onProcessing?: () => void,
): Promise<CalculatedReportResponse> {
  const data = await pollUntilDone<ProcessingResponse | DoneReportResponse>(async () => {
    const response = await client.get<ProcessingResponse | DoneReportResponse>(CALCULATED_REPORT_ENDPOINT, {
      params: {
        store: filters.store || undefined,
        sku: filters.sku || undefined,
        oos_only: filters.oosOnly || undefined,
      },
    })
    return response.data
  }, onProcessing)
  const { status: _status, ...report } = data as DoneReportResponse
  return report
}

export async function getRowLineage(row: CalculatedReportRow, onProcessing?: () => void): Promise<RowLineage> {
  const data = await pollUntilDone<ProcessingResponse | DoneLineageResponse>(async () => {
    const response = await client.get<ProcessingResponse | DoneLineageResponse>(
      `${CALCULATED_REPORT_ENDPOINT}/${row.calculation_id}/lineage`,
    )
    return response.data
  }, onProcessing)
  const { status: _status, ...lineage } = data as DoneLineageResponse
  return lineage
}
