export const DocumentStatus = {
  Pending: 'pending',
  Processing: 'processing',
  Completed: 'completed',
  Failed: 'failed',
} as const

export type DocumentStatus = (typeof DocumentStatus)[keyof typeof DocumentStatus]

export const DocumentSource = {
  Upload: 'upload',
  Notion: 'notion',
  GoogleDrive: 'google_drive',
  Web: 'web',
  CurrentAffairs: 'current_affairs',
} as const

export type DocumentSource = (typeof DocumentSource)[keyof typeof DocumentSource]

export interface DocumentResponse {
  id: string
  title: string
  filename: string
  file_type: string
  source: DocumentSource
  status: DocumentStatus
  language: string | null
  total_pages: number | null
  hash: string
  uploaded_at: string
  updated_at: string
}

export interface DocumentListResponse {
  items: DocumentResponse[]
  total: number
  limit: number
  offset: number
}

export interface DocumentProgressResponse {
  document_id: string
  status: DocumentStatus
  progress_percent: number
  chunk_count: number
  /** Live pipeline stage ("parsing pages", "embedding chunks", ...) while a
   * run is active; null otherwise. */
  stage: string | null
  /** Stage specifics ("embedded 300/621 (120 reused, no API cost)"). */
  detail: string | null
}
