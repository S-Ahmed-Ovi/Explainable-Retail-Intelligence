import { CheckCircle2, AlertTriangle, XCircle, HelpCircle } from 'lucide-react'
import type { ValidationCheck as ValidationCheckType } from '../../types/api'
import { titleCase } from '../../utils/format'

export default function ValidationCheck({
  check,
  showMessage = true,
}: {
  check: ValidationCheckType
  showMessage?: boolean
}) {
  const status = (check.status || '').toLowerCase()
  const label = check.label || check.name || check.check || 'Check'

  const config =
    status === 'passed'
      ? { icon: CheckCircle2, color: 'text-emerald-500' }
      : status === 'warning'
        ? { icon: AlertTriangle, color: 'text-amber-500' }
        : status === 'failed'
          ? { icon: XCircle, color: 'text-red-500' }
          : { icon: HelpCircle, color: 'text-slate-400' }

  const Icon = config.icon

  return (
    <li className="flex items-start gap-2.5 py-1.5 text-sm">
      <Icon size={16} className={`mt-0.5 shrink-0 ${config.color}`} />
      <div>
        <span className="text-slate-700">{titleCase(label)}</span>
        {showMessage && check.message && (
          <p className="text-xs text-slate-400">{check.message}</p>
        )}
      </div>
    </li>
  )
}