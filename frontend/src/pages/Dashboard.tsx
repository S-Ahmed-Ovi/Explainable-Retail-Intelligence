import { useEffect } from 'react'
import QuestionInput from '../components/analyst/QuestionInput'
import ProcessingState from '../components/analyst/ProcessingState'
import EmptyState from '../components/common/EmptyState'
import ErrorState from '../components/common/ErrorState'
import ExecutiveAnswer from '../components/executive/ExecutiveAnswer'
import MetricsGrid from '../components/metrics/MetricsGrid'
import RootCauseCard from '../components/root-cause/RootCauseCard'
import RecommendedActions from '../components/root-cause/RecommendedActions'
import EvidenceExplorer from '../components/evidence/EvidenceExplorer'
import CalculationTrace from '../components/calculations/CalculationTrace'
import ValidationPanel from '../components/validation/ValidationPanel'
import AIExplanation from '../components/explanation/AIExplanation'
import AnalysisDetails from '../components/analysis/AnalysisDetails'
import { useAskQuestion } from '../hooks/useAskQuestion'
import type { SectionKey } from '../components/layout/Sidebar'

interface DashboardProps {
  section: SectionKey
  pendingQuestion: string | null
  onQuestionHandled: () => void
}

export default function Dashboard({ section, pendingQuestion, onQuestionHandled }: DashboardProps) {
  const { loading, response, error, stageIndex, ask, reset } = useAskQuestion()

  useEffect(() => {
    if (pendingQuestion) {
      ask(pendingQuestion)
      onQuestionHandled()
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [pendingQuestion])

  const showAnalyst = section === 'dashboard' || section === 'analyst'
  const showAnalysis = section === 'dashboard' || section === 'analysis'
  const showEvidence = section === 'dashboard' || section === 'evidence'
  const showCalculations = section === 'dashboard' || section === 'calculations'
  const showValidation = section === 'dashboard' || section === 'validation'

  const hasResult = !!response && !loading

  return (
    <div className="space-y-6 pb-10">
      {showAnalyst && <QuestionInput loading={loading} onSubmit={ask} />}

      {loading && <ProcessingState stageIndex={stageIndex} />}

      {error && !loading && <ErrorState error={error} onRetry={reset} />}

      {!hasResult && !loading && !error && showAnalyst && <EmptyState onExampleClick={ask} />}

      {hasResult && (
        <>
          <ExecutiveAnswer response={response} />

          <MetricsGrid metrics={response.supporting_metrics} />

          {showAnalysis && <RootCauseCard rootCause={response.root_cause} />}

          {showAnalysis && <RecommendedActions response={response} />}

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
