import { Boxes, DollarSign, Hash, Package, Percent, ShieldCheck, TrendingDown, TrendingUp, Type } from 'lucide-react'
import type { ReactNode } from 'react'
import MetricCard from './MetricCard'
import type { MetricCardData } from '../../types/api'
import { formatValue } from '../../utils/format'

function iconFor(card: MetricCardData): ReactNode {
  if (card.key === 'osa') return <ShieldCheck size={16} />
  if (card.key === 'products_sold') return <Package size={16} />
  if (card.key === 'units_sold' || card.format === 'units') return <Boxes size={16} />
  if (card.format.startsWith('currency')) return <DollarSign size={16} />
  if (card.format.startsWith('percent')) return <Percent size={16} />
  if (card.format === 'units_signed') return card.trend === 'down' ? <TrendingDown size={16} /> : <TrendingUp size={16} />
  if (card.format === 'text') return <Type size={16} />
  return <Hash size={16} />
}

/**
 * Renders EXACTLY the cards the backend chose for this question
 * (answer_view.metric_cards). It has no built-in set of "sales" cards, so a
 * units / revenue / OSA question can never show unrelated sales-change figures.
 */
export default function MetricsGrid({ cards }: { cards: MetricCardData[] | null | undefined }) {
  if (!cards || cards.length === 0) return null

  const cols =
    cards.length >= 4 ? 'lg:grid-cols-4' : cards.length === 3 ? 'lg:grid-cols-3' : cards.length === 2 ? 'lg:grid-cols-2' : 'lg:grid-cols-1'

  return (
    <div className={`grid grid-cols-1 gap-4 sm:grid-cols-2 ${cols}`} data-testid="metric-cards">
      {cards.map((card) => (
        <MetricCard
          key={card.key}
          label={card.label}
          value={formatValue(card.value, card.format)}
          icon={iconFor(card)}
          trend={card.trend ?? undefined}
          accent={card.accent ?? 'neutral'}
          caption={card.caption}
        />
      ))}
    </div>
  )
}
