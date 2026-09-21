import {
  LayoutDashboard,
  Sparkles,
  BarChart3,
  Library,
  Calculator,
  Table2,
  Settings,
  X,
  Menu,
  type LucideIcon,
} from 'lucide-react'
import Logo from '../common/Logo'
import { branding } from '../../config/branding'

export type SectionKey =
  | 'dashboard'
  | 'analyst'
  | 'analysis'
  | 'evidence'
  | 'calculations'
  | 'calculated-report'
  | 'validation'
  | 'settings'

interface SidebarProps {
  active: SectionKey
  onSelect: (key: SectionKey) => void
  open: boolean
  onClose: () => void
  collapsed: boolean
  onToggleCollapse: () => void
}

// NOTE: "validation" is intentionally NOT listed here as its own nav
// item. The validation checks it used to show on a separate tab are
// already surfaced inline inside the Analysis page (see
// pages/Dashboard.tsx's `showValidation` / <ValidationPanel />), so a
// standalone sidebar entry was redundant with what the Analysis page
// already shows. The 'validation' SectionKey, its data, and the
// ValidationPanel component are all still fully functional -- only
// this duplicate navigation entry is hidden.
const items: { key: SectionKey; label: string; icon: LucideIcon }[] = [
  { key: 'dashboard', label: 'Dashboard', icon: LayoutDashboard },
  { key: 'analyst', label: 'AI Analyst', icon: Sparkles },
  { key: 'analysis', label: 'Analysis', icon: BarChart3 },
  { key: 'evidence', label: 'Evidence', icon: Library },
  { key: 'calculations', label: 'Calculations', icon: Calculator },
  { key: 'calculated-report', label: 'Calculated Report', icon: Table2 },
  { key: 'settings', label: 'Settings', icon: Settings },
]

export default function Sidebar({ active, onSelect, open, onClose, collapsed, onToggleCollapse }: SidebarProps) {
  return (
    <>
      {open && (
        <div
          className="fixed inset-0 z-40 bg-slate-900/40 backdrop-blur-sm lg:hidden"
          onClick={onClose}
          aria-hidden="true"
        />
      )}

      <aside
        className={`fixed inset-y-0 left-0 z-50 flex shrink-0 transform flex-col bg-slate-900 text-slate-200 transition-[transform,width] duration-300 ease-in-out lg:static lg:translate-x-0 ${
          open ? 'translate-x-0' : '-translate-x-full'
        } ${collapsed ? 'w-[76px]' : 'w-64'}`}
      >
        {/* Desktop header: hamburger + brand (hidden label when collapsed) */}
        <div className="hidden h-16 items-center gap-3 border-b border-slate-800 px-4 lg:flex">
          <button
            onClick={onToggleCollapse}
            aria-label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
            title={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
            className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg text-slate-300 hover:bg-slate-800 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand-400"
          >
            <Menu size={19} />
          </button>
          {!collapsed && (
            <span className="truncate text-sm font-semibold text-white">{branding.appName}</span>
          )}
        </div>

        {/* Mobile header */}
        <div className="flex h-16 items-center justify-between px-5 lg:hidden">
          <div className="flex items-center gap-2.5">
            <Logo size={18} />
            <span className="text-sm font-semibold text-white">{branding.appName}</span>
          </div>
          <button
            onClick={onClose}
            aria-label="Close menu"
            className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-800 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand-400"
          >
            <X size={18} />
          </button>
        </div>

        <nav className="flex-1 space-y-1 px-3 py-6">
          {items.map(({ key, label, icon: Icon }) => {
            const isActive = active === key
            return (
              <button
                key={key}
                onClick={() => {
                  onSelect(key)
                  onClose()
                }}
                title={collapsed ? label : undefined}
                aria-label={label}
                aria-current={isActive ? 'page' : undefined}
                className={`group flex w-full items-center gap-3 rounded-lg px-3.5 py-2.5 text-sm font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand-400 ${
                  collapsed ? 'justify-center' : ''
                } ${
                  isActive
                    ? 'bg-brand-600 text-white'
                    : 'text-slate-400 hover:bg-slate-800/70 hover:text-slate-100'
                }`}
              >
                <Icon size={18} className="shrink-0" />
                {!collapsed && <span className="truncate">{label}</span>}
              </button>
            )
          })}
        </nav>

        {!collapsed && (
          <div className="border-t border-slate-800 px-5 py-4 text-xs text-slate-500">
            <p className="font-medium text-slate-400">{branding.appName}</p>
            <p>v1.0.0 · Enterprise Edition</p>
          </div>
        )}
      </aside>
    </>
  )
}
