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
  metric_name?: string | null
  metric_column?: string | null
  metric_value?: number | null
  metric_previous_value?: number | null
  metric_change?: number | null
  metric_change_percent?: number | null
  product_name?: string | null
  sku?: string | null
  sales_history?: { period: string; units: number }[] | null
  total_units_all_periods?: number | null
  lost_sales_value?: number | null
  lost_sales_volume?: number | null
  comparison_items?: {
    sku?: string
    product_name?: string | null
    status?: string
    sales?: number | null
    previous_sales?: number | null
    sales_change_percent?: number | null
  }[] | null
  [key: string]: unknown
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
  confidence_label?: string | null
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
  // Backend contract: the check's display name is sent under "check".
  check?: string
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

// ---------------------------------------------------------------------------
// answer_view -- what the backend decided to SHOW for this question. The UI
// renders exactly this (cards / table / chart / data gaps) and never assumes a
// fixed set of sales cards.
// ---------------------------------------------------------------------------
export type CardFormat =
  | 'units'
  | 'units_signed'
  | 'currency'
  | 'currency2'
  | 'percent'
  | 'percent_signed'
  | 'percent_frac'
  | 'count'
  | 'number'
  | 'text'

export interface MetricCardData {
  key: string
  label: string
  value: number | string | null
  format: CardFormat
  caption?: string | null
  trend?: 'up' | 'down' | 'flat' | null
  accent?: 'neutral' | 'positive' | 'negative'
}

export interface AnswerTableData {
  title: string
  columns: { key: string; label: string; format?: CardFormat }[]
  rows: Record<string, string | number | null>[]
  total_row?: Record<string, string | number | null> | null
}

export interface AnswerChartData {
  type: 'bar'
  title: string
  unit: 'units' | 'currency' | 'percent'
  points: { label: string; value: number }[]
}

export interface DataGap {
  title: string
  message: string
  tables_found?: string[]
  required: string[]
}

export interface DiagnosisData {
  status?: 'analyzed' | 'no_supported_cause' | 'insufficient_evidence' | string | null
  top?: RootCause | null
  candidates?: RootCause[]
  observations?: string[]
  ruled_out?: string[]
  missing_evidence?: { factor: string; reason: string; needed?: string[] }[]
}

export interface AnswerView {
  intent?: string | null
  status?: 'answered' | 'data_unavailable' | 'insufficient_evidence' | 'no_data' | 'needs_clarification' | string
  badge?: { label: string; tone: 'info' | 'warning' | 'neutral' | 'success' | 'error' } | null
  headline?: string | null
  scope?: { store?: string | null; product?: string | null; label?: string; period?: string }
  metric_cards?: MetricCardData[]
  table?: AnswerTableData | null
  chart?: AnswerChartData | null
  data_gaps?: DataGap | null
  diagnosis?: DiagnosisData | null
  notes?: string[]
}

export interface AskResponse {
  answer_view?: AnswerView | null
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

// ---------------------------------------------------------------------------
// Calculated Report — the row-level output of the deterministic calculation
// engine (Sales -> Inventory -> OSA -> Baseline -> Expected Sales -> LSM ->
// Lost Sales) for every (store, sku, period), plus the lineage needed to
// audit any single cell back to its business rule and raw inputs.
// ---------------------------------------------------------------------------

export interface CalculatedReportRow {
  store_id: string
  sku: string
  period_start: string
  expected_sales: number | null
  actual_sales: number | null
  is_oos: boolean
  shortfall_weight: number | null
  lost_sales_volume: number | null
  osa_percent: number | null
  lost_sales_value: number | null
  calculation_id: string
}

export interface CalculatedReportResponse {
  rows: CalculatedReportRow[]
  stores: string[]
  skus: string[]
}

export interface LineageStep {
  step: number
  metric: string
  formula: string
  business_rule: string
  business_rule_version: string
  description: string
  inputs: Record<string, number | string | null>
  result: number | string | null
}

export interface RowLineage {
  row: CalculatedReportRow
  steps: LineageStep[]
  evidence: string[]
}

export interface ApiError {
  message: string
  status?: number
  detail?: unknown
}
