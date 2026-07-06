import { apiClient } from '../lib/axios'
import type {
  CompleteRevisionRequest,
  CompleteRevisionResponse,
  GenerateRecallRequest,
  RecallResultResponse,
  RecallSchedule,
  UpdateConfidenceRequest,
} from '../types/recall'

export const recallService = {
  async generate(request: GenerateRecallRequest): Promise<RecallResultResponse> {
    const { data } = await apiClient.post<RecallResultResponse>('/recall/generate', request)
    return data
  },

  async getSchedule(topicId: string): Promise<RecallSchedule> {
    const { data } = await apiClient.get<RecallSchedule>('/recall/schedule', {
      params: { topic_id: topicId },
    })
    return data
  },

  async updateConfidence(request: UpdateConfidenceRequest): Promise<RecallSchedule> {
    const { data } = await apiClient.patch<RecallSchedule>('/recall/schedule/confidence', request)
    return data
  },

  async completeRevision(request: CompleteRevisionRequest): Promise<CompleteRevisionResponse> {
    const { data } = await apiClient.post<CompleteRevisionResponse>('/recall/revisions', request)
    return data
  },
}
