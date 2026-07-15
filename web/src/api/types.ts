/** Types mirroring Phase 11 API responses. */

export type RunStatus =
  | 'parsing'
  | 'delegating'
  | 'synthesizing'
  | 'reviewing'
  | 'approved'
  | 'needs_revision'
  | 'failed'

export interface Activity {
  name: string
  description?: string
  area?: string | null
  best_time?: string | null
  estimated_cost?: number | null
  source_chunk_id?: string | null
}

export interface MealSuggestion {
  name: string
  area: string
  description?: string
  estimated_cost?: number | null
  source_chunk_id?: string | null
}

export interface DayNotes {
  crowd_tactic?: string
  transit_note?: string | null
  alternatives?: string[]
}

export interface ItineraryDay {
  day_number: number
  city: string
  morning: Activity[]
  afternoon: Activity[]
  evening: Activity[]
  meals: MealSuggestion[]
  hidden_gem?: Activity | null
  notes: DayNotes
}

export interface Itinerary {
  destination_country: string
  cities: string[]
  total_days: number
  days: ItineraryDay[]
  stay_areas_summary: string[]
  intercity_notes: string[]
  partially_validated: boolean
  remaining_issues: string[]
}

export interface CategoryEstimate {
  estimated: number
  range?: [number, number] | null
}

export interface CostFlag {
  category: string
  issue: string
  mitigation: string
  severity?: string
}

export interface Alternative {
  category: string
  original: string
  alternative: string
  estimated_savings?: number | null
  experience_impact?: string
}

export interface BudgetSummary {
  breakdown: {
    accommodation: CategoryEstimate
    transport: CategoryEstimate
    food: CategoryEstimate
    activities: CategoryEstimate
    contingency: { estimated: number; percentage: number }
  }
  total_estimated: number
  budget_total: number
  status: 'within_budget' | 'over_budget'
  overage?: number | null
  assumptions?: string[]
  flags: CostFlag[]
  alternatives: Alternative[]
  currency?: string
  rag_context?: {
    sources?: { chunk_id: string }[]
    chunks_retrieved?: number
  } | null
}

export interface StayArea {
  city: string
  neighborhood: string
  rationale?: string
  commute_notes?: string | null
}

export interface TransportLeg {
  from_city: string
  to_city: string
  mode: string
  duration_hours?: number | null
  duration_note?: string | null
  estimated_cost?: number | null
}

export interface LogisticsOutput {
  city_split?: { city: string; nights: number; rationale?: string }[]
  stay_areas: StayArea[]
  intercity_transport: TransportLeg[]
  buffer_notes?: string[]
  rag_context?: {
    sources?: { chunk_id: string }[]
    chunks_retrieved?: number
  } | null
}

export interface AgentOutputs {
  destination?: Record<string, unknown> | null
  logistics?: LogisticsOutput | null
  budget?: BudgetSummary | null
  review?: {
    verdict?: string
    checklist?: { check: string; passed: boolean; reason?: string }[]
    corrections?: { area: string; issue: string; suggestion?: string }[]
  } | null
}

export interface Constraints {
  destination_country?: string
  cities?: string[]
  total_days?: number
  budget_total?: number
  currency?: string
  preferences?: { must_have?: string[]; nice_to_have?: string[] }
  avoidances?: string[]
}

export interface RunStatusResponse {
  run_id: string
  status: RunStatus
  revision_count: number
  error?: string | null
  degraded_persistence: boolean
}

export interface RunDetailResponse {
  run_id: string
  status: RunStatus
  raw_request: string
  created_at: string
  updated_at: string
  revision_count: number
  error?: string | null
  degraded_persistence: boolean
  partially_validated: boolean
  constraints?: Constraints | null
  itinerary?: Itinerary | null
  draft_itinerary?: Itinerary | null
  agent_outputs?: AgentOutputs | null
  rag_metadata?: {
    sources?: { chunk_id: string }[]
    chunks_retrieved?: number
  } | null
  llm_call_log?: unknown[]
  markdown?: string | null
}
