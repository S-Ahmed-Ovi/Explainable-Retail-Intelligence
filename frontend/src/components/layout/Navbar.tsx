import { useEffect, useRef, useState } from 'react'
import { Menu, Wifi, WifiOff } from 'lucide-react'
import { ASK_ENDPOINT } from '../../services/api'
import Logo from '../common/Logo'
import { branding } from '../../config/branding'

interface NavbarProps {
  backendOnline: boolean | null
  onToggleSidebar: () => void
  scrollContainerRef: React.RefObject<HTMLElement>
}

export default function Navbar({ backendOnline, onToggleSidebar, scrollContainerRef }: NavbarProps) {
  const [hidden, setHidden] = useState(false)
  const lastScrollY = useRef(0)

  useEffect(() => {
    const el = scrollContainerRef.current
    if (!el) return

    const handleScroll = () => {
      const currentY = el.scrollTop

      // If there is nothing to scroll (short page), never hide the header.
      const canScroll = el.scrollHeight > el.clientHeight + 4
      if (!canScroll) {
        setHidden(false)
        lastScrollY.current = currentY
        return
      }

      const delta = currentY - lastScrollY.current

      if (currentY <= 8) {
        setHidden(false)
      } else if (delta > 4) {
        setHidden(true)
      } else if (delta < -4) {
        setHidden(false)
      }
      lastScrollY.current = currentY
    }

    el.addEventListener('scroll', handleScroll, { passive: true })
    return () => el.removeEventListener('scroll', handleScroll)
  }, [scrollContainerRef])

  return (
    // Positioned `absolute` (NOT sticky) so hiding/showing it never changes the
    // scrollable content's box size (that was the cause of both the "empty gap"
    // and the "flicker" bugs). The parent column in Layout.tsx must have
    // `position: relative`, and <main> must reserve a constant `pt-16` so
    // content is never actually hidden underneath this bar.
    // Background is fully solid (no /90 opacity, no blur) so even a
    // misalignment never looks like ghosted/overlapping text.
    <header
      className={`absolute inset-x-0 top-0 z-30 flex h-16 items-center justify-between border-b border-slate-200 bg-white px-4 transition-transform duration-300 ease-in-out sm:px-6 ${
        hidden ? '-translate-y-full' : 'translate-y-0'
      }`}
    >
      <div className="flex min-w-0 items-center gap-3">
        <button
          onClick={onToggleSidebar}
          className="rounded-lg p-2 text-slate-500 hover:bg-slate-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand-400 lg:hidden"
          aria-label="Open menu"
        >
          <Menu size={20} />
        </button>

        <div className="flex min-w-0 items-center gap-2.5">
          <Logo size={18} />
          <div className="min-w-0 leading-tight">
            <p className="truncate text-sm font-semibold tracking-tight text-slate-900 sm:text-base">
              {branding.appName}
            </p>
            <p className="hidden truncate text-xs text-slate-500 sm:block">{branding.tagline}</p>
          </div>
        </div>
      </div>

      <div className="flex shrink-0 items-center gap-2 sm:gap-3">
        <div className="hidden text-right text-xs text-slate-400 lg:block">
          <p className="font-mono">API: {ASK_ENDPOINT}</p>
        </div>
        <div
          className={`flex items-center gap-1.5 rounded-full border px-2.5 py-1.5 text-xs font-medium sm:gap-2 sm:px-3 ${
            backendOnline === null
              ? 'border-slate-200 bg-slate-50 text-slate-500'
              : backendOnline
                ? 'border-emerald-200 bg-emerald-50 text-emerald-700'
                : 'border-red-200 bg-red-50 text-red-700'
          }`}
          role="status"
        >
          <span className="relative flex h-2 w-2 shrink-0">
            {backendOnline && (
              <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-emerald-400 opacity-75" />
            )}
            <span
              className={`relative inline-flex h-2 w-2 rounded-full ${
                backendOnline === null ? 'bg-slate-400' : backendOnline ? 'bg-emerald-500' : 'bg-red-500'
              }`}
            />
          </span>
          <span className="hidden sm:inline">
            {backendOnline === null ? (
              'Checking...'
            ) : backendOnline ? (
              <span className="flex items-center gap-1">
                <Wifi size={13} /> Backend Connected
              </span>
            ) : (
              <span className="flex items-center gap-1">
                <WifiOff size={13} /> Backend Offline
              </span>
            )}
          </span>
        </div>
      </div>
    </header>
  )
}