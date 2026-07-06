export interface StudySession {
  id: string
  user_id: string
  topic_id: string
  studied_at: string
  study_hours: number | null
  created_at: string
}

export interface RevisionResult {
  id: string
  user_id: string
  topic_id: string
  revised_at: string
  accuracy: number
  confidence: number | null
  created_at: string
}

export interface GenerateRecallRequest {
  topic_id: string
}

export interface UpdateConfidenceRequest {
  topic_id: string
  confidence: number
}

export interface CompleteRevisionRequest {
  topic_id: string
  accuracy: number
  confidence?: number | null
}

export interface ForgettingTrendResponse {
  forgetting_score: number
  trend: string
}

export interface RecallRecommendationResponse {
  next_revision_date: string
  interval_days: number
  forgetting_trend: ForgettingTrendResponse
}

export interface RecallSchedule {
  id: string
  user_id: string
  topic_id: string
  last_studied: string
  last_revision: string | null
  next_revision: string
  accuracy: number | null
  confidence: number | null
  missed_count: number
  difficulty: string | null
  status: string
  created_at: string
  updated_at: string
}

export interface RecallResultResponse {
  recommendation: RecallRecommendationResponse
  schedule: RecallSchedule
}

export interface CompleteRevisionResponse {
  revision: RevisionResult
  recommendation: RecallRecommendationResponse
  schedule: RecallSchedule
}
