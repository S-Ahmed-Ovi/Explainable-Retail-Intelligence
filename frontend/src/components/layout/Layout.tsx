import { useRef, useState, type ReactNode } from 'react'
import Navbar from './Navbar'
import Sidebar, { type SectionKey } from './Sidebar'

interface LayoutProps {
  active: SectionKey
  onSelect: (key: SectionKey) => void
  backendOnline: boolean | null
  children: ReactNode
}

export default function Layout({ active, onSelect, backendOnline, children }: LayoutProps) {
  const [sidebarOpen, setSidebarOpen] = useState(false)
  const [collapsed, setCollapsed] = useState(false)
  const mainRef = useRef<HTMLElement>(null)

  return (
    <div className="flex h-screen overflow-hidden bg-slate-50">
      <Sidebar
        active={active}
        onSelect={onSelect}
        open={sidebarOpen}
        onClose={() => setSidebarOpen(false)}
        collapsed={collapsed}
        onToggleCollapse={() => setCollapsed((c) => !c)}
      />
      {/* relative: required so the absolutely-positioned Navbar below anchors
          to this column, not the whole viewport. */}
      <div className="relative flex min-w-0 flex-1 flex-col">
        <Navbar
          backendOnline={backendOnline}
          onToggleSidebar={() => setSidebarOpen(true)}
          scrollContainerRef={mainRef}
        />
        {/* pt-16 is a CONSTANT offset matching the Navbar's h-16. It never
            changes when the header hides/shows, so content is always pushed
            below it and never overlaps — this is what was missing before. */}
        <main ref={mainRef} className="flex-1 overflow-y-auto overflow-x-hidden pt-16">
          <div className="mx-auto max-w-7xl px-4 py-6 sm:px-6 lg:px-8">{children}</div>
        </main>
      </div>
    </div>
  )
}