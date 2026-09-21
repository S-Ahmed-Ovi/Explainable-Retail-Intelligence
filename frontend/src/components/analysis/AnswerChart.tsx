import { BarChart3 } from 'lucide-react'
import { Bar, BarChart, CartesianGrid, Cell, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import Section from '../common/Section'
import type { AnswerChartData } from '../../types/api'

const fmt = (unit: AnswerChartData['unit'], v: number, digits = 0) =>
  unit === 'currency'
    ? `$${v.toLocaleString(undefined, { maximumFractionDigits: digits === 0 ? 0 : 2 })}`
    : unit === 'percent'
      ? `${v.toLocaleString(undefined, { maximumFractionDigits: 1 })}%`
      : v.toLocaleString(undefined, { maximumFractionDigits: 1 })

/**
 * Chart of whatever series the backend chose for this question (units by date,
 * revenue by date, OSA by date, previous-vs-current). It no longer always draws
 * a "$" previous-vs-current sales chart.
 */
export default function AnswerChart({ chart }: { chart: AnswerChartData | null | undefined }) {
  if (!chart || chart.points.length === 0) return null
  const last = chart.points.length - 1

  return (
    <Section title={chart.title} icon={<BarChart3 size={18} />}>
      <div className="h-56 w-full" data-testid="answer-chart">
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={chart.points} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
            <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#e2e8f0" />
            <XAxis dataKey="label" tick={{ fontSize: 12, fill: '#64748b' }} axisLine={{ stroke: '#e2e8f0' }} tickLine={false} />
            <YAxis
              tick={{ fontSize: 12, fill: '#64748b' }}
              axisLine={false}
              tickLine={false}
              tickFormatter={(v: number) => fmt(chart.unit, v)}
              width={56}
            />
            <Tooltip
              formatter={(v: number) => [fmt(chart.unit, v, 2), chart.unit === 'units' ? 'Units' : chart.title]}
              contentStyle={{ borderRadius: 10, border: '1px solid #e2e8f0', fontSize: 12 }}
              cursor={{ fill: '#f8fafc' }}
            />
            <Bar dataKey="value" radius={[6, 6, 0, 0]} maxBarSize={64}>
              {chart.points.map((_, idx) => (
                <Cell key={idx} fill={idx === last ? '#4f46e5' : '#a5b4fc'} />
              ))}
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      </div>
    </Section>
  )
}
