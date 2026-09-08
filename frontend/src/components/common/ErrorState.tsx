import { useState } from 'react'
import { AlertTriangle, RefreshCw } from 'lucide-react'
import type { ApiError } from '../../types/api'
import { ToggleLink } from './Accordion'

export default function ErrorState({ error, onRetry }: { error: ApiError; onRetry?: () => void }) {
  const [showTechnical, setShowTechnical] = useState(false)
  const isOffline = !error.status

  return (
    <div className="animate-fade-in flex flex-col items-center gap-3 rounded-xl border border-red-200 bg-red-50 px-6 py-10 text-center">
      <div className="flex h-12 w-12 items-center justify-center rounded-full bg-red-100 text-red-600">
        <AlertTriangle size={24} />
      </div>
      <p className="text-base font-semibold text-red-800">{isOffline ? 'Backend Offline' : 'Something went wrong'}</p>
      <p className="max-w-md text-sm text-red-700">{error.message}</p>

      {onRetry && (
        <button
          onClick={onRetry}
          className="mt-1 flex min-h-[40px] items-center gap-2 rounded-lg border border-red-300 bg-white px-4 py-2 text-sm font-medium text-red-700 hover:bg-red-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-red-400"
        >
          <RefreshCw size={15} /> Retry Connection
        </button>
      )}

      {(typeof error.status === 'number' || !!error.detail) && (
        <div className="mt-1">
          <ToggleLink
            open={showTechnical}
            onToggle={() => setShowTechnical((s) => !s)}
            openLabel="Hide technical details"
            closedLabel="Show technical details"
          />
        </div>
      )}

      {showTechnical && (
        <div className="mt-1 w-full max-w-md rounded-lg border border-red-200 bg-white p-3 text-left">
          {typeof error.status === 'number' && (
            <p className="text-xs text-slate-500">
              Status code: <span className="font-mono">{error.status}</span>
            </p>
          )}
          {!!error.detail && (
            <pre className="mt-1 max-h-40 overflow-auto text-xs text-slate-500">
              {typeof error.detail === 'string' ? error.detail : JSON.stringify(error.detail, null, 2)}
            </pre>
          )}
        </div>
      )}
    </div>
  )
}
