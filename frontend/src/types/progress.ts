import type { StudySession } from './recall'

export interface StudyProgress {
  id: string
  user_id: string
  study_hours: number
  completion: number
  average_score: number | null
  last_studied: string | null
  created_at: string
  updated_at: string
}

export interface TopicProgress {
  id: string
  user_id: string
  topic_id: string
  study_hours: number
  completion: number
  average_score: number | null
  last_studied: string | null
  created_at: string
  updated_at: string
}

export interface DailyStatistics {
  id: string
  user_id: string
  stat_date: string
  study_hours: number
  average_score: number | null
  created_at: string
  updated_at: string
}

export interface ProgressSnapshotResponse {
  overall: StudyProgress | null
  topics: TopicProgress[]
}

export interface UpdateStudyRequest {
  topic_id: string
  study_hours: number
  completed?: boolean
  studied_at?: string | null
}

export interface UpdateScoreRequest {
  topic_id: string
  score: number
}

export interface SubjectCompletionResponse {
  subject: string
  completion: number
  study_hours: number
}

export interface ProgressAnalyticsResponse {
  overall_completion: number
  subject_completion: SubjectCompletionResponse[]
  average_score: number | null
  strong_topics: string[]
  weak_topics: string[]
  study_hours: number
}

export interface StudyTrackingResponse {
  session: StudySession
  topic_progress: TopicProgress
  overall_progress: StudyProgress
}

export interface UpdateStudyResponse {
  tracking: StudyTrackingResponse
  analytics: ProgressAnalyticsResponse
}
