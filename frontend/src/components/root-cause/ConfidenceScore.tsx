export default function ConfidenceScore({ confidence }: { confidence: number | null | undefined }) {
  const pct = confidence === null || confidence === undefined ? 0 : Math.round(confidence * 100)
  const hasValue = confidence !== null && confidence !== undefined

  const radius = 42
  const circumference = 2 * Math.PI * radius
  const offset = circumference - (pct / 100) * circumference

  const color = pct >= 70 ? '#059669' : pct >= 40 ? '#d97706' : '#dc2626'

  return (
    <div className="flex flex-col items-center">
      <div className="relative h-28 w-28">
        <svg viewBox="0 0 100 100" className="h-full w-full -rotate-90">
          <circle cx="50" cy="50" r={radius} fill="none" stroke="#e2e8f0" strokeWidth="8" />
          <circle
            cx="50"
            cy="50"
            r={radius}
            fill="none"
            stroke={color}
            strokeWidth="8"
            strokeLinecap="round"
            strokeDasharray={circumference}
            strokeDashoffset={hasValue ? offset : circumference}
            style={{ transition: 'stroke-dashoffset 0.8s ease-out' }}
          />
        </svg>
        <div className="absolute inset-0 flex flex-col items-center justify-center">
          <span className="text-2xl font-bold text-slate-900">{hasValue ? `${pct}%` : 'N/A'}</span>
        </div>
      </div>
      {/* Labeled "Potential Driver Confidence", not just "Confidence" --
          this score is confidence in the *potential-driver
          classification* (how likely this factor is a contributing
          driver), never proof that it is the confirmed root cause. */}
      <p className="mt-2 max-w-[7rem] text-center text-xs font-medium uppercase leading-tight tracking-wide text-slate-400">
        Potential Driver
        <br />
        Confidence
      </p>
    </div>
  )
}
