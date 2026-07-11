export interface StudyQueryRequest {
  question: string
  /** Optional explicit book scoping: retrieval is restricted to these
   * ingested documents. Omitted/empty means search every book. */
  document_ids?: string[]
  /** Optional explicit subject scoping (values from GET /study/subjects).
   * Omitted/empty means search every subject. */
  subjects?: string[]
}

export interface StudySubjectsResponse {
  subjects: string[]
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
