import type { ReactNode } from 'react'
import { ArrowDownRight, ArrowUpRight, Minus } from 'lucide-react'

interface MetricCardProps {
  label: string
  value: string
  icon: ReactNode
  trend?: 'up' | 'down' | 'flat'
  accent?: 'neutral' | 'positive' | 'negative'
  caption?: string | null
}

export default function MetricCard({ label, value, icon, trend, accent = 'neutral', caption }: MetricCardProps) {
  const accentClasses = {
    neutral: 'text-slate-900',
    positive: 'text-emerald-600',
    negative: 'text-red-600',
  }[accent]

  const trendIcon =
    trend === 'up' ? (
      <ArrowUpRight size={14} className="text-emerald-600" />
    ) : trend === 'down' ? (
      <ArrowDownRight size={14} className="text-red-600" />
    ) : trend === 'flat' ? (
      <Minus size={14} className="text-slate-400" />
    ) : null

  return (
    <div className="group animate-slide-up rounded-xl border border-slate-200 bg-white p-5 shadow-sm transition-all hover:-translate-y-0.5 hover:shadow-md">
      <div className="flex items-center justify-between">
        <p className="text-xs font-medium uppercase tracking-wide text-slate-400">{label}</p>
        <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-slate-50 text-slate-500 group-hover:bg-brand-50 group-hover:text-brand-600">
          {icon}
        </div>
      </div>
      <div className="mt-3 flex items-center gap-1.5">
        <p className={`text-2xl font-bold tracking-tight ${accentClasses}`}>{value}</p>
        {trendIcon}
      </div>
      {caption && <p className="mt-1.5 text-xs text-slate-400">{caption}</p>}
    </div>
  )
}
