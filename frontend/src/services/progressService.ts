import { apiClient } from '../lib/axios'
import type {
  ProgressAnalyticsResponse,
  ProgressSnapshotResponse,
  TopicProgress,
  UpdateScoreRequest,
  UpdateStudyRequest,
  UpdateStudyResponse,
} from '../types/progress'

export const progressService = {
  async get(): Promise<ProgressSnapshotResponse> {
    const { data } = await apiClient.get<ProgressSnapshotResponse>('/progress')
    return data
  },

  async updateStudy(request: UpdateStudyRequest): Promise<UpdateStudyResponse> {
    const { data } = await apiClient.post<UpdateStudyResponse>('/progress/study', request)
    return data
  },

  async updateScore(request: UpdateScoreRequest): Promise<TopicProgress> {
    const { data } = await apiClient.patch<TopicProgress>('/progress/score', request)
    return data
  },

  async getAnalytics(): Promise<ProgressAnalyticsResponse> {
    const { data } = await apiClient.get<ProgressAnalyticsResponse>('/progress/analytics')
    return data
  },
}
