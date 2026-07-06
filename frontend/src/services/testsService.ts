import { apiClient } from '../lib/axios'
import type {
  AnalyticsResponse,
  CreateTestRequest,
  CreateTestResponse,
  ResultResponse,
  SubmitTestRequest,
  SubmitTestResponse,
  SyncTestProgressRequest,
} from '../types/tests'
import type { TopicProgress } from '../types/progress'

export const testsService = {
  async create(request: CreateTestRequest): Promise<CreateTestResponse> {
    const { data } = await apiClient.post<CreateTestResponse>('/tests', request)
    return data
  },

  async submit(testId: string, request: SubmitTestRequest): Promise<SubmitTestResponse> {
    const { data } = await apiClient.post<SubmitTestResponse>(`/tests/${testId}/submit`, request)
    return data
  },

  async getResult(attemptId: string): Promise<ResultResponse> {
    const { data } = await apiClient.get<ResultResponse>(`/tests/attempts/${attemptId}/result`)
    return data
  },

  async getAnalytics(attemptId: string): Promise<AnalyticsResponse> {
    const { data } = await apiClient.get<AnalyticsResponse>(`/tests/attempts/${attemptId}/analytics`)
    return data
  },

  async syncProgress(attemptId: string, request: SyncTestProgressRequest): Promise<TopicProgress> {
    const { data } = await apiClient.post<TopicProgress>(`/tests/attempts/${attemptId}/sync-progress`, request)
    return data
  },
}
