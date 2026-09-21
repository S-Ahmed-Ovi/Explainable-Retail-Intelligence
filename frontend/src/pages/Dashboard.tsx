import { useEffect } from 'react'
import QuestionInput from '../components/analyst/QuestionInput'
import ProcessingState from '../components/analyst/ProcessingState'
import EmptyState from '../components/common/EmptyState'
import ErrorState from '../components/common/ErrorState'
import ExecutiveAnswer from '../components/executive/ExecutiveAnswer'
import MetricsGrid from '../components/metrics/MetricsGrid'
import DiagnosisCard from '../components/root-cause/DiagnosisCard'
import RecommendedActions from '../components/root-cause/RecommendedActions'
import EvidenceExplorer from '../components/evidence/EvidenceExplorer'
import CalculationTrace from '../components/calculations/CalculationTrace'
import CalculatedReport from '../components/calculated-report/CalculatedReport'
import ValidationPanel from '../components/validation/ValidationPanel'
import AIExplanation from '../components/explanation/AIExplanation'
import AnalysisDetails from '../components/analysis/AnalysisDetails'
import AnswerChart from '../components/analysis/AnswerChart'
import AnswerTable from '../components/analysis/AnswerTable'
import DataGapNotice from '../components/analysis/DataGapNotice'
import ProjectOverview from '../components/dashboard/ProjectOverview'
import { useAskQuestion } from '../hooks/useAskQuestion'
import type { SectionKey } from '../components/layout/Sidebar'

interface DashboardProps {
  section: SectionKey
  pendingQuestion: string | null
  onQuestionHandled: () => void
  onNavigate: (key: SectionKey) => void
}

export default function Dashboard({ section, pendingQuestion, onQuestionHandled, onNavigate }: DashboardProps) {
  const { loading, response, error, stageIndex, ask, reset } = useAskQuestion()

  useEffect(() => {
    if (pendingQuestion) {
      ask(pendingQuestion)
      onQuestionHandled()
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [pendingQuestion])

  // The Dashboard's home view is a real project overview (system health,
  // headline numbers, quick links) — not another copy of the search box,
  // which now lives only on the dedicated AI Analyst page.
  if (section === 'dashboard') {
    return <ProjectOverview onNavigate={onNavigate} />
  }

  const showAnalyst = section === 'analyst'
  const showAnalysis = section === 'analysis'
  const showEvidence = section === 'evidence'
  const showCalculations = section === 'calculations'
  const showCalculatedReport = section === 'calculated-report'
  // Validation is folded into the Analysis page (in addition to its own
  // dedicated sidebar entry) so a reviewer sees the integrity checks
  // alongside the root cause and explanation, not only on a separate tab.
  const showValidation = section === 'validation' || section === 'analysis'

  const hasResult = !!response && !loading

  return (
    <div className="space-y-6 pb-10">
      {showAnalyst && <QuestionInput loading={loading} onSubmit={ask} />}

      {loading && <ProcessingState stageIndex={stageIndex} />}

      {error && !loading && <ErrorState error={error} onRetry={reset} />}

      {!hasResult && !loading && !error && showAnalyst && <EmptyState onExampleClick={ask} />}

      {showCalculatedReport && <CalculatedReport />}

      {hasResult && (
        <>
          <ExecutiveAnswer response={response} />

          {/* Only the cards the backend chose for THIS question. */}
          <MetricsGrid cards={response.answer_view?.metric_cards} />

          <DataGapNotice gap={response.answer_view?.data_gaps} />

          {(showAnalyst || showAnalysis) && <DiagnosisCard diagnosis={response.answer_view?.diagnosis} />}

          {(showAnalyst || showAnalysis) && <AnswerChart chart={response.answer_view?.chart} />}

          {(showAnalyst || showAnalysis) && <AnswerTable table={response.answer_view?.table} />}

          {showAnalysis && response.answer_view?.diagnosis?.status === 'analyzed' && (
            <RecommendedActions response={response} />
          )}

          {showEvidence && (
            <EvidenceExplorer
              evidencePackage={response.evidence_package ?? response.analysis?.evidence_package}
              retrieval={response.analysis?.retrieval}
              evidenceList={response.evidence}
            />
          )}

          {showCalculations && <CalculationTrace steps={response.calculation_trace} />}

          {showValidation && <ValidationPanel validation={response.validation ?? response.analysis?.validation} />}

          {showAnalysis && <AIExplanation explanation={response.explanation ?? response.analysis?.explanation} />}

          {showAnalysis && <AnalysisDetails analysis={response.analysis} />}
        </>
      )}
    </div>
  )
}
