export interface CreateTestRequest {
  chapter: string
  subject: string
  difficulty: string
  question_count: number
}

export interface QuestionResponse {
  id: string
  question_text: string
  options: string[] | null
  order_index: number
}

export interface CreateTestResponse {
  test_id: string
  title: string
  topic: string | null
  total_questions: number
  questions: QuestionResponse[]
}

export interface StudentAnswerRequest {
  question_id: string
  answer_text: string
}

export interface SubmitTestRequest {
  student_answers: StudentAnswerRequest[]
}

export interface SubmitTestResponse {
  attempt_id: string
  score: number
  correct: number
  wrong: number
  percentage: number
}

export interface ResultResponse {
  attempt_id: string
  score: number
  correct: number
  wrong: number
  percentage: number
}

export interface SyncTestProgressRequest {
  chapter: string
}

export interface DifficultyBreakdownResponse {
  difficulty: string
  total: number
  correct: number
  accuracy: number
}

export interface AnalyticsResponse {
  score: number
  accuracy: number
  weak_topics: string[]
  strong_topics: string[]
  difficulty_breakdown: DifficultyBreakdownResponse[]
}
