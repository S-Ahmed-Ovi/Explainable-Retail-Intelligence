import { DollarSign, TrendingDown, TrendingUp, Percent } from 'lucide-react'
import MetricCard from './MetricCard'
import type { SupportingMetrics } from '../../types/api'
import { formatCurrency, formatPercent } from '../../utils/format'

export default function MetricsGrid({ metrics }: { metrics: SupportingMetrics | null | undefined }) {
  if (!metrics) return null

  const change = metrics.sales_change ?? null
  const changePercent = metrics.sales_change_percent ?? null

  const changeTrend = change === null ? undefined : change > 0 ? 'up' : change < 0 ? 'down' : 'flat'
  const changeAccent = change === null ? 'neutral' : change > 0 ? 'positive' : change < 0 ? 'negative' : 'neutral'

  return (
    <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
      <MetricCard label="Current Sales" value={formatCurrency(metrics.sales)} icon={<DollarSign size={16} />} />
      <MetricCard
        label="Previous Sales"
        value={formatCurrency(metrics.previous_sales)}
        icon={<DollarSign size={16} />}
      />
      <MetricCard
        label="Sales Change"
        value={formatCurrency(change)}
        icon={change !== null && change < 0 ? <TrendingDown size={16} /> : <TrendingUp size={16} />}
        trend={changeTrend}
        accent={changeAccent as 'neutral' | 'positive' | 'negative'}
      />
      <MetricCard
        label="Sales Change %"
        value={formatPercent(changePercent)}
        icon={<Percent size={16} />}
        trend={changeTrend}
        accent={changeAccent as 'neutral' | 'positive' | 'negative'}
      />
    </div>
  )
}
