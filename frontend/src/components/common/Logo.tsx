import { useState } from 'react'
import { BrainCircuit, Sparkles, BarChart3, Boxes } from 'lucide-react'
import { branding } from '../../config/branding'

const ICONS = { BrainCircuit, Sparkles, BarChart3, Boxes }

interface LogoProps {
  size?: number
  className?: string
}

export default function Logo({ size = 20, className = '' }: LogoProps) {
  const [imgFailed, setImgFailed] = useState(false)
  const { logo } = branding
  const boxSize = size + 18

  const showImage = logo.type === 'image' && !imgFailed

  return (
    <div
      className={`flex shrink-0 items-center justify-center rounded-xl bg-brand-600 text-white ${className}`}
      style={{ width: boxSize, height: boxSize }}
    >
      {showImage ? (
        <img
          src={logo.value}
          alt={logo.alt || branding.appName}
          width={size}
          height={size}
          className="rounded-md object-contain"
          onError={() => setImgFailed(true)}
        />
      ) : (
        (() => {
          const Icon = ICONS[(logo.type === 'icon' ? logo.value : 'BrainCircuit') as keyof typeof ICONS] || BrainCircuit
          return <Icon size={size} />
        })()
      )}
    </div>
  )
}
