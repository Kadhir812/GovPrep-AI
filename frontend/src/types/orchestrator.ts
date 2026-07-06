export type OrchestratorIntent = 'study' | 'planner' | 'test' | 'recall'

export interface OrchestratorQueryRequest {
  intent: OrchestratorIntent
  query?: string
  user_id?: string | null
  metadata?: Record<string, unknown>
}

export interface OrchestratorQueryResponse {
  intent: OrchestratorIntent
  response: unknown
}
