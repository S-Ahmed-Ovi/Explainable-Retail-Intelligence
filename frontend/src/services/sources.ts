import axios from 'axios'
import type { SourceInfo, SqlSourceInput, NoSqlSourceInput } from '../types/sources'
import type { ApiError } from '../types/api'

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000'

const client = axios.create({
  baseURL: API_BASE_URL,
  timeout: 30_000,
  headers: { Accept: 'application/json' },
})

function toApiError(error: unknown, fallback: string): ApiError {
  if (axios.isAxiosError(error)) {
    if (!error.response) {
      return { message: 'Unable to reach the backend. Please make sure the API is running.' }
    }
    const detail = (error.response.data as { detail?: unknown } | undefined)?.detail
    return {
      message: (typeof detail === 'string' && detail) || fallback,
      status: error.response.status,
      detail,
    }
  }
  return { message: fallback }
}

export async function createProject(projectId: string): Promise<void> {
  try {
    await client.post(`/api/v1/projects/${encodeURIComponent(projectId)}`)
  } catch (error) {
    throw toApiError(error, `Could not create project "${projectId}".`)
  }
}

export async function listSources(projectId: string): Promise<SourceInfo[]> {
  try {
    const res = await client.get<{ sources: SourceInfo[] }>(
      `/api/v1/projects/${encodeURIComponent(projectId)}/sources`,
    )
    return res.data.sources
  } catch (error) {
    throw toApiError(error, `Could not load data sources for "${projectId}".`)
  }
}

export async function addSqlSource(projectId: string, body: SqlSourceInput): Promise<void> {
  try {
    await client.post(`/api/v1/projects/${encodeURIComponent(projectId)}/sources/sql`, body)
  } catch (error) {
    throw toApiError(error, 'Could not connect to that database. Check the connection details and try again.')
  }
}

export async function addNoSqlSource(projectId: string, body: NoSqlSourceInput): Promise<void> {
  try {
    await client.post(`/api/v1/projects/${encodeURIComponent(projectId)}/sources/nosql`, body)
  } catch (error) {
    throw toApiError(error, 'Could not connect to that database. Check the connection details and try again.')
  }
}

export async function removeSource(projectId: string, sourceName: string): Promise<void> {
  try {
    await client.delete(
      `/api/v1/projects/${encodeURIComponent(projectId)}/sources/${encodeURIComponent(sourceName)}`,
    )
  } catch (error) {
    throw toApiError(error, `Could not remove data source "${sourceName}".`)
  }
}

export async function uploadFile(projectId: string, file: File): Promise<void> {
  const form = new FormData()
  form.append('file', file)
  try {
    await client.post(`/api/v1/projects/${encodeURIComponent(projectId)}/uploads`, form, {
      headers: { 'Content-Type': 'multipart/form-data' },
    })
  } catch (error) {
    throw toApiError(error, `Could not upload "${file.name}".`)
  }
}

export async function listUploads(projectId: string): Promise<string[]> {
  try {
    const res = await client.get<{ uploads: string[] }>(
      `/api/v1/projects/${encodeURIComponent(projectId)}/uploads`,
    )
    return res.data.uploads
  } catch (error) {
    throw toApiError(error, 'Could not load uploaded files.')
  }
}

/**
 * Turns an uploaded file straight into a real, queryable table -- creating
 * a self-contained local database automatically if the project has no
 * database connected yet -- and makes it the active source immediately.
 * No external database, and no manual .env/default-source configuration,
 * is required for this to work.
 */
export async function useUpload(projectId: string, filename: string): Promise<{ table: string; rows_written: number }> {
  try {
    const res = await client.post(
      `/api/v1/projects/${encodeURIComponent(projectId)}/uploads/${encodeURIComponent(filename)}/use`,
    )
    return res.data
  } catch (error) {
    throw toApiError(error, `Could not use "${filename}" as a data source.`)
  }
}

export async function getActiveSource(): Promise<{ project_id: string | null; source_name: string | null }> {
  try {
    const res = await client.get('/api/v1/active')
    return res.data
  } catch (error) {
    throw toApiError(error, 'Could not load the active data source.')
  }
}
