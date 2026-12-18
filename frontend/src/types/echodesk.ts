export interface XRaySpan {
  phrase: string
  memory_id: string
  memory_text: string
  memory_date: string | null
  memory_type: string
}

export interface RecalledMemory {
  id: string
  text: string
  type: string
  date: string | null
  entities: string[]
  tags: string[]
  score: number | null
}

export interface MessageOut {
  id: string
  ticket_id: string
  customer_id: string
  role: 'customer' | 'agent'
  content: string
  xray_spans: XRaySpan[]
  recalled_memory_ids: string[]
  time_travel_content: string | null
  feedback_outcome: 'worked' | 'failed' | null
  feedback_solution: string | null
  created_at: string
}

export interface TicketOut {
  id: string
  customer_id: string
  subject: string
  status: string
  created_at: string
  updated_at: string
  messages: MessageOut[]
}

export interface CustomerSummary {
  id: string
  name: string
  email: string
  company: string
  plan: string
  location: string
  bank_id: string
  avatar_initials: string
  memory_wiped_at: string | null
  latest_frustration_score: number
  latest_sentiment: string
  pending_contradictions: number
}

export interface CustomerDetail extends CustomerSummary {
  preferences: Record<string, string>
  tickets: TicketOut[]
}

export interface ContradictionOut {
  id: string
  customer_id: string
  message_id: string | null
  field_name: string
  existing_fact: string
  new_claim: string
  status: 'pending' | 'confirmed_new' | 'kept_old'
  resolved_at: string | null
  created_at: string
}

export interface FrustrationSnapshotOut {
  id: string
  score: number
  sentiment_label: string
  signals: string[]
  created_at: string
}

export interface ChatResponse {
  ticket_id: string
  customer_message: MessageOut
  agent_message: MessageOut
  recalled_memories: RecalledMemory[]
  hindsight_status: string
  new_contradiction: ContradictionOut | null
  frustration_snapshot: FrustrationSnapshotOut | null
}

export interface FeedbackResponse {
  message_id: string
  outcome: 'worked' | 'failed'
  solution_label: string
  retained_to_hindsight: boolean
}

export interface TimeTravelResponse {
  message_id: string
  customer_prompt: string
  memory_on_reply: string
  memory_off_reply: string
  memories_used_count: number
}

export interface FixConfidenceItem {
  solution_key: string
  solution_label: string
  confidence_pct: number
  worked_count: number
  failed_count: number
  last_outcome: 'worked' | 'failed'
  last_used_at: string
  recommendation: 'proven' | 'mixed' | 'avoid'
}

export interface FrustrationRadarOut {
  current_score: number
  sentiment_label: string
  at_risk: boolean
  trend_delta: number
  history: FrustrationSnapshotOut[]
}

export interface PreCallBriefingOut {
  who_they_are: string
  recurring_issues: string[]
  what_works: string[]
  what_to_avoid: string[]
  source: 'hindsight_reflect' | 'sqlite_fallback' | 'empty'
}

export interface BriefingBundleOut {
  customer_id: string
  briefing: PreCallBriefingOut
  fix_confidence: FixConfidenceItem[]
  frustration_radar: FrustrationRadarOut
  contradictions: ContradictionOut[]
}

export interface ConstellationNode {
  id: string
  label: string
  full_text: string
  category: 'anchor' | 'issue' | 'preference' | 'fix_worked' | 'fix_failed' | 'profile'
  date: string | null
  confidence_pct: number | null
  entities: string[]
}

export interface ConstellationEdge {
  source: string
  target: string
  relation: string
}

export interface ConstellationOut {
  customer_id: string
  bank_id: string
  source: 'hindsight' | 'sqlite_fallback' | 'wiped'
  nodes: ConstellationNode[]
  edges: ConstellationEdge[]
}

export interface ForgetMeResponse {
  customer_id: string
  bank_id: string
  bank_deleted: boolean
  wiped_at: string
}

export interface HealthResponse {
  status: string
  database: string
  groq_configured: boolean
  hindsight_connected: boolean
  hindsight_url: string
}
