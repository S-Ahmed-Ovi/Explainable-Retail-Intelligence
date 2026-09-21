import { useEffect, useState } from 'react'
import { fetchSystemHealth, type SystemHealthReport } from '../../services/api'

function StatusDot({ ok }: { ok: boolean }) {
  return (
    <span
      className={`inline-block h-2.5 w-2.5 rounded-full ${ok ? 'bg-emerald-500' : 'bg-amber-500'}`}
      aria-hidden
    />
  )
}

/**
 * Surfaces the real, per-component backend status from GET /health/system:
 * whether Neo4j is a live connection or the local JSON fallback, whether
 * the vector embedding index is built, and the calculation engine.
 *
 * Deliberately does NOT show a generic green "All systems operational" --
 * a fallback graph store is a legitimate, working state (see backend audit
 * notes), just not the same as a live Neo4j connection, so this shows both
 * honestly rather than collapsing them into one indicator.
 */
export default function SystemHealthPanel() {
  const [report, setReport] = useState<SystemHealthReport | null>(null)
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    let mounted = true
    fetchSystemHealth().then((data) => {
      if (mounted) {
        setReport(data)
        setLoading(false)
      }
    })
    return () => {
      mounted = false
    }
  }, [])

  if (loading) {
    return <div className="text-sm text-slate-400">Checking backend components...</div>
  }

  if (!report) {
    return (
      <div className="text-sm text-slate-400">
        Could not reach /health/system. Is the FastAPI backend running?
      </div>
    )
  }

  const neo4j = report.components.neo4j
  const vector = report.components.vector
  const calc = report.components.calculation_engine

  return (
    <div className="space-y-3 text-sm">
      <div className="flex items-center justify-between border-b border-slate-100 pb-3">
        <div className="flex items-center gap-2">
          <StatusDot ok={neo4j?.status === 'connected'} />
          <span className="text-slate-700">Knowledge Graph</span>
        </div>
        <span className="font-mono text-xs text-slate-500">
          {neo4j?.status === 'connected'
            ? 'Neo4j (live)'
            : neo4j?.status === 'fallback_json'
              ? 'Local JSON fallback (no live Neo4j reachable)'
              : String(neo4j?.status ?? 'unknown')}
        </span>
      </div>

      <div className="flex items-center justify-between border-b border-slate-100 pb-3">
        <div className="flex items-center gap-2">
          <StatusDot ok={vector?.status === 'ready'} />
          <span className="text-slate-700">Vector Retrieval</span>
        </div>
        <span className="font-mono text-xs text-slate-500">
          {vector?.status === 'ready'
            ? `${String((vector as Record<string, unknown>)?.method ?? 'embedding')} · ${String(
                (vector as Record<string, unknown>)?.document_count ?? '?',
              )} docs`
            : String(vector?.status ?? 'unknown')}
        </span>
      </div>

      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2">
          <StatusDot ok={calc?.status === 'ready'} />
          <span className="text-slate-700">Calculation Engine</span>
        </div>
        <span className="font-mono text-xs text-slate-500">{String(calc?.status ?? 'unknown')}</span>
      </div>

      {neo4j?.status !== 'connected' && (
        <p className="mt-2 rounded-lg bg-amber-50 p-3 text-xs text-amber-700">
          Graph evidence is currently served from a local file, not a live Neo4j database.
          Answers are still correct, but graph relationships won't survive a fresh clone and
          won't scale to large graphs. Run <code className="font-mono">docker compose up -d</code>{' '}
          from the repo root and refresh to connect a real Neo4j instance — see README.md.
        </p>
      )}
    </div>
  )
}
