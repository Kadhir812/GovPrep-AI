export interface StudyQueryRequest {
  question: string
}

export interface StudyCitationResponse {
  chunk_id: string
  document_name: string
  section: string | null
  page: string
}

export interface StudyQueryResponse {
  answer: string
  citations: StudyCitationResponse[]
  related_topics: string[]
  confidence: number
}
