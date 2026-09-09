// Types mirroring the FastAPI /api/v1/ask response.
// All fields that the backend may omit or send as null are optional / nullable
// so the UI never crashes on partial data.

export interface AskRequest {
  question: string
}

export interface SupportingMetrics {
  sales?: number | null
  previous_sales?: number | null
  sales_change?: number | null
  sales_change_percent?: number | null
  [key: string]: number | null | undefined
}

export interface CalculationTraceStep {
  step: number
  metric: string
  formula: string
  inputs: Record<string, number | string | null>
  result: number | string | null
  stored_result?: number | string | null
}

export type RootCauseType = 'potential_cause' | 'confirmed_cause' | string

export interface RootCause {
  cause?: string | null
  type?: RootCauseType | null
  impact?: number | string | null
  confidence?: number | null
  evidence?: string[] | null
}

export interface Entities {
  store?: string | null
  product?: string | null
  date_range?: string | null
  metric?: string | null
  [key: string]: string | null | undefined
}

export interface QueryPlan {
  intent?: string | null
  entities?: Entities | null
  sources?: string[] | null
  status?: string | null
}

export interface RetrievalResults {
  sql?: unknown
  graph?: unknown
  vector?: unknown
  [key: string]: unknown
}

export interface Retrieval {
  sources_used?: string[] | null
  results?: RetrievalResults | null
}

export interface RootCauseAnalysis {
  status?: string | null
  sales_change_percent?: number | null
  candidates?: unknown[] | null
  ranked_potential_causes?: unknown[] | null
  top_potential_cause?: unknown
}

export interface ValidationCheck {
<<<<<<< HEAD
  // Backend contract: the check's display name is sent under "check".
  check?: string
=======
>>>>>>> origin/main
  name?: string
  label?: string
  status?: 'passed' | 'warning' | 'failed' | string
  message?: string
  [key: string]: unknown
}

export interface Validation {
  status?: string | null
  checks?: ValidationCheck[] | null
  [key: string]: unknown
}

export interface EvidencePackage {
  sql?: unknown
  graph?: unknown
  vector?: unknown
  business_rules?: unknown
  [key: string]: unknown
}

export interface Explanation {
  status?: string | null
  mode?: string | null
  model?: string | null
  explanation?: string | null
  summary?: string | null
}

export interface RecommendedAction {
  title?: string | null
  description?: string | null
  action?: string | null
  step?: number | null
}

export interface Analysis {
  question?: string | null
  intent?: string | null
  entities?: Entities | null
  query_plan?: QueryPlan | null
  retrieval?: Retrieval | null
  calculation_trace?: CalculationTraceStep[] | null
  root_cause_analysis?: RootCauseAnalysis | null
  validation?: Validation | null
  evidence_package?: EvidencePackage | null
  explanation?: Explanation | null
}

export interface AskResponse {
  answer?: string | null
  root_cause?: RootCause | null
  supporting_metrics?: SupportingMetrics | null
  calculation_trace?: CalculationTraceStep[] | null
  evidence?: string[] | null
  analysis?: Analysis | null
  validation?: Validation | null
  evidence_package?: EvidencePackage | null
  explanation?: Explanation | null
  recommended_actions?: RecommendedAction[] | string[] | null
}

export interface ApiError {
  message: string
  status?: number
  detail?: unknown
}
