import axios, { AxiosError } from 'axios'
import type { AskRequest, AskResponse, ApiError } from '../types/api'

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000'
export const ASK_ENDPOINT = '/api/v1/ask'

const client = axios.create({
  baseURL: API_BASE_URL,
  // First-time evidence retrieval for a question can trigger the same
  // background ingestion the calculated report uses; this only needs to
  // cover it, not a fixed processing budget, since /ask reuses whatever
  // has already been computed (report_cache) if the report page was
  // opened first, and otherwise blocks until that computation finishes.
  timeout: 180_000,
  headers: {
    'Content-Type': 'application/json',
    Accept: 'application/json',
  },
})

function toApiError(error: unknown): ApiError {
  if (axios.isAxiosError(error)) {
    const err = error as AxiosError<{ detail?: unknown; message?: string }>

    if (!err.response) {
      return {
        message:
          'Unable to connect to the Retail Intelligence backend. Please make sure FastAPI is running on port 8000.',
      }
    }

    const status = err.response.status
    const data = err.response.data

    if (status === 422) {
      return {
        message: 'The question could not be processed. Please rephrase and try again.',
        status,
        detail: data?.detail,
      }
    }

    if (status === 500) {
      return {
        message: 'The Retail Intelligence backend encountered an internal error.',
        status,
        detail: data?.detail,
      }
    }

    // FastAPI puts the human-readable reason in `detail` (e.g. "Access denied
    // for user 'root'. Check the username and password."). It used to be
    // dropped, leaving only "Request failed with status 400."
    const detailText = typeof data?.detail === 'string' && data.detail ? data.detail : null

    return {
      message:
        (typeof data?.message === 'string' && data.message) || detailText || `Request failed with status ${status}.`,
      status,
      detail: data?.detail,
    }
  }

  return { message: 'An unexpected error occurred. Please try again.' }
}

export async function askQuestion(question: string): Promise<AskResponse> {
  const trimmed = question.trim()
  if (!trimmed) {
    throw { message: 'Please enter a question before asking the analyst.' } as ApiError
  }

  try {
    const payload: AskRequest = { question: trimmed }
    const response = await client.post<AskResponse>(ASK_ENDPOINT, payload)
    return response.data
  } catch (error) {
    throw toApiError(error)
  }
}

export const HEALTH_ENDPOINT = '/health'
export const SYSTEM_HEALTH_ENDPOINT = '/health/system'

export interface SystemHealthComponent {
  status: string
  [key: string]: unknown
}

export interface SystemHealthReport {
  components: Record<string, SystemHealthComponent>
}

export async function fetchSystemHealth(): Promise<SystemHealthReport | null> {
  try {
    const response = await client.get<SystemHealthReport>(SYSTEM_HEALTH_ENDPOINT, { timeout: 8000 })
    return response.data
  } catch {
    return null
  }
}

export async function checkBackendHealth(): Promise<boolean> {
  // Primary: dedicated health endpoint.
  try {
    await client.get(HEALTH_ENDPOINT, { timeout: 4000 })
    return true
  } catch {
    // Fallbacks for backends that don't expose /health.
    try {
      await client.get('/', { timeout: 4000 })
      return true
    } catch {
      try {
        await client.get('/docs', { timeout: 4000 })
        return true
      } catch {
        return false
      }
    }
  }
}

export { API_BASE_URL }
