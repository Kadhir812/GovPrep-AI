import { apiClient } from '../lib/axios'
import type { DocumentListResponse, DocumentProgressResponse, DocumentResponse } from '../types/documents'

export const documentsService = {
  async upload(file: File): Promise<DocumentResponse> {
    const formData = new FormData()
    formData.append('file', file)
    const { data } = await apiClient.post<DocumentResponse>('/documents/upload', formData, {
      headers: { 'Content-Type': 'multipart/form-data' },
    })
    return data
  },

  async list(params?: { limit?: number; offset?: number }): Promise<DocumentListResponse> {
    const { data } = await apiClient.get<DocumentListResponse>('/documents', { params })
    return data
  },

  async get(documentId: string): Promise<DocumentResponse> {
    const { data } = await apiClient.get<DocumentResponse>(`/documents/${documentId}`)
    return data
  },

  async getProgress(documentId: string): Promise<DocumentProgressResponse> {
    const { data } = await apiClient.get<DocumentProgressResponse>(`/documents/${documentId}/progress`)
    return data
  },

  async delete(documentId: string): Promise<void> {
    await apiClient.delete(`/documents/${documentId}`)
  },

  /** Admin-only: reprocess an already-uploaded book through the latest
   * ingestion pipeline in place (docs/reindex.md). 202 - the response is the
   * document snapshot at acceptance time, not the finished result. */
  async reindex(documentId: string): Promise<DocumentResponse> {
    const { data } = await apiClient.post<DocumentResponse>(`/documents/${documentId}/reindex`)
    return data
  },
}
