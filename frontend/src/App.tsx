import { useEffect, useState } from 'react'
import Layout from './components/layout/Layout'
import Dashboard from './pages/Dashboard'
import DatabaseConnections from './components/settings/DatabaseConnections'
import SystemHealthPanel from './components/settings/SystemHealthPanel'
import type { SectionKey } from './components/layout/Sidebar'
import { checkBackendHealth, HEALTH_ENDPOINT, ASK_ENDPOINT } from './services/api'

export default function App() {
  const [section, setSection] = useState<SectionKey>('dashboard')
  const [backendOnline, setBackendOnline] = useState<boolean | null>(null)
  const [pendingQuestion, setPendingQuestion] = useState<string | null>(null)

  useEffect(() => {
    let mounted = true
    const check = async () => {
      const online = await checkBackendHealth()
      if (mounted) setBackendOnline(online)
    }
    check()
    const interval = setInterval(check, 30000)
    return () => {
      mounted = false
      clearInterval(interval)
    }
  }, [])

  if (section === 'settings') {
    return (
      <Layout active={section} onSelect={setSection} backendOnline={backendOnline}>
        <div className="space-y-6">
          <div className="animate-fade-in rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
            <h2 className="text-lg font-semibold text-slate-900">Settings</h2>
            <div className="mt-4 space-y-3 text-sm">
              <div className="flex items-center justify-between border-b border-slate-100 pb-3">
                <span className="text-slate-500">API Base URL</span>
                <span className="font-mono font-medium text-slate-700">
                  {import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000'}
                </span>
              </div>
              <div className="flex items-center justify-between border-b border-slate-100 pb-3">
                <span className="text-slate-500">Ask Endpoint</span>
                <span className="font-mono font-medium text-slate-700">{ASK_ENDPOINT}</span>
              </div>
              <div className="flex items-center justify-between border-b border-slate-100 pb-3">
                <span className="text-slate-500">Health Endpoint</span>
                <span className="font-mono font-medium text-slate-700">{HEALTH_ENDPOINT}</span>
              </div>
              <div className="flex items-center justify-between">
                <span className="text-slate-500">Backend Status</span>
                <span className={backendOnline ? 'font-medium text-emerald-600' : 'font-medium text-red-600'}>
                  {backendOnline === null ? 'Checking...' : backendOnline ? 'Connected' : 'Offline'}
                </span>
              </div>
            </div>
          </div>

          <DatabaseConnections />

          <div className="animate-fade-in rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
            <h2 className="text-lg font-semibold text-slate-900">Backend Components</h2>
            <p className="mt-1 text-xs text-slate-500">
              Live status of each retrieval/reasoning source, read directly from the backend.
            </p>
            <div className="mt-4">
              <SystemHealthPanel />
            </div>
          </div>
        </div>
      </Layout>
    )
  }

  return (
    <Layout active={section} onSelect={setSection} backendOnline={backendOnline}>
      <Dashboard
        section={section}
        pendingQuestion={pendingQuestion}
        onQuestionHandled={() => setPendingQuestion(null)}
        onNavigate={setSection}
      />
    </Layout>
  )
}
